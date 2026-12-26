"""
ONYX Security Intelligence Platform - Main FastAPI Application
Production-ready application with MongoDB Atlas integration and realistic security scanning
"""
import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

# Must be imported and snapshotted before load_dotenv() adds values from
# backend/.env to os.environ. The webhook rotation endpoint uses this to tell
# deployment-injected secrets apart from dotenv-managed ones.
import runtime_env

runtime_env.snapshot()

# Load environment variables from .env file
_startup_logger = logging.getLogger(__name__)
env_path = Path(__file__).parent / '.env'
if env_path.exists():
    load_dotenv(env_path)
    _startup_logger.info("Loaded environment variables from: %s", env_path)
else:
    _startup_logger.warning("No .env file found at: %s", env_path)

# Import database manager
from database import close_database, db_manager, init_database
from config import settings

# Import route modules
from routes.admin import router as admin_router
from routes.advanced_scanning import router as advanced_scanning_router
from routes.ai_chat import router as ai_chat_router
from routes.ai_features import router as ai_features_router
from routes.ai_investigate import router as ai_investigate_router
from routes.analytics import router as analytics_router
from routes.auth import router as auth_router
from routes.auto_fix import router as auto_fix_router
from routes.ci_gate import router as ci_gate_router
from routes.compliance import router as compliance_router
from routes.contact import router as contact_router
from routes.dashboard import router as dashboard_router
from routes.enterprise import router as enterprise_router
from routes.enterprise_security import router as enterprise_security_router
from routes.github_app import router as github_app_router
from routes.finding_labels import router as finding_labels_router
from routes.integrations import router as integrations_router
from routes.integrations_github import router as integrations_github_router
from routes.ml import router as ml_router
from routes.onboarding import router as onboarding_router
from routes.projects import router as projects_router
from routes.reports import router as reports_router
from routes.scanners import router as scanners_router
from routes.schedules import router as schedules_router
from routes.secret_history import router as secret_history_router
from routes.security import router as security_router
from routes.stats import router as stats_router
from routes.triage import router as triage_router
from routes.users import router as users_router
from routes.webhook import router as webhook_router

# Import WebSocket manager for real-time notifications
from services.notifications.websocket_manager import ws_manager
from services.infrastructure.shared_state import (
    close_redis,
    shared_state_status,
)
from services.scanning import scanner_catalog

# Import centralized service registry
from services.service_registry import ServiceRegistry

# Rate limiter setup
from utils.rate_limit import limiter
from utils.scrub import scrub_text

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# Lifespan context manager for startup/shutdown events
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Handle application startup and shutdown"""
    
    # Startup
    logger.info("🚀 Starting ONYX Security Intelligence Platform...")
    db_result = await init_database()
    if not db_result:
        logger.error("⚠️ Database/Beanie initialization failed - auth endpoints will return 503")
    
    # Initialize all services via centralized registry (replaces duplicate initializations)
    try:
        service_status = ServiceRegistry.initialize()
        active_count = sum(1 for v in service_status.values() if v)
        total_count = len(service_status)
        logger.info(f"🛡️ Service Registry: {active_count}/{total_count} services initialized")
    except Exception as e:
        logger.warning(f"⚠️ Service Registry initialization error: {e}")
    
    # Initialize monitoring (Sentry). Prometheus was initialized at import time
    # because its middleware must be added before the app starts.
    try:
        monitoring = getattr(app.state, "monitoring", None)
        if monitoring is None:
            from services.infrastructure.monitoring import MonitoringService
            monitoring = MonitoringService()
            app.state.monitoring = monitoring
        monitoring.init_sentry(settings.sentry_dsn, settings.environment)
    except Exception as e:
        logger.warning(f"⚠️ Monitoring initialization failed: {e}")

    # Start threat intelligence engine background tasks
    threat_intel = ServiceRegistry.get_threat_intelligence()
    if threat_intel and hasattr(threat_intel, 'start'):
        try:
            await threat_intel.start()
            logger.info("🛡️ Threat Intelligence Engine background tasks started")
        except Exception as e:
            logger.warning(f"⚠️ Threat Intelligence Engine failed to start: {e}")
    
    # Start scan scheduler
    scheduler_svc = ServiceRegistry.get_scan_scheduler()
    if scheduler_svc:
        try:
            await scheduler_svc.start()
            logger.info("⏰ Scan Scheduler started")
        except Exception as e:
            logger.warning(f"⚠️ Scan Scheduler failed to start: {e}")

    # Subscribe to shared WebSocket notifications when Redis is configured.
    try:
        await ws_manager.start()
    except Exception as e:
        logger.warning(f"⚠️ Shared WebSocket listener failed to start: {e}")

    # Reconcile interrupted gate runs and unpublished checks. The first pass
    # runs in the background so it does not delay readiness.
    recovery_task = None
    if db_result:
        try:
            from services.gate.recovery import gate_recovery_loop

            recovery_task = asyncio.create_task(gate_recovery_loop())
            logger.info("🛡️ Gate recovery loop started")
        except Exception as e:
            logger.warning(f"⚠️ Gate recovery loop failed to start: {e}")
    
    yield
    
    # Shutdown
    logger.info("🛑 Shutting down ONYX Security Intelligence Platform...")
    
    # Shutdown all services via registry
    try:
        await ServiceRegistry.shutdown()
    except Exception as e:
        logger.warning(f"⚠️ Error during service shutdown: {e}")

    try:
        await ws_manager.stop()
    except Exception as e:
        logger.warning(f"⚠️ Error stopping shared WebSocket listener: {e}")

    if recovery_task is not None:
        recovery_task.cancel()
        try:
            await recovery_task
        except asyncio.CancelledError:
            # Intentional fallback for this recoverable condition.
            pass
        except Exception as e:
            logger.warning(f"⚠️ Error stopping gate recovery loop: {e}")

    await close_redis()
    
    await close_database()

# Create FastAPI app with lifespan
app = FastAPI(
    title="ONYX - Security Intelligence Platform",
    description="AI-Powered Security Analysis & Vulnerability Detection",
    version="1.0.0",
    docs_url="/docs" if settings.enable_docs else None,
    redoc_url="/redoc" if settings.enable_docs else None,
    openapi_url="/openapi.json" if settings.enable_docs else None,
    lifespan=lifespan
)

# Prometheus instrumentation adds middleware, which FastAPI only permits before
# the application starts. Doing this inside the lifespan raises
# "Cannot add middleware after an application has started".
from services.infrastructure.monitoring import MonitoringService

monitoring = MonitoringService()
if settings.enable_prometheus:
    try:
        monitoring.init_prometheus(app)
    except Exception as e:
        logger.warning(f"⚠️ Prometheus initialization failed: {e}")
app.state.monitoring = monitoring

# Add rate limiting to app state
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.exception_handler(RequestValidationError)
async def _validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Return validation errors without echoing submitted secrets."""
    if request.url.path == "/api/ci/gate":
        return JSONResponse(
            status_code=400,
            content={"detail": "Invalid gate request"},
        )
    errors = [
        {key: value for key, value in error.items() if key not in {"input", "ctx"}}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": errors})


app.add_middleware(SlowAPIMiddleware)

# CORS settings from environment variables
allowed_origins = settings.cors_origins_list

# Also check ALLOWED_ORIGINS for backward compatibility
if settings.allowed_origins:
    additional_origins = [origin.strip() for origin in settings.allowed_origins.split(',') if origin.strip()]
    allowed_origins.extend(additional_origins)

# Remove duplicates
allowed_origins = list(set(allowed_origins))

logger.info(f"🌐 CORS allowed origins: {allowed_origins}")

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    # Rate-limit headers are not CORS-safelisted; cross-origin browsers
    # (Vite dev server, split-domain prod) need them exposed to read
    # Retry-After for the quota countdown.
    expose_headers=["Retry-After", "X-RateLimit-Limit", "X-RateLimit-Remaining", "X-RateLimit-Reset"],
)

# CORS middleware handles OPTIONS preflight requests itself,
# so no catch-all OPTIONS route is registered here.

# Include API routers with consistent /api/ prefixing
# Core routes
app.include_router(auth_router, prefix="/api")
app.include_router(reports_router, prefix="/api/reports")
app.include_router(projects_router, prefix="/api")
app.include_router(users_router, prefix="/api")
app.include_router(ci_gate_router, prefix="/api")
app.include_router(github_app_router, prefix="/api")
app.include_router(webhook_router, prefix="/api")
app.include_router(admin_router, prefix="/api")  # Admin dashboard and management

# Security routes (consolidated)
app.include_router(security_router, prefix="/api")
app.include_router(advanced_scanning_router, prefix="/api")

# Compliance and Enterprise routes
app.include_router(compliance_router, prefix="/api")
app.include_router(contact_router, prefix="/api")
app.include_router(enterprise_router, prefix="/api")
app.include_router(enterprise_security_router, prefix="/api")

# Analytics, scanners, stats
app.include_router(auto_fix_router, prefix="/api")
app.include_router(finding_labels_router, prefix="/api")
app.include_router(ai_chat_router, prefix="/api")
app.include_router(ai_investigate_router, prefix="/api")
app.include_router(ai_features_router, prefix="/api")
app.include_router(analytics_router, prefix="/api")
app.include_router(dashboard_router, prefix="/api")
app.include_router(onboarding_router, prefix="/api")
app.include_router(scanners_router, prefix="/api")
app.include_router(stats_router, prefix="/api")
app.include_router(triage_router, prefix="/api")
app.include_router(schedules_router, prefix="/api")
app.include_router(integrations_router, prefix="/api")
app.include_router(integrations_github_router, prefix="/api")
app.include_router(secret_history_router, prefix="/api")
app.include_router(ml_router, prefix="/api")

# Add trailing slash redirect middleware


@app.middleware("http")
async def redirect_trailing_slash(request: Request, call_next):
    """Handle trailing slash redirects properly"""
    path = request.url.path
    
    # Don't redirect API calls or root - let FastAPI handle them
    if path == "/" or "/api/" in path or "/ws" in path or "/health" in path:
        response = await call_next(request)
        return response
    
    # Handle other redirects with a relative Location header. Using
    # str(request.url) would put the Host header into the response, which a
    # proxy or attacker can spoof.
    if path.endswith("/") and len(path) > 1:
        target = path[:-1]
        if request.url.query:
            target = f"{target}?{request.url.query}"
        return RedirectResponse(url=target, status_code=301)
    
    response = await call_next(request)
    return response

# Request body size limit middleware (10MB max)
MAX_REQUEST_SIZE = 10 * 1024 * 1024  # 10MB

@app.middleware("http")
async def limit_request_body_size(request: Request, call_next):
    """Limit request body size to prevent DoS attacks"""
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_REQUEST_SIZE:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Request body too large. Maximum size is 10MB."}
                )
        except ValueError:
            pass  # Invalid content-length header, let FastAPI handle it
    
    return await call_next(request)

@app.get("/")
async def root():
    """Root endpoint"""
    return {"message": "ONYX Security Intelligence Platform - Local Development", "status": "running"}

@app.get("/health")
async def health_check():
    """
    Health check endpoint - Returns truthful status of all services.
    
    Status levels:
    - healthy: All critical services operational
    - degraded: API running but some services (like DB) are unavailable
    - unhealthy: Critical failure (API shouldn't reach this if truly down)
    """
    # Track issues for accurate status reporting
    issues = []
    warnings = []
    
    health_data = {
        "status": "healthy",  # Will be updated based on checks
        "version": "1.0.0",
        "build_date": "2025-12-25",
        # Baked in at image build time by deploy/oracle/scripts/deploy.sh, so
        # this is the commit actually running, not the one on the host disk.
        "commit": os.getenv("GIT_COMMIT", "unknown"),
        "environment": os.getenv("ENVIRONMENT", "production"),
        "services": {
            "api": "running",
            "database": "unknown",
            "scanners": "available",
            "ai": "unknown"
        },
        "database": {
            "connected": False,
            "latency_ms": None
        },
        "ai": {
            "provider": settings.ai_provider,
            "configured": False,
            "message": ""
        },
        "scanners": {
            "active": 0,
            "total": len(scanner_catalog.CANONICAL_SCANNERS),
            "enabled": 0,
            "disabled": 0,
            "available": [],
            "details": {}
        },
        "issues": [],
        "warnings": [],
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    
    # Check database connection
    try:
        import time
        start_time = time.time()
        db_status = await db_manager.test_connection()
        latency_ms = (time.time() - start_time) * 1000
        
        health_data["services"]["database"] = db_status
        health_data["database"]["connected"] = db_status == "connected"
        health_data["database"]["latency_ms"] = round(latency_ms, 2)
        
        if db_status != "connected":
            issues.append(f"Database not connected: status={db_status}")
    except Exception as e:
        logger.warning(
            "Database health check failed: %s", scrub_text(str(e), limit=500)
        )
        health_data["services"]["database"] = "error"
        health_data["database"]["connected"] = False
        issues.append("Database connection failed")
    
    # Check AI configuration
    try:
        ai_valid, ai_message = settings.validate_ai_config()
        health_data["ai"]["configured"] = ai_valid
        health_data["ai"]["message"] = ai_message
        health_data["services"]["ai"] = "configured" if ai_valid else "not_configured"
        
        if not ai_valid:
            warnings.append(f"AI not configured: {ai_message}")
    except Exception as e:
        logger.warning(
            "AI configuration check failed: %s", scrub_text(str(e), limit=500)
        )
        health_data["ai"]["configured"] = False
        health_data["ai"]["message"] = "Configuration check failed"
        health_data["services"]["ai"] = "error"
        warnings.append("AI configuration check failed")
    
    # Check scanner availability against the canonical 14-scanner catalog.
    try:
        scanner_results = await scanner_catalog.collect_scanner_health(
            settings_obj=settings,
            check_versions=False,
        )
    except Exception as exc:
        logger.warning(
            "Scanner health check failed (%s)", type(exc).__name__
        )
        scanner_results = scanner_catalog.error_scanner_health(settings)
        warnings.append("Scanner health check failed")

    scanner_summary = scanner_catalog.summarize_scanner_health(scanner_results)
    available_scanners = scanner_catalog.available_scanner_names(scanner_results)

    for scanner_name in scanner_catalog.CANONICAL_SCANNERS:
        item = scanner_results[scanner_name]
        if not item.get("enabled"):
            continue
        if item.get("status") == "available":
            continue
        if item.get("reason") == "Python module not installed":
            warnings.append(
                f"Scanner '{scanner_name}' is enabled but Python module is not installed"
            )
        elif item.get("status") == "not_installed":
            warnings.append(
                f"Scanner '{scanner_name}' is enabled but not found in PATH"
            )
        else:
            warnings.append(
                f"Scanner '{scanner_name}' is enabled but failed its health check"
            )

    enabled_scanners = scanner_summary["enabled_count"]
    available_count = scanner_summary["available_count"]
    if enabled_scanners == 0:
        health_data["services"]["scanners"] = "disabled"
    elif available_count == enabled_scanners:
        health_data["services"]["scanners"] = "available"
    elif available_count > 0:
        health_data["services"]["scanners"] = "degraded"
    else:
        health_data["services"]["scanners"] = "unavailable"

    health_data["scanners"] = {
        "active": (
            len(available_scanners)
            if health_data["database"]["connected"]
            else 0
        ),
        "total": scanner_summary["total_count"],
        "enabled": enabled_scanners,
        "disabled": scanner_summary["disabled_count"],
        "available": available_scanners,
        "details": scanner_results,
    }

    # Report optional shared-state coordination (Redis).
    try:
        shared_status = await shared_state_status()
        health_data["services"]["shared_state"] = shared_status
        health_data["shared_state"] = {
            "backend": "redis" if settings.redis_url else "in_process",
            "status": shared_status,
        }
        if shared_status == "unavailable":
            issues.append(
                "Shared state is configured but Redis is unreachable; "
                "scheduled scans are paused until it recovers"
            )
            warnings.append(
                "Rate limits and WebSocket delivery fall back to this process"
            )
        if settings.workers > 1 and shared_status != "connected":
            warnings.append(
                "Multiple workers are configured without shared state; "
                "use REDIS_URL to prevent duplicate scheduled scans"
            )
    except Exception as e:
        logger.warning(
            "Shared-state health check failed: %s", scrub_text(str(e), limit=500)
        )
        health_data["services"]["shared_state"] = "error"
        issues.append("Shared-state health check failed")
        warnings.append("Shared-state health check error")
    
    # Determine overall status
    health_data["issues"] = issues
    health_data["warnings"] = warnings
    
    if issues:
        # Has critical issues - degraded but API is running
        health_data["status"] = "degraded"
    elif warnings:
        # Has warnings but functional
        health_data["status"] = "healthy"
    else:
        health_data["status"] = "healthy"
    
    return health_data

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = Query(default=None)):
    """
    WebSocket endpoint for real-time updates.
    Requires a valid access token; anonymous connections are rejected.
    """
    client_host = websocket.client.host if websocket.client else "unknown"
    logger.info(f"WebSocket connection attempt from {client_host}")
    
    # Extract user_id from token if provided
    user_id = None
    if token:
        try:
            from services.auth.auth_service import auth_service
            payload = auth_service.verify_token(token, "access")
            if payload:
                user_id = payload.get("sub")
                logger.info(f"WebSocket authenticated for user: {user_id}")
        except Exception as auth_error:
            logger.warning(f"WebSocket token verification failed: {auth_error}")
    
    if not user_id:
        logger.info(f"Rejecting unauthenticated WebSocket connection from {client_host}")
        await websocket.close(code=1008, reason="Authentication required")
        return
    
    try:
        # Connect using the WebSocket manager
        await ws_manager.connect(websocket, user_id)
        
        # Send periodic heartbeat and listen for messages
        heartbeat_count = 0
        while True:
            try:
                # Wait for messages with timeout for heartbeat
                try:
                    # Try to receive message with 30 second timeout
                    data = await asyncio.wait_for(
                        websocket.receive_text(),
                        timeout=30.0
                    )
                    # Handle incoming messages (e.g., ping/pong, subscription requests)
                    try:
                        message = json.loads(data)
                        if message.get("type") == "ping":
                            await websocket.send_json({
                                "type": "pong",
                                "timestamp": datetime.now(timezone.utc).isoformat()
                            })
                        elif message.get("type") == "subscribe":
                            # Handle subscription requests (future feature)
                            pass
                    except json.JSONDecodeError:
                        # Intentional fallback for this recoverable condition.
                        pass
                except asyncio.TimeoutError:
                    # No message received, send heartbeat
                    heartbeat_count += 1
                    await websocket.send_json({
                        "type": "heartbeat",
                        "data": {
                            "count": heartbeat_count,
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "status": "active",
                            "connections": ws_manager.get_connection_count()
                        }
                    })
                
            except ConnectionResetError:
                logger.info(f"WebSocket connection reset by client {client_host}")
                break
            except Exception as send_error:
                logger.warning(f"Error in WebSocket loop for {client_host}: {send_error}")
                break
                
    except WebSocketDisconnect:
        logger.info(f"WebSocket client {client_host} disconnected normally")
    except ConnectionResetError:
        logger.info(f"WebSocket connection reset by client {client_host}")
    except Exception as e:
        logger.error(f"WebSocket error with client {client_host}: {e}")
    finally:
        await ws_manager.disconnect(websocket)
        logger.info(f"WebSocket connection with {client_host} closed")

if __name__ == "__main__":
    print("[ONYX] Starting ONYX Security Intelligence Platform - Production Server")
    print(f"[DOCS] API Documentation: {settings.backend_url or f'http://{settings.host}:{settings.port}'}/docs")
    print(f"[HEALTH] Health Check: {settings.backend_url or f'http://{settings.host}:{settings.port}'}/health")
    print(f"[FRONTEND] Frontend should run on: {settings.frontend_url or 'Frontend URL not configured'}")
    
    uvicorn.run(
        "app:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level=settings.log_level.lower()
    )
