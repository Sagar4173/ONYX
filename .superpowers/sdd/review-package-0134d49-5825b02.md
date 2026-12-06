5825b02 Phase 4 T1: scikit-learn dep + Phase 4 config surface (spec 2.4/4.4/5.1)
 backend/config.py                   |  9 +++++++++
 backend/requirements.txt            |  1 +
 backend/tests/test_config_phase4.py | 14 ++++++++++++++
 3 files changed, 24 insertions(+)
diff --git a/backend/config.py b/backend/config.py
index 7d88dc7..172b15e 100644
--- a/backend/config.py
+++ b/backend/config.py
@@ -208,20 +208,29 @@ class Settings(BaseSettings):
     auto_fix_max_diff_lines: int = Field(default=50, env="AUTO_FIX_MAX_DIFF_LINES")
     # Loop caps (spec 4.3.5): Agent(retries={'tools': fix_agent_max_tool_retries})
     # bounds model turns to 1 + retries = 3 by default ("<=3 LLM turns").
     fix_agent_max_tool_retries: int = Field(default=2, env="FIX_AGENT_MAX_TOOL_RETRIES")
     fix_agent_output_token_limit: int = Field(default=4000, env="FIX_AGENT_OUTPUT_TOKEN_LIMIT")
     # Inbound prompt-injection screening via llama-prompt-guard-2 (spec 4.3.6).
     injection_screen_enabled: bool = Field(default=True, env="INJECTION_SCREEN_ENABLED")
     injection_screen_fail_open: bool = Field(default=True, env="INJECTION_SCREEN_FAIL_OPEN")
     injection_screen_model: str = Field(default="meta-llama/llama-prompt-guard-2-86m", env="INJECTION_SCREEN_MODEL")
 
+    # --- Phase 4: Investigate agent + ML triage (spec 4.4, 5.1 P4) --------
+    investigate_agent_enabled: bool = Field(default=True, env="INVESTIGATE_AGENT_ENABLED")
+    investigate_agent_max_tool_retries: int = Field(default=2, env="INVESTIGATE_AGENT_MAX_TOOL_RETRIES")
+    investigate_agent_output_token_limit: int = Field(default=3000, env="INVESTIGATE_AGENT_OUTPUT_TOKEN_LIMIT")
+    # IsolationForest activation gate: stays OFF until real scan history exists.
+    ml_isolation_forest_enabled: bool = Field(default=False, env="ML_ISOLATION_FOREST_ENABLED")
+    ml_min_training_scans: int = Field(default=30, env="ML_MIN_TRAINING_SCANS")
+    ml_training_window_days: int = Field(default=90, env="ML_TRAINING_WINDOW_DAYS")
+
     # WebSocket
     websocket_heartbeat_interval: int = Field(default=30, env="WEBSOCKET_HEARTBEAT_INTERVAL")
     
     # Monitoring
     sentry_dsn: str = Field(default="", env="SENTRY_DSN")
     enable_prometheus: bool = Field(default=True, env="ENABLE_PROMETHEUS")
 
     # Storage
     temp_dir: str = Field(default="/tmp/onyx", env="TEMP_DIR")
     cleanup_after_scan: bool = Field(default=True, env="CLEANUP_AFTER_SCAN")
diff --git a/backend/requirements.txt b/backend/requirements.txt
index 0f0e794..6da6df7 100644
--- a/backend/requirements.txt
+++ b/backend/requirements.txt
@@ -50,20 +50,21 @@ aiosmtplib>=3.0.1
 jinja2>=3.1.2
 
 # Git operations
 GitPython>=3.1.40
 
 # AI and Machine Learning
 openai>=1.3.7
 google-genai>=1.0.0
 sqlite-vec>=0.1.0   # Phase 2 RAG: vector search in knowledge.db (spec 2.4)
 pydantic-ai-slim[openai]>=2.54.0,<3   # Phase 3 fix-agent (spec 4.2)
+scikit-learn>=1.5.0   # Phase 4 IsolationForest (spec 2.4, 5.1 P4)
 
 # PDF generation
 reportlab>=4.0.7
 
 # ============================================================================
 # Security Scanning Tools - CORE (Always Available)
 # ============================================================================
 bandit>=1.7.5           # Python SAST scanner - FULLY IMPLEMENTED
 safety>=2.3.5           # Python dependency vulnerability scanner - FULLY IMPLEMENTED
 detect-secrets>=1.4.0   # Secrets detection - FULLY IMPLEMENTED
diff --git a/backend/tests/test_config_phase4.py b/backend/tests/test_config_phase4.py
new file mode 100644
index 0000000..3a54cac
--- /dev/null
+++ b/backend/tests/test_config_phase4.py
@@ -0,0 +1,14 @@
+"""Phase 4 settings surface (spec 2.4, 4.4, 5.1 P4)."""
+from config import settings
+
+
+def test_investigate_agent_defaults():
+    assert settings.investigate_agent_enabled is True
+    assert settings.investigate_agent_max_tool_retries == 2
+    assert settings.investigate_agent_output_token_limit == 3000
+
+
+def test_ml_gate_defaults_off():
+    assert settings.ml_isolation_forest_enabled is False
+    assert settings.ml_min_training_scans == 30
+    assert settings.ml_training_window_days == 90
