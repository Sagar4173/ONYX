"""
Configuration settings for ONYX Security Intelligence Platform
"""
import logging
import os
import tempfile
from typing import Optional
from urllib.parse import urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings with environment variable support"""
    
    # Application
    app_name: str = "ONYX - Security Intelligence Platform"
    app_version: str = "1.0.0"
    debug: bool = Field(default=False, env="DEBUG")
    # Loopback by default; containers and deployments opt in to 0.0.0.0 via HOST.
    host: str = Field(default="127.0.0.1", env="HOST")
    port: int = Field(default=8000, env="PORT")
    workers: int = Field(default=1, env="WORKERS")
    environment: str = Field(default="development", env="ENVIRONMENT")
    
    # URLs
    backend_url: Optional[str] = Field(default=None, env="BACKEND_URL")
    frontend_url: str = Field(default="http://localhost:5173", env="FRONTEND_URL")
    api_base_url: Optional[str] = Field(default=None, env="API_BASE_URL")
    websocket_url: Optional[str] = Field(default=None, env="WEBSOCKET_URL")
    
    # Database
    mongodb_uri: str = Field(..., env="MONGODB_URI")
    database_name: str = Field(default="onyx", env="DATABASE_NAME")
    mongo_password: Optional[str] = Field(default=None, env="MONGO_PASSWORD")
    
    # Security
    secret_key: str = Field(..., env="SECRET_KEY", min_length=32)
    algorithm: str = Field(default="HS256", env="ALGORITHM")
    access_token_expire_minutes: int = Field(default=30, env="ACCESS_TOKEN_EXPIRE_MINUTES")
    refresh_token_expire_days: int = Field(default=30, env="REFRESH_TOKEN_EXPIRE_DAYS")
    force_https: bool = Field(default=False, env="FORCE_HTTPS")
    
    # Authentication
    allow_registration: bool = Field(default=True, env="ALLOW_REGISTRATION")
    require_email_verification: bool = Field(default=True, env="REQUIRE_EMAIL_VERIFICATION")
    max_failed_login_attempts: int = Field(default=5, env="MAX_FAILED_LOGIN_ATTEMPTS")
    account_lockout_duration_minutes: int = Field(default=30, env="ACCOUNT_LOCKOUT_DURATION_MINUTES")

    # Google SSO (OAuth 2.0 via Google Identity Services ID tokens)
    # GOOGLE_CLIENT_ID enables the SSO endpoints + "Continue with Google" on login.
    # GOOGLE_ALLOWED_DOMAINS optionally restricts SSO to a comma-separated domain allowlist.
    google_client_id: Optional[str] = Field(default=None, env="GOOGLE_CLIENT_ID")
    google_allowed_domains: str = Field(default="", env="GOOGLE_ALLOWED_DOMAINS")

    @property
    def google_sso_enabled(self) -> bool:
        return bool(self.google_client_id)
    
    # AI Configuration
    # Supported providers: auto (follows ai_provider_chain), ollama, openai, gemini, groq, openrouter
    ai_provider: str = Field(default="auto", env="AI_PROVIDER")
    # Failover chain used when ai_provider=auto (left -> right)
    ai_provider_chain: str = Field(default="gemini,groq,openrouter,ollama", env="AI_PROVIDER_CHAIN")

    # OpenAI (legacy fallback)
    openai_api_key: Optional[str] = Field(default=None, env="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", env="OPENAI_MODEL")
    openai_max_tokens: int = Field(default=2000, env="OPENAI_MAX_TOKENS")

    # Google Gemini (primary free-tier provider)
    gemini_api_key: Optional[str] = Field(default=None, env="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.5-flash", env="GEMINI_MODEL")
    gemini_max_tokens: int = Field(default=2000, env="GEMINI_MAX_TOKENS")

    # Groq (free-tier fallback, OpenAI-compatible API)
    groq_api_key: Optional[str] = Field(default=None, env="GROQ_API_KEY")
    groq_model: str = Field(default="openai/gpt-oss-120b", env="GROQ_MODEL")

    # OpenRouter (free-tier fallback, OpenAI-compatible API)
    openrouter_api_key: Optional[str] = Field(default=None, env="OPENROUTER_API_KEY")
    openrouter_model: str = Field(default="nvidia/nemotron-3.5-lightning:free", env="OPENROUTER_MODEL")

    # Ollama (self-hosted local LLM, dev only)
    ai_local_base_url: str = Field(default="http://ollama:11434/v1", env="AI_LOCAL_BASE_URL")
    ai_local_model: str = Field(default="qwen2.5-coder:7b", env="AI_LOCAL_MODEL")
    ai_local_timeout: int = Field(default=120, env="AI_LOCAL_TIMEOUT")

    # AI gateway governance (budget protection)
    ai_rate_limit_rpm: int = Field(default=15, env="AI_RATE_LIMIT_RPM")      # per provider, per minute
    ai_rate_limit_rpd: int = Field(default=500, env="AI_RATE_LIMIT_RPD")     # per provider, per day
    ai_cache_ttl_days: int = Field(default=7, env="AI_CACHE_TTL_DAYS")
    ai_enrich_top_n: int = Field(default=10, env="AI_ENRICH_TOP_N")          # findings enriched per scan
    ai_post_scan_concurrency: int = Field(default=2, env="AI_POST_SCAN_CONCURRENCY")

    # --- Phase 2: RAG / knowledge retrieval --------------------------------
    knowledge_db_path: str = Field(default="data/knowledge.db", env="KNOWLEDGE_DB_PATH")
    ml_anomaly_db_path: str = Field(default="data/ml_anomaly_detection.db", env="ML_ANOMALY_DB_PATH")
    ml_models_path: str = Field(default="data/ml_models", env="ML_MODELS_PATH")
    ai_embed_model: str = Field(default="gemini-embedding-2", env="AI_EMBED_MODEL")
    ai_embed_local_model: str = Field(default="nomic-embed-text", env="AI_EMBED_LOCAL_MODEL")
    ai_embed_dimensions: int = Field(default=768, env="AI_EMBED_DIMENSIONS")
    ai_embed_batch_size: int = Field(default=16, env="AI_EMBED_BATCH_SIZE")
    rag_top_k: int = Field(default=6, env="RAG_TOP_K")
    rag_rrf_k: int = Field(default=60, env="RAG_RRF_K")
    rag_max_context_chars: int = Field(default=6000, env="RAG_MAX_CONTEXT_CHARS")

    # Notifications
    slack_webhook_url: Optional[str] = Field(default=None, env="SLACK_WEBHOOK_URL")
    teams_webhook_url: Optional[str] = Field(default=None, env="TEAMS_WEBHOOK_URL")
    
    # Email Configuration
    email_enabled: bool = Field(default=False, env="EMAIL_ENABLED")
    smtp_server: Optional[str] = Field(default=None, env="SMTP_SERVER")
    smtp_port: int = Field(default=587, env="SMTP_PORT")
    smtp_username: Optional[str] = Field(default=None, env="SMTP_USERNAME") 
    smtp_password: Optional[str] = Field(default=None, env="SMTP_PASSWORD")
    smtp_use_tls: bool = Field(default=True, env="SMTP_USE_TLS")
    smtp_use_ssl: bool = Field(default=False, env="SMTP_USE_SSL")
    email_from: Optional[str] = Field(default=None, env="EMAIL_FROM")
    email_from_name: str = Field(default="ONYX Platform", env="EMAIL_FROM_NAME")
    
    # Email Provider Presets (for easy configuration)
    # Options: gmail, outlook, sendgrid, custom
    email_provider: Optional[str] = Field(default=None, env="EMAIL_PROVIDER")

    # Public contact form delivery target (defaults to EMAIL_FROM when unset)
    contact_inbox: Optional[str] = Field(default=None, env="CONTACT_INBOX")
    
    slack_channel: str = Field(default="#dev-alerts", env="SLACK_CHANNEL")
    
    # Rate Limiting
    rate_limit_requests: int = Field(default=100, env="RATE_LIMIT_REQUESTS")
    rate_limit_window: int = Field(default=3600, env="RATE_LIMIT_WINDOW")  # 1 hour
    rate_limit_per_minute: int = Field(default=1000, env="RATE_LIMIT_PER_MINUTE")
    rate_limit_burst: int = Field(default=100, env="RATE_LIMIT_BURST")
    
    # CORS
    cors_origins: str = Field(
        default="", 
        env="CORS_ORIGINS"
    )
    allowed_origins: str = Field(default="", env="ALLOWED_ORIGINS")

    # Proxy handling
    # Only enable when the app is behind a trusted reverse proxy that strips
    # client-supplied X-Forwarded-For headers.
    trust_proxy_headers: bool = Field(default=False, env="TRUST_PROXY_HEADERS")
    
    # ============================================================================
    # Scanner Configuration - Core Scanners (Always Available)
    # ============================================================================
    enable_semgrep: bool = Field(default=True, env="ENABLE_SEMGREP")
    enable_bandit: bool = Field(default=True, env="ENABLE_BANDIT")
    enable_safety: bool = Field(default=True, env="ENABLE_SAFETY")
    enable_gitleaks: bool = Field(default=True, env="ENABLE_GITLEAKS")
    
    # ============================================================================
    # Scanner Configuration - Optional Scanners (Require External Installation)
    # ============================================================================
    # These scanners require external tools to be installed on the system.
    # Set to True only if the corresponding tool is available.
    enable_trivy: bool = Field(default=False, env="ENABLE_TRIVY")  # Container scanning
    enable_lynis: bool = Field(default=False, env="ENABLE_LYNIS")  # Infrastructure audit
    enable_zap: bool = Field(default=False, env="ENABLE_ZAP")      # DAST - requires ZAP daemon
    enable_nuclei: bool = Field(default=False, env="ENABLE_NUCLEI")  # DAST - requires nuclei binary
    enable_codeql: bool = Field(default=False, env="ENABLE_CODEQL")  # SAST - requires CodeQL CLI
    enable_checkov: bool = Field(default=False, env="ENABLE_CHECKOV")  # IaC scanning

    # Comma-separated allowed DAST target hosts (supports wildcard hosts and
    # host/port entries). When empty, project scans allow explicit public URLs
    # while blocking loopback/private/link-local targets.
    dast_target_allowlist: str = Field(default="", env="DAST_TARGET_ALLOWLIST")
    
    # Scan settings
    scan_timeout: int = Field(default=300, env="SCAN_TIMEOUT")
    max_concurrent_scans: int = Field(default=3, env="MAX_CONCURRENT_SCANS")

    # Deterministic scanner used by E2E/CI. Never enable in production.
    use_mock_scanners: bool = Field(default=False, env="USE_MOCK_SCANNERS")
    
    # Custom security rules
    custom_semgrep_rules_repo: Optional[str] = Field(default=None, env="CUSTOM_SEMGREP_RULES_REPO")
    custom_gitleaks_config: Optional[str] = Field(default=None, env="CUSTOM_GITLEAKS_CONFIG")
    
    # Trivy configuration (only used if enable_trivy=True)
    trivy_cache_dir: str = Field(
        default_factory=lambda: os.path.join(tempfile.gettempdir(), "trivy-cache"),
        env="TRIVY_CACHE_DIR",
    )
    trivy_db_update_interval: int = Field(default=24, env="TRIVY_DB_UPDATE_INTERVAL")  # hours
    
    # Optional Redis-backed shared state (rate limits, WebSocket fan-out,
    # scheduler leases). Leave unset for single-worker in-process behavior.
    redis_url: Optional[str] = Field(default=None, env="REDIS_URL")
    redis_key_prefix: str = Field(default="onyx", env="REDIS_KEY_PREFIX")
    schedule_lock_ttl_seconds: int = Field(
        default=3600, env="SCHEDULE_LOCK_TTL_SECONDS"
    )
    # How often each backend worker reconciles its APScheduler jobs with the
    # schedules stored in MongoDB. 0 disables the background reconciliation.
    schedule_sync_interval_seconds: int = Field(
        default=60, env="SCHEDULE_SYNC_INTERVAL_SECONDS"
    )
    # Lifetime of a shared scan-cancellation flag. Must exceed the longest scan
    # runtime so a runner on another worker cannot miss the stop request.
    scan_cancel_ttl_seconds: int = Field(
        default=86400, env="SCAN_CANCEL_TTL_SECONDS"
    )
    
    # Logging
    log_level: str = Field(default="INFO", env="LOG_LEVEL")
    log_file: str = Field(default="logs/app.log", env="LOG_FILE")
    log_max_size: int = Field(default=10*1024*1024, env="LOG_MAX_SIZE")  # 10MB
    log_backup_count: int = Field(default=5, env="LOG_BACKUP_COUNT")
    
    # Scanner paths (for optional scanners)
    semgrep_path: str = Field(default="semgrep", env="SEMGREP_PATH")
    trivy_path: str = Field(default="trivy", env="TRIVY_PATH")
    gitleaks_path: str = Field(default="gitleaks", env="GITLEAKS_PATH")
    lynis_path: str = Field(default="lynis", env="LYNIS_PATH")
    zap_api_url: str = Field(default="http://localhost:8080", env="ZAP_API_URL")
    nuclei_path: str = Field(default="nuclei", env="NUCLEI_PATH")
    codeql_path: str = Field(default="codeql", env="CODEQL_PATH")
    bandit_path: str = Field(default="bandit", env="BANDIT_PATH")
    safety_path: str = Field(default="safety", env="SAFETY_PATH")
    
    # Git operations
    git_clone_timeout: int = Field(default=300, env="GIT_CLONE_TIMEOUT")  # 5 minutes
    git_scan_timeout: int = Field(default=600, env="GIT_SCAN_TIMEOUT")   # 10 minutes

    # PR security gate
    gate_enabled: bool = Field(default=True, env="GATE_ENABLED")
    gate_scan_timeout_seconds: int = Field(default=600, env="GATE_SCAN_TIMEOUT_SECONDS")
    gate_semgrep_rules: str = Field(default="p/ci", env="GATE_SEMGREP_RULES")

    # GitHub App gate (2A)
    github_app_enabled: bool = Field(default=False, env="GITHUB_APP_ENABLED")
    github_app_id: Optional[str] = Field(default=None, env="GITHUB_APP_ID")
    github_app_private_key: Optional[str] = Field(
        default=None, env="GITHUB_APP_PRIVATE_KEY"
    )
    github_webhook_secret: Optional[str] = Field(
        default=None, env="GITHUB_WEBHOOK_SECRET"
    )
    github_api_url: str = Field(
        default="https://api.github.com", env="GITHUB_API_URL"
    )
    github_host: str = Field(default="github.com", env="GITHUB_HOST")
    github_webhook_max_bytes: int = Field(
        default=5_000_000, env="GITHUB_WEBHOOK_MAX_BYTES"
    )
    gate_stale_run_seconds: int = Field(
        default=3600, env="GATE_STALE_RUN_SECONDS"
    )
    gate_recovery_interval_seconds: int = Field(
        default=300, env="GATE_RECOVERY_INTERVAL_SECONDS"
    )

    # Optional GitHub OAuth App connection (separate from GitHub App gate)
    github_oauth_client_id: str = Field(default="", env="GITHUB_OAUTH_CLIENT_ID")
    github_oauth_client_secret: str = Field(default="", env="GITHUB_OAUTH_CLIENT_SECRET")
    github_oauth_redirect_uri: str = Field(default="", env="GITHUB_OAUTH_REDIRECT_URI")

    @property
    def github_oauth_configured(self) -> bool:
        client_id = self.github_oauth_client_id.strip()
        client_secret = self.github_oauth_client_secret.strip()
        redirect_uri = self.github_oauth_redirect_uri.strip()
        if not (client_id and client_secret and redirect_uri):
            return False
        try:
            parsed = urlparse(redirect_uri)
        except ValueError:
            return False
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return False
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            return False
        if self.environment.lower() == "production" and parsed.scheme != "https":
            return False
        return True

    @field_validator("github_api_url")
    @classmethod
    def _validate_github_api_url(cls, value: str) -> str:
        value = (value or "").strip().rstrip("/")
        if not value.startswith("https://"):
            raise ValueError("GITHUB_API_URL must use https://")
        return value

    @field_validator(
        "github_webhook_max_bytes",
        "gate_stale_run_seconds",
        "gate_recovery_interval_seconds",
    )
    @classmethod
    def _validate_positive_limits(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("GitHub App limits must be positive")
        return value

    # Webhooks
    webhook_secret: Optional[str] = Field(default=None, env="WEBHOOK_SECRET")
    
    # Auto-Fix PRs
    auto_fix_branch_prefix: str = Field(default="onyx-auto-fix/", env="AUTO_FIX_BRANCH_PREFIX")
    auto_fix_pr_title_prefix: str = Field(default="[ONYX Auto-Fix] ", env="AUTO_FIX_PR_TITLE_PREFIX")

    # --- Phase 3: Agentic fix-agent + AI safety (spec 4.2-4.5) ------------
    # Human approval ON by default: propose -> gates -> pending fix stored;
    # the PR is opened only by an explicit approve call (spec 4.3.4).
    auto_fix_requires_approval: bool = Field(default=True, env="AUTO_FIX_REQUIRES_APPROVAL")
    # Dry-run: compute + gate + show the diff; never persist, push, or open PRs.
    auto_fix_dry_run: bool = Field(default=False, env="AUTO_FIX_DRY_RUN")
    auto_fix_max_diff_lines: int = Field(default=50, env="AUTO_FIX_MAX_DIFF_LINES")
    # Loop caps (spec 4.3.5): Agent(retries={'tools': fix_agent_max_tool_retries})
    # bounds model turns to 1 + retries = 3 by default ("<=3 LLM turns").
    fix_agent_max_tool_retries: int = Field(default=2, env="FIX_AGENT_MAX_TOOL_RETRIES")
    fix_agent_output_token_limit: int = Field(default=4000, env="FIX_AGENT_OUTPUT_TOKEN_LIMIT")
    # Inbound prompt-injection screening via llama-prompt-guard-2 (spec 4.3.6).
    injection_screen_enabled: bool = Field(default=True, env="INJECTION_SCREEN_ENABLED")
    injection_screen_fail_open: bool = Field(default=True, env="INJECTION_SCREEN_FAIL_OPEN")
    injection_screen_model: str = Field(default="meta-llama/llama-prompt-guard-2-86m", env="INJECTION_SCREEN_MODEL")

    # --- Phase 4: Investigate agent + ML triage (spec 4.4, 5.1 P4) --------
    investigate_agent_enabled: bool = Field(default=True, env="INVESTIGATE_AGENT_ENABLED")
    investigate_agent_max_tool_retries: int = Field(default=2, env="INVESTIGATE_AGENT_MAX_TOOL_RETRIES")
    investigate_agent_output_token_limit: int = Field(default=3000, env="INVESTIGATE_AGENT_OUTPUT_TOKEN_LIMIT")
    # IsolationForest activation gate: stays OFF until real scan history exists.
    ml_isolation_forest_enabled: bool = Field(default=False, env="ML_ISOLATION_FOREST_ENABLED")
    ml_min_training_scans: int = Field(default=30, env="ML_MIN_TRAINING_SCANS")
    ml_training_window_days: int = Field(default=90, env="ML_TRAINING_WINDOW_DAYS")

    # WebSocket
    websocket_heartbeat_interval: int = Field(default=30, env="WEBSOCKET_HEARTBEAT_INTERVAL")
    
    # Monitoring
    sentry_dsn: str = Field(default="", env="SENTRY_DSN")
    enable_prometheus: bool = Field(default=True, env="ENABLE_PROMETHEUS")
    enable_docs: bool = Field(default=True, env="ENABLE_DOCS")

    # Storage
    temp_dir: str = Field(
        default_factory=lambda: os.path.join(tempfile.gettempdir(), "onyx"),
        env="TEMP_DIR",
    )
    cleanup_after_scan: bool = Field(default=True, env="CLEANUP_AFTER_SCAN")
    # Optional root for the rule-validation repository test. Leave empty to
    # disable repository testing; client-supplied paths are rejected.
    rule_test_repo_root: str = Field(default="", env="RULE_TEST_REPO_ROOT")
    
    @property
    def cors_origins_list(self) -> list[str]:
        """Convert CORS_ORIGINS string to list"""
        if self.cors_origins and self.cors_origins.strip():
            origins = [origin.strip() for origin in self.cors_origins.split(",")]
            return [origin for origin in origins if origin]
        if self.environment.lower() == "production":
            return []  # Configure CORS_ORIGINS or ALLOWED_ORIGINS env var for production
        return ["http://localhost:3000", "http://localhost:5173", "http://127.0.0.1:3000", "http://127.0.0.1:5173"]
    
    def provider_chain(self) -> list[str]:
        """Ordered provider names for the configured AI provider mode."""
        if self.ai_provider.lower() != "auto":
            return [self.ai_provider.lower()]
        return [p.strip().lower() for p in self.ai_provider_chain.split(",") if p.strip()]

    def _provider_configured(self, name: str) -> bool:
        """Whether a provider has credentials (ollama needs none)."""
        if name == "ollama":
            return True
        keys = {
            "openai": self.openai_api_key,
            "gemini": self.gemini_api_key,
            "groq": self.groq_api_key,
            "openrouter": self.openrouter_api_key,
        }
        key = keys.get(name)
        return bool(key) and len(key) > 10

    def configured_provider_chain(self) -> list[str]:
        """Chain entries that are actually usable right now."""
        chain = [name for name in self.provider_chain() if self._provider_configured(name)]
        if self.ai_provider.lower() != "auto":
            return chain
        # Legacy installs may only have OPENAI_API_KEY set; keep it as a last resort.
        if self._provider_configured("openai") and "openai" not in chain:
            chain.append("openai")
        return chain

    def validate_ai_config(self) -> tuple[bool, str]:
        """
        Validate that the selected AI provider has a valid API key configured.
        Returns (is_valid, message) tuple.
        """
        provider = self.ai_provider.lower()
        if provider == "auto":
            chain = self.configured_provider_chain()
            if not chain:
                return False, "No AI providers configured for AI_PROVIDER_CHAIN"
            return True, "Auto AI chain: " + " -> ".join(chain)
        if provider == "ollama":
            return True, "Ollama local AI configured"
        if provider not in ("openai", "gemini", "groq", "openrouter"):
            return False, (
                f"Unknown AI provider: {provider}. "
                "Use 'auto', 'ollama', 'openai', 'gemini', 'groq', or 'openrouter'"
            )
        api_key = getattr(self, f"{provider}_api_key")
        if api_key and len(api_key) > 10:
            return True, f"{provider.capitalize()} configuration valid"
        return False, f"{provider.upper()}_API_KEY is required when ai_provider={provider}"

    @property
    def ai_available(self) -> bool:
        """Check if AI functionality is properly configured"""
        is_valid, _ = self.validate_ai_config()
        return is_valid
    
    model_config = {"extra": "ignore", "env_file": ".env", "env_file_encoding": "utf-8", "case_sensitive": False}


_EMAIL_PROVIDER_PRESETS = frozenset({"gmail", "outlook", "yahoo", "sendgrid"})


def is_email_delivery_configured(cfg: "Settings") -> bool:
    """Return whether outbound SMTP delivery has enough non-placeholder config.

    Mirrors the fields EmailService actually needs. Unauthenticated custom SMTP
    relays are allowed when both credentials are empty; the known provider
    presets always require SMTP login.
    """
    if not bool(getattr(cfg, "email_enabled", False)):
        return False

    provider = str(getattr(cfg, "email_provider", "") or "").strip().lower()
    smtp_server = str(getattr(cfg, "smtp_server", "") or "").strip()
    if provider not in _EMAIL_PROVIDER_PRESETS and (
        not smtp_server or "REPLACE_WITH" in smtp_server
    ):
        return False

    username = str(getattr(cfg, "smtp_username", "") or "").strip()
    password = str(getattr(cfg, "smtp_password", "") or "").strip()
    email_from = str(getattr(cfg, "email_from", "") or "").strip()
    sender = email_from or username
    if "@" not in sender or "REPLACE_WITH" in sender:
        return False

    if "REPLACE_WITH" in username or "REPLACE_WITH" in password:
        return False
    if provider in _EMAIL_PROVIDER_PRESETS and not (username and password):
        return False
    if bool(username) != bool(password):
        return False
    return True


def get_log_level() -> int:
    """Convert string log level to logging constant"""
    level_map = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
        "CRITICAL": logging.CRITICAL,
    }
    return level_map.get(settings.log_level.upper(), logging.INFO)


def validate_settings_on_startup():
    """
    Validate critical settings on application startup.
    Logs warnings for missing optional but recommended settings.
    """
    logger = logging.getLogger(__name__)
    
    # Validate AI configuration
    is_valid, message = settings.validate_ai_config()
    if not is_valid:
        logger.warning(f"⚠️ AI Configuration Issue: {message}")
        logger.warning("⚠️ AI-powered features (remediation, analysis) will be unavailable.")
    else:
        logger.info(f"✅ AI Configuration: {message}")

    configured = settings.configured_provider_chain()
    if "ollama" in configured:
        logger.info(
            f"✅ Ollama local AI configured at {settings.ai_local_base_url} (model: {settings.ai_local_model})"
        )
    cloud = [p for p in configured if p != "ollama"]
    if len(cloud) >= 2:
        logger.info(f"ℹ️ Cloud AI providers available: {', '.join(cloud)}")
    elif len(cloud) == 1:
        logger.info(f"ℹ️ One cloud AI provider available: {cloud[0]}")
    elif not configured:
        logger.warning("⚠️ No AI provider configured - AI features disabled")

    # Check email configuration
    email_ready = is_email_delivery_configured(settings)
    if settings.email_enabled and not email_ready:
        logger.warning(
            "⚠️ EMAIL_ENABLED=true but SMTP delivery is incomplete; configure "
            "SMTP_SERVER (or EMAIL_PROVIDER), EMAIL_FROM, and SMTP credentials"
        )
    if settings.require_email_verification and not email_ready:
        logger.warning(
            "⚠️ REQUIRE_EMAIL_VERIFICATION=true but email delivery is not fully "
            "configured; new registrations will be rejected until SMTP is ready"
        )
    if settings.allow_registration and not settings.require_email_verification:
        logger.warning(
            "⚠️ ALLOW_REGISTRATION=true with REQUIRE_EMAIL_VERIFICATION=false; "
            "new accounts become active without verifying their email"
        )
    
    # Check webhook authentication (fails closed when unset)
    if not settings.webhook_secret:
        logger.warning("⚠️ WEBHOOK_SECRET is not set - the webhook endpoint will return 503 until it is configured")
    
    # Check Google SSO configuration
    if settings.google_client_id and not settings.google_allowed_domains.strip():
        logger.warning("⚠️ GOOGLE_CLIENT_ID is set but GOOGLE_ALLOWED_DOMAINS is empty - any Google account can sign in")
    
    return is_valid


# Global settings instance
settings = Settings()

# Validate settings on import (warnings logged)
try:
    validate_settings_on_startup()
except Exception as e:
    logging.getLogger(__name__).error(f"Settings validation error: {e}")
