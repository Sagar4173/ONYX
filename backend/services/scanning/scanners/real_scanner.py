"""
Real Security Scanner Implementation
Integrates actual security tools to perform genuine vulnerability scanning
"""
import asyncio
import json
import logging
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional

from git import Repo

from utils.repo_branches import list_remote_branches
from utils.repo_clone import GitRepoCloner, validate_repo_url
from utils.scan_selection import resolve_repository_scan_types
from utils.scrub import scrub_text

from .ai_app_scanner import AIAppScanner

logger = logging.getLogger(__name__)

# Thread pool for running blocking operations
_executor = ThreadPoolExecutor(max_workers=4)

class RealSecurityScanner:
    """
    Real security scanner that uses actual security tools to scan repositories
    """
    
    def __init__(self, temp_dir: Optional[str] = None):
        """
        Initialize the security scanner
        
        Args:
            temp_dir: Directory for temporary repository clones
        """
        self.temp_dir = (
            os.path.realpath(temp_dir)
            if temp_dir
            else tempfile.mkdtemp(prefix="secdev_scan_")
        )
        self.findings = []
        self.scan_metadata = {}
        self.failed_stages: List[str] = []
    
    async def scan_repository(
        self,
        repository_url: str,
        branch: str = "main",
        scan_types: Optional[List[str]] = None,
        access_token: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Perform comprehensive security scan of a repository
        
        Args:
            repository_url: GitHub repository URL
            branch: Branch to scan
            scan_types: Requested categories (sast, secrets, sca/dependency).
                When omitted, every implemented repository stage runs.
            access_token: Optional read credential used only for clone and
                default-branch lookup; never written to results or logs.
            
        Returns:
            Dictionary containing scan results and findings
        """
        logger.info(
            "Starting real security scan of %s",
            scrub_text(repository_url, limit=500),
        )

        requested_types, selected_types, unsupported_types = (
            resolve_repository_scan_types(scan_types)
        )
        if not selected_types:
            requested_label = ", ".join(unsupported_types or requested_types)
            raise ValueError(
                "Requested scan types are not supported by the repository "
                f"scanner: {requested_label}"
            )
        
        try:
            # Clone repository
            self.failed_stages = []
            repo_path = await self._clone_repository(
                repository_url, branch, access_token
            )
            
            # Perform the requested scan stages
            findings = []
            
            # 1. Static Application Security Testing (SAST)
            if "sast" in selected_types:
                logger.info("🔍 Running SAST scan...")
                sast_findings = await self._run_sast_scan(repo_path)
                findings.extend(sast_findings)

            # 2. Secrets Detection
            if "secrets" in selected_types:
                logger.info("🔍 Running secrets detection...")
                secrets_findings = await self._run_secrets_scan(repo_path)
                findings.extend(secrets_findings)

            # 3. Dependency Vulnerability Scan (SCA)
            if "dependency" in selected_types:
                logger.info("🔍 Running dependency scan...")
                dependency_findings = await self._run_dependency_scan(repo_path)
                findings.extend(dependency_findings)

            # 4. Code Quality and AI application checks are static analysis.
            if "sast" in selected_types:
                logger.info("🔍 Running code quality scan...")
                quality_findings = await self._run_code_quality_scan(repo_path)
                findings.extend(quality_findings)

                logger.info("🔍 Running AI application security scan...")
                ai_findings = await self._run_ai_app_scan(repo_path)
                findings.extend(ai_findings)
            
            # Categorize findings by severity
            findings_by_severity = self._categorize_findings(findings)
            
            # Get repository metadata
            repo_metadata = await self._get_repo_metadata(repo_path)

            tools_used = []
            if "sast" in selected_types:
                tools_used.extend(["bandit", "custom", "ai-app"])
            if "secrets" in selected_types:
                tools_used.append("detect-secrets")
            if "dependency" in selected_types:
                tools_used.append("safety")
            
            result = {
                'total_findings': len(findings),
                'findings_by_severity': findings_by_severity,
                'detailed_findings': findings,
                'repository_metadata': repo_metadata,
                'scan_metadata': {
                    'scan_types': selected_types,
                    'requested_scan_types': requested_types or selected_types,
                    'unsupported_scan_types': unsupported_types,
                    'failed_stages': list(self.failed_stages),
                    'tools_used': tools_used,
                    'scanned_files': self._count_files(repo_path),
                    'scan_completed': True
                }
            }
            
            logger.info(f"✅ Scan completed: {len(findings)} findings found")
            return result
            
        except Exception as e:
            logger.error("Scan failed: %s", scrub_text(str(e), limit=500))
            raise
        finally:
            # Cleanup
            await self._cleanup(repo_path if 'repo_path' in locals() else None)
    
    @staticmethod
    def _is_missing_branch_error(error: Exception) -> bool:
        """Return True when clone failed because the requested branch is absent."""
        message = str(error).lower()
        return (
            "could not find remote ref" in message
            or ("remote branch" in message and "not found" in message)
        )

    def _clone_repository_sync(
        self,
        repository_url: str,
        branch: str,
        clone_path: str,
        access_token: Optional[str] = None,
    ) -> str:
        """Synchronous clone operation to run in thread pool"""
        try:
            clone_env = GitRepoCloner._clone_environment(
                repository_url, access_token, follow_redirects=False
            )
            logger.info(f"📥 Cloning repository to {clone_path}")
            Repo.clone_from(
                repository_url,
                clone_path,
                branch=branch,
                depth=1,
                env=clone_env,
            )
            logger.info("✅ Repository cloned successfully")
            return clone_path
        except Exception as e:
            if self._is_missing_branch_error(e):
                try:
                    detected = list_remote_branches(
                        repository_url, access_token
                    )
                except Exception as lookup_error:
                    logger.warning(
                        "Could not detect default branch after clone failure: %s",
                        scrub_text(str(lookup_error), limit=300),
                    )
                else:
                    default_branch = detected.get("default_branch")
                    if default_branch and default_branch != branch:
                        logger.warning(
                            "Configured branch %s not found; retrying with default branch %s",
                            scrub_text(branch, limit=100),
                            scrub_text(default_branch, limit=100),
                        )
                        shutil.rmtree(clone_path, ignore_errors=True)
                        os.makedirs(clone_path, exist_ok=True)
                        try:
                            Repo.clone_from(
                                repository_url,
                                clone_path,
                                branch=default_branch,
                                depth=1,
                                env=clone_env,
                            )
                            logger.info(
                                "✅ Repository cloned successfully using default branch"
                            )
                            return clone_path
                        except Exception as retry_error:
                            logger.error(
                                "Failed to clone repository using default branch: %s",
                                scrub_text(str(retry_error), limit=500),
                            )
                            raise
            logger.error(
                "Failed to clone repository: %s", scrub_text(str(e), limit=500)
            )
            raise
    
    async def _clone_repository(
        self,
        repository_url: str,
        branch: str,
        access_token: Optional[str] = None,
    ) -> str:
        """Clone repository to temporary directory (non-blocking)"""
        validate_repo_url(repository_url)
        # Use a constant prefix. The repository name comes from user input,
        # and deriving a temp-directory name from it makes all later uses of
        # the clone path look like path injection.
        clone_path = tempfile.mkdtemp(prefix="onyx_repo_", dir=self.temp_dir)
        
        # Run blocking git clone in thread pool to avoid blocking event loop
        loop = asyncio.get_event_loop()
        try:
            return await loop.run_in_executor(
                _executor,
                self._clone_repository_sync,
                repository_url,
                branch,
                clone_path,
                access_token,
            )
        except Exception:
            await self._cleanup(clone_path)
            raise
    
    async def _run_ai_app_scan(self, repo_path: str) -> List[Dict[str, Any]]:
        """Run the deterministic OWASP LLM/MCP scanner on the clone."""
        try:
            scanner = AIAppScanner()
            results = await scanner.scan(repo_path, "real-scan-ai-app")
        except Exception as exc:
            logger.error(
                "AI app scan error: %s",
                scrub_text(str(exc), limit=500) or type(exc).__name__,
            )
            return []

        findings = []
        for finding in results:
            location = finding.location or {}
            raw = finding.raw_output or {}
            severity = getattr(finding.severity, "value", finding.severity)
            findings.append(
                {
                    "title": finding.title,
                    "severity": str(severity),
                    "scanner": "ai-app",
                    "description": finding.description,
                    "file_path": location.get("file", ""),
                    "line_number": location.get("line", 0),
                    "column_number": location.get("column", 1),
                    "rule_id": finding.rule_id,
                    "cwe_id": finding.cwe,
                    "confidence": finding.confidence,
                    "code_snippet": str(raw.get("evidence", ""))[:200],
                    "owasp_category": raw.get("owasp", "LLM"),
                    "recommendation": finding.recommendation or "",
                }
            )
        logger.info("AI app scanner found %s issues", len(findings))
        return findings

    async def _run_sast_scan(self, repo_path: str) -> List[Dict[str, Any]]:
        """Run Static Application Security Testing using Bandit (Python)"""
        findings = []
        
        try:
            # Check if there are Python files to scan
            python_files = list(Path(repo_path).rglob("*.py"))
            if not python_files:
                logger.info("No Python files found for SAST scan")
                return findings
            
            logger.info(f"Found {len(python_files)} Python files to scan")
            
            # Check if Bandit is installed
            bandit_check = await asyncio.to_thread(
                subprocess.run,
                ['bandit', '--version'],
                capture_output=True,
                text=True
            )
            
            if bandit_check.returncode != 0:
                logger.warning("⚠️ Bandit not installed. Install with: pip install bandit")
                return findings
            
            # Run Bandit scan (in thread to avoid blocking event loop)
            bandit_cmd = [
                'bandit', '-r', repo_path, '-f', 'json', '--quiet'
            ]
            
            result = await asyncio.to_thread(
                subprocess.run,
                bandit_cmd,
                capture_output=True,
                text=True,
                cwd=repo_path
            )
            
            if result.stdout:
                bandit_data = json.loads(result.stdout)
                
                for issue in bandit_data.get('results', []):
                    finding = {
                        'title': issue.get('test_name', 'Unknown Security Issue'),
                        'severity': self._map_bandit_severity(issue.get('issue_severity', 'LOW')),
                        'scanner': 'Bandit-SAST',
                        'description': issue.get('issue_text', 'Security issue detected'),
                        'file_path': self._get_relative_path(issue.get('filename', ''), repo_path),
                        'line_number': issue.get('line_number', 0),
                        'rule_id': issue.get('test_id', 'UNKNOWN'),
                        'cwe_id': issue.get('more_info', '').split('/')[-1] if issue.get('more_info') else None,
                        'confidence': issue.get('issue_confidence', 'UNDEFINED'),
                        'code_snippet': issue.get('code', '').strip()[:200],
                        'owasp_category': self._get_owasp_category(issue.get('test_id', ''))
                    }
                    findings.append(finding)
                    
            logger.info(f"🔍 Bandit found {len(findings)} security issues")
            
        except subprocess.CalledProcessError as e:
            logger.warning(f"⚠️ Bandit scan failed: {e}")
        except json.JSONDecodeError as e:
            logger.warning(f"⚠️ Failed to parse Bandit output: {e}")
        except FileNotFoundError:
            logger.warning("⚠️ Bandit command not found. Install with: pip install bandit")
        except Exception as e:
            logger.error(f"❌ SAST scan error: {e}")
        
        return findings
    
    def _mark_stage_failed(self, stage: str) -> None:
        if stage not in self.failed_stages:
            self.failed_stages.append(stage)

    async def _run_secrets_scan(self, repo_path: str) -> List[Dict[str, Any]]:
        """Run secrets detection using detect-secrets"""
        findings = []
        
        try:
            # Check if detect-secrets is installed
            secrets_check = await asyncio.to_thread(
                subprocess.run,
                ['detect-secrets', '--version'],
                capture_output=True,
                text=True
            )
            
            if secrets_check.returncode != 0:
                logger.warning("⚠️ detect-secrets not installed. Install with: pip install detect-secrets")
                self._mark_stage_failed("secrets")
                return findings
            
            # Run detect-secrets scan (in thread to avoid blocking event loop)
            secrets_cmd = [
                'detect-secrets', 'scan', '--all-files', '--force-use-all-plugins', repo_path
            ]
            
            result = await asyncio.to_thread(
                subprocess.run,
                secrets_cmd,
                capture_output=True,
                text=True,
                cwd=repo_path
            )

            if result.returncode != 0:
                logger.warning(
                    "detect-secrets scan exited with status %s",
                    result.returncode,
                )
                if not result.stdout:
                    self._mark_stage_failed("secrets")
                    return findings

            if not result.stdout:
                logger.warning("detect-secrets scan produced no output")
                self._mark_stage_failed("secrets")
                return findings

            try:
                secrets_data = json.loads(result.stdout)
            except json.JSONDecodeError as e:
                logger.warning(f"⚠️ Failed to parse secrets scan output: {e}")
                self._mark_stage_failed("secrets")
                return findings

            for file_path, secrets in secrets_data.get('results', {}).items():
                for secret in secrets:
                    finding = {
                        'title': f"Secret Detected: {secret.get('type', 'Unknown')}",
                        'severity': 'high',  # Secrets are generally high severity
                        'scanner': 'detect-secrets',
                        'description': f"Potential {secret.get('type', 'secret')} detected in source code",
                        'file_path': self._get_relative_path(file_path, repo_path),
                        'line_number': secret.get('line_number', 0),
                        'rule_id': f"SECRET_{secret.get('type', 'UNKNOWN').upper()}",
                        'confidence': 'HIGH',
                        'owasp_category': 'A02:2021 - Cryptographic Failures',
                        # Stable per-secret identity and readable type. The
                        # hash is produced by detect-secrets; the raw value
                        # never leaves the scanner.
                        'secret_type': secret.get('type', 'Unknown'),
                        'hashed_secret': secret.get('hashed_secret', ''),
                        'is_secret': secret.get('is_secret'),
                        'is_verified': secret.get('is_verified'),
                    }
                    findings.append(finding)
                        
            logger.info(f"🔍 Secrets scan found {len(findings)} potential secrets")
            
        except subprocess.CalledProcessError as e:
            logger.warning(f"⚠️ Secrets scan failed: {e}")
            self._mark_stage_failed("secrets")
        except json.JSONDecodeError as e:
            logger.warning(f"⚠️ Failed to parse secrets scan output: {e}")
            self._mark_stage_failed("secrets")
        except FileNotFoundError:
            logger.warning("⚠️ detect-secrets command not found. Install with: pip install detect-secrets")
            self._mark_stage_failed("secrets")
        except Exception as e:
            logger.error(f"❌ Secrets scan error: {e}")
            self._mark_stage_failed("secrets")
        
        return findings
    
    async def _run_dependency_scan(self, repo_path: str) -> List[Dict[str, Any]]:
        """Run dependency vulnerability scan using Safety (Python)"""
        findings = []
        
        try:
            # Check for requirements files
            req_files = [
                'requirements.txt', 'requirements-dev.txt', 'dev-requirements.txt',
                'Pipfile', 'pyproject.toml', 'setup.py'
            ]
            
            found_req_files = []
            for req_file in req_files:
                req_path = os.path.join(repo_path, req_file)
                if os.path.exists(req_path):
                    found_req_files.append(req_file)
            
            if not found_req_files:
                logger.info("No Python dependency files found for vulnerability scan")
                return findings
            
            logger.info(f"Found dependency files: {found_req_files}")
            
            # Check if Safety is installed
            safety_check = await asyncio.to_thread(
                subprocess.run,
                ['safety', '--version'],
                capture_output=True,
                text=True
            )
            
            if safety_check.returncode != 0:
                logger.warning("⚠️ Safety not installed. Install with: pip install safety")
                return findings
            
            # Run Safety check (in thread to avoid blocking event loop)
            for req_file in found_req_files:
                if req_file == 'requirements.txt':
                    safety_cmd = ['safety', 'check', '--json', '-r', req_file]
                    
                    result = await asyncio.to_thread(
                        subprocess.run,
                        safety_cmd,
                        capture_output=True,
                        text=True,
                        cwd=repo_path
                    )
                    
                    if result.stdout:
                        try:
                            safety_data = json.loads(result.stdout)
                            
                            for vuln in safety_data:
                                finding = {
                                    'title': f"Vulnerable Dependency: {vuln.get('package_name', 'Unknown')}",
                                    'severity': self._map_vulnerability_severity(vuln.get('advisory', '')),
                                    'scanner': 'Safety-SCA',
                                    'description': vuln.get('advisory', 'Vulnerable dependency detected'),
                                    'file_path': req_file,
                                    'line_number': 1,
                                    'rule_id': f"VULN_DEP_{vuln.get('vulnerability_id', 'UNKNOWN')}",
                                    'cve_id': vuln.get('cve', None),
                                    'package_name': vuln.get('package_name', 'Unknown'),
                                    'vulnerable_spec': vuln.get('vulnerable_spec', ''),
                                    'owasp_category': 'A06:2021 - Vulnerable and Outdated Components'
                                }
                                findings.append(finding)
                        except json.JSONDecodeError:
                            logger.warning(f"⚠️ Failed to parse Safety output for {req_file}")
                            
            logger.info(f"🔍 Dependency scan found {len(findings)} vulnerable packages")
            
        except subprocess.CalledProcessError as e:
            logger.warning(f"⚠️ Dependency scan failed: {e}")
        except FileNotFoundError:
            logger.warning("⚠️ Safety command not found. Install with: pip install safety")
        except Exception as e:
            logger.error(f"❌ Dependency scan error: {e}")
        
        return findings
    
    async def _run_code_quality_scan(self, repo_path: str) -> List[Dict[str, Any]]:
        """Run custom code quality and security checks"""
        findings = []
        
        try:
            # Check for common security anti-patterns
            security_patterns = [
                {
                    'pattern': r'(?i)(password|pwd|pass)\s*=\s*["\'][^"\']+["\']',
                    'title': 'Hardcoded Password',
                    'severity': 'high',
                    'description': 'Password appears to be hardcoded in source code'
                },
                {
                    'pattern': r'(?i)(api[_-]?key|apikey|access[_-]?token)\s*=\s*["\'][^"\']+["\']',
                    'title': 'Hardcoded API Key',
                    'severity': 'high',
                    'description': 'API key appears to be hardcoded in source code'
                },
                {
                    'pattern': r'eval\s*\(',
                    'title': 'Use of eval()',
                    'severity': 'medium',
                    'description': 'Use of eval() function can lead to code injection vulnerabilities'
                },
                {
                    'pattern': r'exec\s*\(',
                    'title': 'Use of exec()',
                    'severity': 'medium',
                    'description': 'Use of exec() function can lead to code injection vulnerabilities'
                }
            ]
            
            import re
            
            # Scan source files
            source_extensions = ['.py', '.js', '.jsx', '.ts', '.tsx', '.java', '.cs', '.php']
            
            for ext in source_extensions:
                files = list(Path(repo_path).rglob(f"*{ext}"))
                
                for file_path in files:
                    try:
                        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                            content = f.read()
                            lines = content.split('\n')
                            
                            for pattern_info in security_patterns:
                                pattern = re.compile(pattern_info['pattern'])
                                
                                for line_num, line in enumerate(lines, 1):
                                    if pattern.search(line):
                                        finding = {
                                            'title': pattern_info['title'],
                                            'severity': pattern_info['severity'],
                                            'scanner': 'Custom-CodeQuality',
                                            'description': pattern_info['description'],
                                            'file_path': self._get_relative_path(str(file_path), repo_path),
                                            'line_number': line_num,
                                            'rule_id': f"CUSTOM_{pattern_info['title'].upper().replace(' ', '_')}",
                                            'code_snippet': line.strip()[:100],
                                            'owasp_category': 'A02:2021 - Cryptographic Failures'
                                        }
                                        findings.append(finding)
                    except Exception as e:
                        logger.warning(f"Error scanning file {file_path}: {e}")
                        continue
            
            logger.info(f"🔍 Code quality scan found {len(findings)} issues")
            
        except Exception as e:
            logger.error(f"Code quality scan error: {e}")
        
        return findings
    
    def _categorize_findings(self, findings: List[Dict[str, Any]]) -> Dict[str, int]:
        """Categorize findings by severity"""
        severity_counts = {
            'critical': 0,
            'high': 0,
            'medium': 0,
            'low': 0,
            'info': 0
        }
        
        for finding in findings:
            severity = finding.get('severity', 'info').lower()
            if severity in severity_counts:
                severity_counts[severity] += 1
        
        return severity_counts
    
    async def _get_repo_metadata(self, repo_path: str) -> Dict[str, Any]:
        """Extract repository metadata"""
        try:
            repo = Repo(repo_path)
            
            # Get latest commit info
            latest_commit = repo.head.commit
            
            return {
                'commit_hash': latest_commit.hexsha,
                'commit_message': latest_commit.message.strip(),
                'commit_author': str(latest_commit.author),
                'commit_date': latest_commit.committed_datetime.isoformat(),
                'branch': repo.active_branch.name if repo.active_branch else 'unknown'
            }
        except Exception as e:
            logger.warning(f"Failed to get repo metadata: {e}")
            return {}
    
    def _count_files(self, repo_path: str) -> Dict[str, int]:
        """Count files by type"""
        counts = {}
        
        try:
            for file_path in Path(repo_path).rglob("*"):
                if file_path.is_file():
                    ext = file_path.suffix.lower()
                    counts[ext] = counts.get(ext, 0) + 1
        except Exception as e:
            logger.warning(f"Error counting files: {e}")
        
        return counts
    
    def _get_relative_path(self, full_path: str, repo_path: str) -> str:
        """Get relative path from repository root"""
        try:
            return os.path.relpath(full_path, repo_path)
        except Exception:
            return full_path
    
    def _map_bandit_severity(self, bandit_severity: str) -> str:
        """Map Bandit severity to our severity levels"""
        mapping = {
            'HIGH': 'high',
            'MEDIUM': 'medium',
            'LOW': 'low'
        }
        return mapping.get(bandit_severity.upper(), 'low')
    
    def _map_vulnerability_severity(self, advisory: str) -> str:
        """Map vulnerability advisory to severity"""
        advisory_lower = advisory.lower()
        
        if any(word in advisory_lower for word in ['critical', 'severe', 'remote code execution', 'rce']):
            return 'critical'
        elif any(word in advisory_lower for word in ['high', 'dangerous', 'exploit']):
            return 'high'
        elif any(word in advisory_lower for word in ['medium', 'moderate']):
            return 'medium'
        else:
            return 'low'
    
    def _get_owasp_category(self, test_id: str) -> str:
        """Map Bandit test ID to OWASP category"""
        owasp_mapping = {
            'B101': 'A02:2021 - Cryptographic Failures',
            'B102': 'A03:2021 - Injection',
            'B103': 'A05:2021 - Security Misconfiguration',
            'B104': 'A02:2021 - Cryptographic Failures',
            'B105': 'A02:2021 - Cryptographic Failures',
            'B106': 'A02:2021 - Cryptographic Failures',
            'B107': 'A02:2021 - Cryptographic Failures',
            'B108': 'A05:2021 - Security Misconfiguration',
            'B110': 'A06:2021 - Vulnerable and Outdated Components',
            'B201': 'A03:2021 - Injection',
            'B301': 'A05:2021 - Security Misconfiguration',
            'B302': 'A05:2021 - Security Misconfiguration',
            'B303': 'A02:2021 - Cryptographic Failures',
            'B304': 'A02:2021 - Cryptographic Failures',
            'B305': 'A02:2021 - Cryptographic Failures',
            'B306': 'A05:2021 - Security Misconfiguration',
            'B307': 'A03:2021 - Injection',
            'B308': 'A05:2021 - Security Misconfiguration',
            'B309': 'A02:2021 - Cryptographic Failures',
            'B310': 'A06:2021 - Vulnerable and Outdated Components',
            'B311': 'A02:2021 - Cryptographic Failures',
            'B312': 'A05:2021 - Security Misconfiguration',
            'B313': 'A03:2021 - Injection',
            'B314': 'A03:2021 - Injection',
            'B315': 'A03:2021 - Injection',
            'B316': 'A03:2021 - Injection',
            'B317': 'A03:2021 - Injection',
            'B318': 'A03:2021 - Injection',
            'B319': 'A03:2021 - Injection',
            'B320': 'A03:2021 - Injection',
            'B321': 'A05:2021 - Security Misconfiguration',
            'B322': 'A03:2021 - Injection',
            'B323': 'A06:2021 - Vulnerable and Outdated Components',
            'B324': 'A02:2021 - Cryptographic Failures',
            'B325': 'A05:2021 - Security Misconfiguration',
            'B401': 'A03:2021 - Injection',
            'B402': 'A05:2021 - Security Misconfiguration',
            'B403': 'A05:2021 - Security Misconfiguration',
            'B404': 'A06:2021 - Vulnerable and Outdated Components',
            'B405': 'A03:2021 - Injection',
            'B406': 'A03:2021 - Injection',
            'B407': 'A03:2021 - Injection',
            'B408': 'A03:2021 - Injection',
            'B409': 'A03:2021 - Injection',
            'B410': 'A03:2021 - Injection',
            'B411': 'A03:2021 - Injection',
            'B412': 'A03:2021 - Injection',
            'B501': 'A05:2021 - Security Misconfiguration',
            'B502': 'A05:2021 - Security Misconfiguration',
            'B503': 'A05:2021 - Security Misconfiguration',
            'B504': 'A05:2021 - Security Misconfiguration',
            'B505': 'A02:2021 - Cryptographic Failures',
            'B506': 'A05:2021 - Security Misconfiguration',
            'B507': 'A03:2021 - Injection',
            'B601': 'A03:2021 - Injection',
            'B602': 'A03:2021 - Injection',
            'B603': 'A03:2021 - Injection',
            'B604': 'A03:2021 - Injection',
            'B605': 'A05:2021 - Security Misconfiguration',
            'B606': 'A05:2021 - Security Misconfiguration',
            'B607': 'A05:2021 - Security Misconfiguration',
            'B608': 'A03:2021 - Injection',
            'B609': 'A03:2021 - Injection',
            'B610': 'A03:2021 - Injection',
            'B611': 'A03:2021 - Injection',
            'B701': 'A07:2021 - Identification and Authentication Failures',
            'B702': 'A05:2021 - Security Misconfiguration'
        }
        
        return owasp_mapping.get(test_id, 'A05:2021 - Security Misconfiguration')
    
    async def _cleanup(self, repo_path: Optional[str]):
        """Remove a repository clone created inside this scanner's temp dir."""
        if not repo_path:
            return
        try:
            temp_root = os.path.realpath(self.temp_dir)
            candidate = os.path.realpath(repo_path)
            temp_prefix = (
                temp_root if temp_root.endswith(os.sep) else temp_root + os.sep
            )
            if candidate == temp_root or not candidate.startswith(temp_prefix):
                logger.warning(
                    "Refusing to clean up a path outside the scan temp directory"
                )
                return
            if os.path.exists(candidate):
                shutil.rmtree(candidate)
                logger.info("Cleaned up scan temporary directory")
        except Exception as e:
            logger.warning(
                "Failed to clean up scan temporary directory: %s", type(e).__name__
            )
