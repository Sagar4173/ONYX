"""
Enhanced Custom Rule Engine with Security Boundaries
This module provides secure rule management with comprehensive validation
"""
import hashlib
import json
import logging
import os
import re
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

import yaml


# Helper function for timezone-aware UTC datetime
def _utc_now() -> datetime:
    return datetime.now(timezone.utc)

from pydantic import BaseModel, Field, validator

from config import settings
from utils.log_sanitization import sanitize_log_value

from .rule_security import (
    AllowedLanguage,
    AllowedRuleType,
    RuleExecutionLimits,
    RuleSecurityError,
    RuleTestingFramework,
    SecureRuleValidator,
    SeverityLevel,
)

logger = logging.getLogger(__name__)

# Rule and template identifiers become file stems on disk. Restrict them to the
# same alphabet the API already enforces before joining them to a path.
_IDENTIFIER_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,49}$")


def _safe_member_path(base: Path, identifier: str, suffix: str) -> Optional[Path]:
    """Return ``base/identifier+suffix`` only when it stays inside ``base``.

    The identifier allowlist rejects path separators before a path is built,
    and ``realpath`` plus the prefix check is the normalization pattern used
    to prove containment to static analysis.
    """
    if not isinstance(identifier, str):
        return None
    safe_name = os.path.basename(identifier)
    if safe_name != identifier or not _IDENTIFIER_RE.fullmatch(safe_name):
        return None
    base_path = os.path.realpath(str(base))
    candidate = os.path.realpath(os.path.join(base_path, f"{safe_name}{suffix}"))
    if not candidate.startswith(base_path + os.sep):
        return None
    return Path(candidate)


def _find_member(
    base: Path, identifier: str, suffixes: tuple[str, ...]
) -> Optional[Path]:
    """Find an existing member without building a path from the identifier.

    The identifier is only compared with directory entries; the returned path
    is resolved and must remain directly inside ``base``. This rejects symlinks
    and Windows junctions that point outside the rules or templates directory.
    """
    if not isinstance(identifier, str) or not _IDENTIFIER_RE.fullmatch(identifier):
        return None
    try:
        resolved_base = base.resolve()
        entries = list(base.iterdir())
    except OSError:
        return None
    for suffix in suffixes:
        for entry in entries:
            if entry.suffix != suffix or entry.stem != identifier:
                continue
            try:
                if not entry.is_file():
                    continue
                resolved = entry.resolve()
            except (OSError, RuntimeError):
                continue
            if resolved.parent != resolved_base:
                continue
            return resolved
    return None


def _is_safe_glob_pattern(pattern: str) -> bool:
    """Reject absolute and parent-traversing glob patterns."""
    if not isinstance(pattern, str) or not pattern or len(pattern) > 200:
        return False
    normalized = pattern.replace("\\", "/")
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:", pattern):
        return False
    return all(part != ".." for part in normalized.split("/"))


def _lookup_key(value: str) -> Optional[str]:
    """Normalize a path spelling into a key without touching the filesystem.

    The request is only ever compared with directory entries discovered by the
    server, so no caller-supplied string is joined into a filesystem path.
    """
    text = value.strip().replace("\\", "/")
    drive = ""
    if len(text) >= 2 and text[1] == ":" and text[0].isalpha():
        drive = text[0].lower()
        text = text[2:]
    absolute = text.startswith("/")
    if drive and not absolute:
        return None
    parts: List[str] = []
    for part in text.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if not parts:
                return None
            parts.pop()
            continue
        parts.append(part)
    joined = "/".join(parts)
    key = f"abs:{drive}/{joined}" if absolute else f"rel:{joined}"
    return key.casefold() if os.name == "nt" else key


def _is_contained(path: str, root: str) -> bool:
    """Return whether ``path`` is ``root`` or a descendant of it."""
    prefix = root if root.endswith(os.sep) else root + os.sep
    return path == root or path.startswith(prefix)


def _iter_contained_directories(
    root_path: str,
) -> Iterator[tuple[tuple[str, ...], str]]:
    """Yield ``(relative_parts, resolved_path)`` for directories under a root.

    Reparse points (symlinks and Windows junctions) are never traversed, and
    every resolved entry must remain under the configured root.
    """
    stack = [((), root_path)]
    seen = {os.path.normcase(root_path)}
    while stack:
        parts, directory = stack.pop()
        yield parts, directory
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    try:
                        if entry.is_symlink() or getattr(
                            entry, "is_junction", lambda: False
                        )():
                            continue
                        if not entry.is_dir(follow_symlinks=False):
                            continue
                        resolved = os.path.realpath(entry.path)
                    except OSError:
                        continue
                    if not _is_contained(resolved, root_path):
                        continue
                    identity = os.path.normcase(resolved)
                    if identity in seen:
                        continue
                    seen.add(identity)
                    stack.append((parts + (entry.name,), resolved))
        except OSError:
            continue


def _iter_repo_files(repo_root: Path, pattern: str):
    """Yield regular files matching ``pattern`` that stay inside ``repo_root``."""
    if not _is_safe_glob_pattern(pattern):
        return
    resolved_root = repo_root.resolve()
    root_path = os.path.realpath(str(repo_root))
    normalized = os.path.normpath(os.path.join(root_path, pattern))
    if not normalized.startswith(root_path + os.sep):
        return
    safe_pattern = os.path.relpath(normalized, root_path)
    for candidate in repo_root.glob(safe_pattern):
        if not candidate.is_file():
            continue
        try:
            resolved = candidate.resolve()
            resolved.relative_to(resolved_root)
        except (OSError, ValueError):
            continue
        yield resolved


# Use security boundary enums instead of local ones
RuleType = AllowedRuleType
RuleSeverity = SeverityLevel


class RuleStatus(str, Enum):
    ACTIVE = "active"
    DISABLED = "disabled"
    TESTING = "testing"
    DEPRECATED = "deprecated"


class CustomRule(BaseModel):
    """Enhanced custom security rule definition with security boundaries"""
    id: str = Field(..., description="Unique rule identifier")
    name: str = Field(..., description="Human-readable rule name")
    description: str = Field(..., description="Rule description")
    message: str = Field(..., description="Security message shown when rule matches")
    type: AllowedRuleType = Field(..., description="Rule type (restricted)")
    severity: SeverityLevel = Field(..., description="Rule severity (required)")
    status: RuleStatus = Field(default=RuleStatus.TESTING, description="Rule status")
    
    # Rule content (one of these required based on type)
    pattern: Optional[str] = Field(None, description="Regex pattern for regex rules")
    semgrep_rule: Optional[Dict[str, Any]] = Field(None, description="Semgrep rule YAML")
    
    # Metadata (all required for security)
    cwe_ids: List[str] = Field(default_factory=list, description="Associated CWE IDs")
    languages: List[AllowedLanguage] = Field(..., description="Target languages (restricted)")
    file_patterns: List[str] = Field(..., description="File patterns to scan")
    
    # Rule management
    version: str = Field(default="1.0.0", description="Rule version")
    author: str = Field(..., description="Rule author")
    created_at: datetime = Field(default_factory=_utc_now, description="Creation timestamp")
    updated_at: datetime = Field(default_factory=_utc_now, description="Last update timestamp")
    tags: List[str] = Field(default_factory=list, description="Rule tags")
    
    # Testing and validation (required)
    test_cases: List[Dict[str, Any]] = Field(..., description="Test cases (required)")
    category: str = Field(..., description="Rule category for classification")
    
    # Security validation fields
    security_validated: bool = Field(default=False, description="Security validation status")
    validation_errors: List[str] = Field(default_factory=list, description="Validation errors")
    tested_at: Optional[datetime] = Field(None, description="Last test timestamp")
    test_results: Optional[Dict[str, Any]] = Field(None, description="Test results")
    
    @validator('id')
    @classmethod
    def validate_id(cls, v):
        # Enhanced ID validation for security
        if not re.match(r'^[a-z0-9-_]+$', v):
            raise ValueError('Rule ID must contain only lowercase letters, numbers, hyphens, and underscores')
        if len(v) > 50:
            raise ValueError('Rule ID too long (max 50 characters)')
        return v
    
    @validator('name')
    @classmethod
    def validate_name(cls, v):
        if len(v) < 5:
            raise ValueError('Rule name too short (minimum 5 characters)')
        if len(v) > 100:
            raise ValueError('Rule name too long (maximum 100 characters)')
        return v
    
    @validator('description')
    @classmethod
    def validate_description(cls, v):
        if len(v) < 10:
            raise ValueError('Rule description too short (minimum 10 characters)')
        if len(v) > 500:
            raise ValueError('Rule description too long (maximum 500 characters)')
        return v
    
    @validator('test_cases')
    @classmethod
    def validate_test_cases(cls, v):
        if not v:
            raise ValueError('At least one test case is required')
        
        for i, test_case in enumerate(v):
            if 'content' not in test_case:
                raise ValueError(f'Test case {i+1} missing content')
            if 'expected_matches' not in test_case:
                raise ValueError(f'Test case {i+1} missing expected_matches')
            if not isinstance(test_case['expected_matches'], int):
                raise ValueError(f'Test case {i+1} expected_matches must be integer')
        
        return v
    
    @validator('languages')
    @classmethod
    def validate_languages(cls, v):
        if not v:
            raise ValueError('At least one language must be specified')
        return v
    
    @validator('file_patterns')
    @classmethod
    def validate_file_patterns(cls, v):
        if not v:
            raise ValueError('At least one file pattern must be specified')
        return v
    
    @validator('pattern')
    @classmethod
    def validate_pattern(cls, v, values):
        if values.get('type') == RuleType.REGEX and not v:
            raise ValueError('Pattern is required for regex rules')
        if v:
            try:
                re.compile(v)
            except re.error as e:
                raise ValueError(f'Invalid regex pattern: {e}')
        return v
    
    def get_fingerprint(self) -> str:
        """Generate unique fingerprint for rule content"""
        content = {
            'type': self.type,
            'pattern': self.pattern,
            'semgrep_rule': self.semgrep_rule,
            'custom_logic': self.custom_logic
        }
        content_str = json.dumps(content, sort_keys=True)
        return hashlib.sha256(content_str.encode()).hexdigest()[:16]


class RuleTemplate(BaseModel):
    """Template for creating rules"""
    template_id: str
    name: str
    description: str
    category: str
    type: RuleType
    template_content: Dict[str, Any]
    variables: List[Dict[str, Any]] = Field(default_factory=list)
    examples: List[Dict[str, Any]] = Field(default_factory=list)
    cwe_mappings: List[str] = Field(default_factory=list)


class RuleValidationResult(BaseModel):
    """Rule validation result"""
    is_valid: bool
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    test_results: Dict[str, Any] = Field(default_factory=dict)
    performance_metrics: Dict[str, float] = Field(default_factory=dict)


class CustomRuleEngine:
    """Enhanced engine for managing and executing custom security rules with security boundaries"""
    
    def __init__(self, rules_directory: str = "data/rules", templates_directory: str = "configs/rule_templates"):
        self.rules_directory = Path(rules_directory)
        self.templates_directory = Path(templates_directory)
        self.rules_cache: Dict[str, CustomRule] = {}
        self.templates_cache: Dict[str, RuleTemplate] = {}
        
        # Security components
        self.security_validator = SecureRuleValidator()
        self.testing_framework = RuleTestingFramework()
        
        # Create directories if they don't exist
        self.rules_directory.mkdir(parents=True, exist_ok=True)
        self.templates_directory.mkdir(parents=True, exist_ok=True)
        
        # Initialize default templates
        self._initialize_default_templates()
    
    def _initialize_default_templates(self):
        """Initialize default rule templates"""
        default_templates = [
            {
                "template_id": "sql_injection_template",
                "name": "SQL Injection Detection",
                "description": "Template for detecting SQL injection vulnerabilities",
                "category": "injection",
                "type": RuleType.SEMGREP,
                "template_content": {
                    "rules": [{
                        "id": "custom-sql-injection",
                        "message": "Potential SQL injection vulnerability",
                        "severity": "ERROR",
                        "languages": ["python", "javascript", "java"],
                        "pattern-either": [
                            {"pattern": "cursor.execute($QUERY, ...)"},
                            {"pattern": "cursor.execute($QUERY)"}
                        ],
                        "pattern-not": {"pattern": "cursor.execute(\"...\", ...)"}
                    }]
                },
                "variables": [
                    {"name": "query_pattern", "description": "SQL query pattern", "default": "$QUERY"}
                ],
                "cwe_mappings": ["CWE-89"]
            },
            {
                "template_id": "hardcoded_secret_template",
                "name": "Hardcoded Secret Detection",
                "description": "Template for detecting hardcoded secrets",
                "category": "secrets",
                "type": RuleType.REGEX,
                "template_content": {
                    "pattern": r"(?i)(password|secret|key|token)\s*[=:]\s*['\"]([^'\"]{8,})['\"]",
                    "message": "Potential hardcoded secret detected"
                },
                "variables": [
                    {"name": "secret_keywords", "description": "Keywords to detect", "default": "password|secret|key|token"},
                    {"name": "min_length", "description": "Minimum secret length", "default": "8"}
                ],
                "cwe_mappings": ["CWE-798"]
            }
        ]
        
        for template_data in default_templates:
            template = RuleTemplate(**template_data)
            self._save_template(template)
    
    async def load_rule(self, rule_id: str) -> Optional[CustomRule]:
        """Load a rule by ID"""
        if rule_id in self.rules_cache:
            return self.rules_cache[rule_id]

        rule_file = _find_member(self.rules_directory, rule_id, (".yaml", ".json"))
        if rule_file is None:
            logger.warning("Rule not found or identifier outside the rules directory")
            return None

        try:
            with open(rule_file, 'r') as f:
                if rule_file.suffix == '.yaml':
                    rule_data = yaml.safe_load(f)
                else:
                    rule_data = json.load(f)

            rule = CustomRule(**rule_data)
            self.rules_cache[rule_id] = rule
            return rule
        except Exception as e:
            logger.error(f"Error loading rule {sanitize_log_value(rule_id)}: {sanitize_log_value(e)}")
            return None
    
    async def save_rule(self, rule: CustomRule) -> bool:
        """Save a rule to disk with comprehensive security validation"""
        try:
            # Step 1: Comprehensive security validation
            validation_result = await self.validate_rule_security(rule)
            if not validation_result.is_valid:
                logger.error(f"Rule {rule.id} failed security validation: {validation_result.errors}")
                raise RuleSecurityError(f"Security validation failed: {', '.join(validation_result.errors)}")
            
            # Step 2: Test rule with provided test cases
            test_success, test_results = self.testing_framework.test_rule_with_samples(
                rule.dict(), rule.test_cases
            )
            
            if not test_success:
                logger.error(f"Rule {rule.id} failed testing: {test_results}")
                raise RuleSecurityError(f"Rule testing failed: {test_results.get('errors', [])}")
            
            # Step 3: Update rule with validation and test results
            rule.security_validated = True
            rule.validation_errors = []
            rule.tested_at = _utc_now()
            rule.test_results = test_results
            rule.updated_at = _utc_now()
            
            # Step 4: Save to disk
            rule_file = _safe_member_path(self.rules_directory, rule.id, ".yaml")
            if rule_file is None:
                raise RuleSecurityError("Rule identifier is not a safe file name")
            rule_data = rule.dict()
            
            with open(rule_file, 'w') as f:
                yaml.dump(rule_data, f, default_flow_style=False)
            
            self.rules_cache[rule.id] = rule
            logger.info(f"Rule {rule.id} saved successfully with security validation")
            return True
            
        except RuleSecurityError:
            # Re-raise security errors
            raise
        except Exception as e:
            logger.error(f"Error saving rule {rule.id}: {e}")
            return False
    
    async def validate_rule_security(self, rule: CustomRule) -> RuleValidationResult:
        """Comprehensive security validation for a rule"""
        errors = []
        warnings = []
        
        try:
            # Convert rule to dict for validation
            rule_data = rule.dict()
            
            # Step 1: Validate metadata
            metadata_valid, metadata_errors = self.security_validator.validate_rule_metadata(rule_data)
            if not metadata_valid:
                errors.extend(metadata_errors)
            
            # Step 2: Validate rule content
            content_valid, content_errors = self.security_validator.validate_rule_content(rule_data)
            if not content_valid:
                errors.extend(content_errors)
            
            # Step 3: Validate rule safety
            safety_valid, safety_errors = self.security_validator.validate_rule_safety(rule_data)
            if not safety_valid:
                errors.extend(safety_errors)
            
            # Step 4: Additional validations
            
            # Validate execution limits
            if rule.type == AllowedRuleType.REGEX and rule.pattern:
                if len(rule.pattern) > RuleExecutionLimits.MAX_REGEX_LENGTH:
                    errors.append(f"Regex pattern too long: {len(rule.pattern)} > {RuleExecutionLimits.MAX_REGEX_LENGTH}")
            
            # Validate test cases
            if len(rule.test_cases) == 0:
                errors.append("At least one test case is required")
            elif len(rule.test_cases) > 20:
                warnings.append("Large number of test cases may slow down validation")
            
            # Validate languages
            for lang in rule.languages:
                if lang not in [al.value for al in AllowedLanguage]:
                    errors.append(f"Unsupported language: {lang}")
            
            # Performance metrics (placeholder)
            performance_metrics = {
                "validation_time": 0.1,  # TODO: Measure actual validation time
                "complexity_score": len(rule_data.get('pattern', '')) / 100.0
            }
            
            return RuleValidationResult(
                is_valid=len(errors) == 0,
                errors=errors,
                warnings=warnings,
                performance_metrics=performance_metrics
            )
            
        except Exception as e:
            logger.error(f"Error validating rule {rule.id}: {e}")
            return RuleValidationResult(
                is_valid=False,
                errors=[f"Validation error: {str(e)}"],
                warnings=warnings
            )
    
    def _resolve_test_repository(self, test_repository_path: str) -> Optional[Path]:
        """Resolve a caller-supplied repo path inside RULE_TEST_REPO_ROOT.

        Rule testing reads arbitrary files, so it must never accept a path
        chosen by the client. Operators opt in by configuring a root directory.
        The request is normalized as a key and matched against directories
        discovered by walking the root; symlinks and Windows junctions are
        skipped and no caller-supplied string is joined into a path.
        """
        configured_root = getattr(settings, "rule_test_repo_root", "") or ""
        if not configured_root or not isinstance(test_repository_path, str):
            return None
        root = Path(configured_root)
        if not root.is_dir():
            return None

        requested = test_repository_path.strip()
        if not requested:
            return None
        lookup_key = _lookup_key(requested)
        if lookup_key is None:
            logger.warning(
                "Rejected rule test repository outside RULE_TEST_REPO_ROOT"
            )
            return None

        root_path = os.path.realpath(str(root))
        for parts, directory in _iter_contained_directories(root_path):
            relative_key = _lookup_key("/".join(parts))
            absolute_key = _lookup_key(directory)
            if lookup_key in (relative_key, absolute_key):
                return Path(directory)

        logger.warning(
            "Rejected rule test repository outside RULE_TEST_REPO_ROOT"
        )
        return None

    async def test_rule_in_sandbox(self, rule: CustomRule, test_repository_path: str) -> Dict[str, Any]:
        """Test rule in a sandboxed environment with execution limits"""
        test_results = {
            'rule_id': rule.id,
            'test_status': 'pending',
            'execution_time': 0.0,
            'memory_usage': 0,
            'matches_found': 0,
            'errors': [],
            'warnings': []
        }
        
        start_time = _utc_now()
        
        try:
            # Use testing framework for safe execution
            success, framework_results = self.testing_framework.test_rule_with_samples(
                rule.dict(), rule.test_cases
            )
            
            # Additional repository testing if an allowlisted path is provided
            if test_repository_path:
                repo_root = self._resolve_test_repository(test_repository_path)
                if repo_root is None:
                    test_results['warnings'].append(
                        "Repository testing requires RULE_TEST_REPO_ROOT and a "
                        "path inside it; only rule samples were tested"
                    )
                else:
                    repo_results = await self._test_rule_on_repository(
                        rule, repo_root
                    )
                    framework_results.update(repo_results)
            
            test_results.update({
                'test_status': 'completed' if success else 'failed',
                'execution_time': framework_results.get('execution_time', 0),
                'memory_usage': framework_results.get('memory_usage', 0),
                'test_cases_passed': framework_results.get('passed', 0),
                'test_cases_failed': framework_results.get('failed', 0),
                'errors': framework_results.get('errors', [])
            })
            
        except Exception as e:
            test_results.update({
                'test_status': 'error',
                'errors': [f"Test execution failed: {str(e)}"]
            })
        
        finally:
            execution_time = (_utc_now() - start_time).total_seconds()
            test_results['total_execution_time'] = execution_time
        
        return test_results
    
    async def _test_rule_on_repository(self, rule: CustomRule, repo_path: Path) -> Dict[str, Any]:
        """Test rule on a real repository with safety limits"""
        results = {
            'repo_matches': 0,
            'files_scanned': 0,
            'scan_errors': []
        }
        
        try:
            files_scanned = 0
            matches_found = 0
            
            # Iterate through files matching the rule's patterns
            for pattern in rule.file_patterns:
                for file_path in _iter_repo_files(repo_path, pattern):
                    files_scanned += 1
                    
                    # Safety limit on number of files
                    if files_scanned > RuleExecutionLimits.MAX_FILES_PER_SCAN:
                        results['scan_errors'].append(
                            f"File limit exceeded ({RuleExecutionLimits.MAX_FILES_PER_SCAN})"
                        )
                        break
                    
                    # Safety limit on file size
                    if file_path.stat().st_size > RuleExecutionLimits.MAX_FILE_SIZE_MB * 1024 * 1024:
                        continue
                    
                    # Execute rule on file
                    file_matches = self.testing_framework._execute_rule_on_file(
                        rule.dict(), str(file_path)
                    )
                    matches_found += len(file_matches)
                    
                    # Safety limit on matches
                    if matches_found > RuleExecutionLimits.MAX_MATCHES_PER_RULE:
                        results['scan_errors'].append(
                            f"Match limit exceeded ({RuleExecutionLimits.MAX_MATCHES_PER_RULE})"
                        )
                        break
            
            results.update({
                'repo_matches': matches_found,
                'files_scanned': files_scanned
            })
            
        except Exception as e:
            results['scan_errors'].append(f"Repository scan error: {str(e)}")
        
        return results
    
    async def validate_rule(self, rule: CustomRule, test_repo_path: Optional[str] = None) -> RuleValidationResult:
        """Enhanced rule validation with comprehensive security checks"""
        try:
            # Use the comprehensive security validation
            validation_result = await self.validate_rule_security(rule)
            
            # Additional testing if test repository provided
            if test_repo_path and validation_result.is_valid:
                test_results = await self.test_rule_in_sandbox(rule, test_repo_path)
                validation_result.test_results.update(test_results)
                
                # Add warnings for test results
                if test_results.get('test_status') == 'failed':
                    validation_result.warnings.append("Rule failed repository testing")
                
                if test_results.get('errors'):
                    validation_result.warnings.extend(test_results['errors'])
            
            return validation_result
            
        except Exception as e:
            logger.error(f"Error validating rule {rule.id}: {e}")
            return RuleValidationResult(
                is_valid=False,
                errors=[f"Validation failed: {str(e)}"],
                warnings=[]
            )
    
    async def _run_test_case(self, rule: CustomRule, test_case: Dict[str, Any]) -> Dict[str, Any]:
        """Run a single test case"""
        test_content = test_case.get('content', '')
        expected_matches = test_case.get('expected_matches', 0)
        
        if rule.type == RuleType.REGEX and rule.pattern:
            matches = re.findall(rule.pattern, test_content)
            return {
                'matches_found': len(matches),
                'expected_matches': expected_matches,
                'passed': len(matches) == expected_matches,
                'matches': matches
            }
        
        # For other rule types, return placeholder
        return {
            'matches_found': 0,
            'expected_matches': expected_matches,
            'passed': True,
            'note': f'Test execution not implemented for {rule.type} rules'
        }
    
    async def _test_against_repo(self, rule: CustomRule, repo_path: Path) -> Dict[str, Any]:
        """Test rule against a repository"""
        results = {
            'files_scanned': 0,
            'matches_found': 0,
            'files_with_matches': [],
            'performance': {}
        }
        
        import time
        start_time = time.time()
        
        # Scan files based on rule patterns
        file_patterns = rule.file_patterns or ['**/*.py', '**/*.js', '**/*.java', '**/*.php']
        
        for pattern in file_patterns:
            for file_path in _iter_repo_files(repo_path, pattern):
                try:
                    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                        content = f.read()
                    
                    results['files_scanned'] += 1
                    
                    if rule.type == RuleType.REGEX and rule.pattern:
                        matches = re.findall(rule.pattern, content)
                        if matches:
                            results['matches_found'] += len(matches)
                            results['files_with_matches'].append({
                                'file': str(file_path.relative_to(repo_path)),
                                'matches': len(matches)
                            })
                except Exception as e:
                    logger.warning(f"Could not scan file {file_path}: {e}")
        
        results['performance']['scan_time'] = time.time() - start_time
        return results
    
    async def get_all_rules(self, status: Optional[RuleStatus] = None) -> List[CustomRule]:
        """Get all rules, optionally filtered by status"""
        rules = []
        
        for rule_file in self.rules_directory.glob("*.yaml"):
            rule = await self.load_rule(rule_file.stem)
            if rule and (not status or rule.status == status):
                rules.append(rule)
        
        for rule_file in self.rules_directory.glob("*.json"):
            if not (self.rules_directory / f"{rule_file.stem}.yaml").exists():
                rule = await self.load_rule(rule_file.stem)
                if rule and (not status or rule.status == status):
                    rules.append(rule)
        
        return rules
    
    async def create_rule_from_template(self, template_id: str, variables: Dict[str, Any], rule_id: str) -> Optional[CustomRule]:
        """Create a rule from a template"""
        template = await self.load_template(template_id)
        if not template:
            return None
        
        # Apply variables to template
        template_content = template.template_content.copy()
        
        # Replace variables in template content
        template_str = json.dumps(template_content)
        for var_name, var_value in variables.items():
            template_str = template_str.replace(f"${{{var_name}}}", str(var_value))
        
        try:
            processed_content = json.loads(template_str)
        except json.JSONDecodeError:
            logger.error(f"Error processing template variables for {sanitize_log_value(template_id)}")
            return None
        
        # Create rule
        rule_data = {
            'id': rule_id,
            'name': variables.get('name', template.name),
            'description': variables.get('description', template.description),
            'type': template.type,
            'severity': variables.get('severity', RuleSeverity.MEDIUM),
            'author': variables.get('author', 'Generated from template'),
            'cwe_ids': template.cwe_mappings,
            'tags': [template.category, 'generated']
        }
        
        if template.type == RuleType.SEMGREP:
            rule_data['semgrep_rule'] = processed_content
        elif template.type == RuleType.REGEX:
            rule_data['pattern'] = processed_content.get('pattern')
        
        return CustomRule(**rule_data)
    
    async def load_template(self, template_id: str) -> Optional[RuleTemplate]:
        """Load a rule template"""
        if template_id in self.templates_cache:
            return self.templates_cache[template_id]

        template_file = _find_member(
            self.templates_directory, template_id, (".yaml", ".json")
        )
        if template_file is None:
            logger.warning(
                "Template not found or identifier outside the template directory"
            )
            return None

        try:
            with open(template_file, 'r') as f:
                if template_file.suffix == '.yaml':
                    template_data = yaml.safe_load(f)
                else:
                    template_data = json.load(f)

            template = RuleTemplate(**template_data)
            self.templates_cache[template_id] = template
            return template
        except Exception as e:
            logger.error(f"Error loading template {sanitize_log_value(template_id)}: {sanitize_log_value(e)}")
        
        return None
    
    def _save_template(self, template: RuleTemplate):
        """Save a template to disk"""
        try:
            template_file = _safe_member_path(
                self.templates_directory, template.template_id, ".yaml"
            )
            if template_file is None:
                logger.error("Refusing to save template with an unsafe identifier")
                return
            with open(template_file, 'w') as f:
                yaml.dump(template.dict(), f, default_flow_style=False)
            self.templates_cache[template.template_id] = template
        except Exception as e:
            logger.error(f"Error saving template {template.template_id}: {e}")
    
    async def get_all_templates(self) -> List[RuleTemplate]:
        """Get all available templates"""
        templates = []
        
        for template_file in self.templates_directory.glob("*.yaml"):
            template = await self.load_template(template_file.stem)
            if template:
                templates.append(template)
        
        for template_file in self.templates_directory.glob("*.json"):
            if not (self.templates_directory / f"{template_file.stem}.yaml").exists():
                template = await self.load_template(template_file.stem)
                if template:
                    templates.append(template)
        
        return templates


# Global rule engine instance
rule_engine = CustomRuleEngine()

