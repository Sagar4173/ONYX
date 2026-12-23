"""
ONYX Service Registry
=====================

Centralized service initialization and management.
All services are initialized once and shared across the application.

Usage:
    from services.service_registry import ServiceRegistry
    
    # Initialize all services (call once at startup)
    await ServiceRegistry.initialize()
    
    # Get a service
    threat_intel = ServiceRegistry.get_threat_intelligence()
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict

logger = logging.getLogger(__name__)


class ServiceRegistry:
    """
    Centralized service registry for ONYX platform.
    Implements singleton pattern for all security services.
    """
    
    _initialized: bool = False
    _services: Dict[str, Any] = {}
    
    # Service instances
    _threat_intel_engine = None
    _vuln_manager = None
    _scan_orchestrator = None
    _scan_scheduler = None
    
    @classmethod
    def initialize(cls) -> Dict[str, bool]:
        """
        Initialize all services. Safe to call multiple times.
        Returns dict of service initialization status.
        """
        if cls._initialized:
            logger.info("🔄 Services already initialized, skipping...")
            return cls.get_status()
        
        logger.info("🚀 Initializing ONYX Service Registry...")
        status = {}
        
        # Initialize Threat Intelligence Engine
        try:
            from services.security.threat_intelligence import ThreatIntelligenceEngine
            cls._threat_intel_engine = ThreatIntelligenceEngine()
            status["threat_intelligence"] = True
            logger.info("✅ Threat Intelligence Engine initialized")
        except Exception as e:
            logger.warning(f"⚠️ Threat Intelligence Engine failed: {e}")
            status["threat_intelligence"] = False
        
        # Initialize Vulnerability Manager
        try:
            from services.scanning.vulnerability import VulnerabilityManager
            cls._vuln_manager = VulnerabilityManager()
            if cls._threat_intel_engine:
                cls._vuln_manager.set_threat_intelligence(cls._threat_intel_engine)
            status["vulnerability_manager"] = True
            logger.info("✅ Vulnerability Manager initialized")
        except Exception as e:
            logger.warning(f"⚠️ Vulnerability Manager failed: {e}")
            status["vulnerability_manager"] = False

        # Initialize Scan Orchestrator
        try:
            from services.scanning.base import ScanConfig
            from services.scanning.engine import ScanOrchestrator
            config = ScanConfig(
                max_concurrent_scans=3,
                scan_timeout=1800,
                dast_target_allowlist=["localhost", "127.0.0.1"],
                dast_rate_limit=2.0,
                sast_languages=["python", "javascript", "java", "go", "csharp", "cpp"],
                iac_frameworks=["terraform", "cloudformation", "kubernetes", "dockerfile"],
                suppression_file=".security-suppressions.yaml",
                allow_inline_suppressions=True
            )
            cls._scan_orchestrator = ScanOrchestrator(config)
            status["scan_orchestrator"] = True
            logger.info("✅ Scan Orchestrator initialized")
        except Exception as e:
            logger.warning(f"⚠️ Scan Orchestrator failed: {e}")
            status["scan_orchestrator"] = False
        
        # Initialize Scan Scheduler
        try:
            from services.scheduling.scheduler_service import ScanSchedulerService
            cls._scan_scheduler = ScanSchedulerService()
            cls._scan_scheduler.initialize()
            status["scan_scheduler"] = True
            logger.info("✅ Scan Scheduler initialized")
        except Exception as e:
            logger.warning(f"⚠️ Scan Scheduler failed: {e}")
            status["scan_scheduler"] = False
        
        cls._initialized = True
        cls._services = status
        
        successful = sum(1 for v in status.values() if v)
        total = len(status)
        logger.info(f"🎯 Service Registry initialized: {successful}/{total} services active")
        
        return status
    
    @classmethod
    def get_status(cls) -> Dict[str, Any]:
        """Get status of all services"""
        return {
            "initialized": cls._initialized,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "services": {
                "threat_intelligence": cls._threat_intel_engine is not None,
                "vulnerability_manager": cls._vuln_manager is not None,
                "scan_orchestrator": cls._scan_orchestrator is not None,
                "scan_scheduler": cls._scan_scheduler is not None,
            },
            "active_count": sum([
                cls._threat_intel_engine is not None,
                cls._vuln_manager is not None,
                cls._scan_orchestrator is not None,
                cls._scan_scheduler is not None,
            ]),
            "total_services": 4
        }
    
    # Service getters
    @classmethod
    def get_threat_intelligence(cls):
        """Get Threat Intelligence Engine instance"""
        return cls._threat_intel_engine
    
    @classmethod
    def get_vulnerability_manager(cls):
        """Get Vulnerability Manager instance"""
        return cls._vuln_manager
    
    @classmethod
    def get_scan_orchestrator(cls):
        """Get Scan Orchestrator instance"""
        return cls._scan_orchestrator
    
    @classmethod
    def get_scan_scheduler(cls):
        """Get Scan Scheduler instance"""
        return cls._scan_scheduler
    
    @classmethod
    async def shutdown(cls):
        """Gracefully shutdown all services"""
        logger.info("🛑 Shutting down Service Registry...")
        
        # Stop threat intelligence engine if it has a stop method
        if cls._threat_intel_engine and hasattr(cls._threat_intel_engine, 'stop'):
            try:
                await cls._threat_intel_engine.stop()
                logger.info("✅ Threat Intelligence Engine stopped")
            except Exception as e:
                logger.warning(f"⚠️ Error stopping Threat Intelligence Engine: {e}")
        
        # Stop scan scheduler
        if cls._scan_scheduler:
            try:
                await cls._scan_scheduler.stop()
                logger.info("✅ Scan Scheduler stopped")
            except Exception as e:
                logger.warning(f"⚠️ Error stopping Scan Scheduler: {e}")
        
        cls._initialized = False
        logger.info("🛑 Service Registry shutdown complete")


# Convenience functions for backward compatibility
def get_service_status() -> Dict[str, Any]:
    """Get status of all services"""
    return ServiceRegistry.get_status()


def init_all_services() -> Dict[str, bool]:
    """Initialize all services"""
    return ServiceRegistry.initialize()
