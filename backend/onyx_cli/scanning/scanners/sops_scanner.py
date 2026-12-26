"""
SOPS Configuration Scanner
==========================

Validates SOPS (Secrets OPerationS) configuration and encrypted files.
"""

import asyncio
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from ..base.config import ScanConfig
from ..base.exceptions import ScannerError
from ..base.models import Finding, ScanType, Severity
from .base_scanner import BaseScanner

logger = logging.getLogger(__name__)

_EXCLUDED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "vendor",
    "__pycache__",
    ".tox",
    ".nox",
    ".mypy_cache",
    ".pytest_cache",
    "dist",
    "build",
    "target",
    ".next",
    ".nuxt",
    ".cache",
}

_KEY_PROVIDER_RE = re.compile(
    r"(?m)^[ \t]*(age|pgp|kms|gcp_kms|azure_keyvault|hc_vault)[ \t]*:[ \t]*(.*?)[ \t]*$",
    re.IGNORECASE,
)


class SopsScanner(BaseScanner):
    """
    SOPS configuration scanner.

    Checks repositories for proper SOPS encryption setup including config
    validity, encrypted file integrity, and unencrypted secrets in sensitive
    directories. Repositories without a SOPS config are skipped.
    """

    SCANNER_NAME = "sops"
    SCANNER_TYPE = ScanType.SECRETS

    SOPS_CONFIG_FILES = [".sops.yaml", ".sops.yml"]
    ENCRYPTED_EXTENSIONS = {".enc.yaml", ".enc.yml", ".enc.json", ".enc.env"}
    SENSITIVE_CONFIG_PATTERNS = [
        "secret", "password", "credential", "token", "key", "api_key",
        "api_secret", "db_password", "db_user", "access_key", "private_key",
        "auth_token", "secret_key", "client_secret", "connection_string",
    ]

    def __init__(self, config: ScanConfig = None):
        super().__init__(config)
        self.sops_path = getattr(config, 'sops_path', 'sops')

    async def scan(self, target: str, scan_id: str, **kwargs) -> List[Finding]:
        self.log_scan_start(target, scan_id)
        start_time = asyncio.get_event_loop().time()
        findings: List[Finding] = []
        target_path = Path(target)

        try:
            if not await self.is_available():
                raise ScannerError(
                    "SOPS executable is not available",
                    scanner_name=self.SCANNER_NAME,
                )

            if not target_path.is_dir():
                logger.warning("Target %s is not a directory, skipping SOPS scan", target)
                return findings

            target_path = target_path.resolve()
            sops_config = self._find_sops_config(target_path)
            if not sops_config:
                logger.info("No SOPS configuration found in %s; skipping SOPS scan", target)
                return findings

            findings.extend(
                self._validate_sops_config(sops_config, scan_id, target_path)
            )
            findings.extend(self._check_encrypted_files(target_path, scan_id))
            findings.extend(self._find_unencrypted_secrets(target_path, scan_id))

        except Exception as e:
            self.log_scan_error(scan_id, e)
            raise

        duration = asyncio.get_event_loop().time() - start_time
        self.log_scan_complete(scan_id, len(findings), duration)
        return findings

    async def is_available(self) -> bool:
        try:
            stdout, stderr, code = await self.run_command(
                [self.sops_path, "--version"],
                timeout=30
            )
            return code == 0
        except Exception:
            return False

    async def get_version(self) -> str:
        try:
            stdout, stderr, code = await self.run_command(
                [self.sops_path, "--version"],
                timeout=30
            )
            if code == 0 and stdout:
                return stdout.strip()
            return "unknown"
        except Exception:
            return "unknown"

    def _iter_files(self, root: Path) -> Iterable[Path]:
        for current_root, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in _EXCLUDED_DIRS)
            for name in sorted(files):
                yield Path(current_root) / name

    def _read_text_safely(self, path: Path, max_bytes: int = 2_000_000) -> Optional[str]:
        try:
            if not path.is_file():
                return None
            data = path.read_bytes()[: max_bytes + 1]
            if len(data) > max_bytes:
                return None
            if b"\x00" in data:
                return None
            return data.decode("utf-8", errors="strict")
        except (OSError, UnicodeDecodeError):
            return None

    def _has_encrypted_extension(self, name: str) -> Optional[str]:
        lowered = name.lower()
        for ext in sorted(self.ENCRYPTED_EXTENSIONS):
            if lowered.endswith(ext):
                return ext
        return None

    def _find_sops_config(self, target_path: Path) -> Optional[Path]:
        for directory in [target_path, *target_path.parents]:
            for config_file in self.SOPS_CONFIG_FILES:
                config_path = directory / config_file
                if config_path.is_file():
                    return config_path
        return None

    def _has_key_provider(self, content: str, yaml_data: Any = None) -> bool:
        if isinstance(yaml_data, dict):
            rules = yaml_data.get("creation_rules")
            if isinstance(rules, list):
                for rule in rules:
                    if isinstance(rule, dict):
                        for key in (
                            "age", "pgp", "kms", "gcp_kms",
                            "azure_keyvault", "hc_vault",
                        ):
                            if rule.get(key):
                                return True

        lines = content.splitlines()
        for match in _KEY_PROVIDER_RE.finditer(content):
            value = match.group(2).strip()
            if value.startswith("#"):
                value = ""
            if value:
                return True
            # Key provider may be a YAML list on following indented lines.
            line_no = content[: match.start()].count("\n")
            key_indent = len(lines[line_no]) - len(lines[line_no].lstrip())
            for following in lines[line_no + 1:]:
                stripped = following.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                indent = len(following) - len(following.lstrip())
                if indent <= key_indent and not stripped.startswith("-"):
                    break
                if stripped.startswith("- ") and stripped[2:].strip():
                    return True
        return False

    def _validate_sops_config(
        self, config_path: Path, scan_id: str, target_path: Path
    ) -> List[Finding]:
        findings: List[Finding] = []
        try:
            content = config_path.read_text(encoding="utf-8", errors="ignore")
            try:
                rel_path = str(config_path.relative_to(target_path))
            except ValueError:
                rel_path = str(config_path)

            if "creation_rules" not in content:
                findings.append(self._create_finding(
                    scan_id=scan_id,
                    rule_id="SOPS-CONFIG-NO-RULES",
                    title="SOPS Configuration Missing Creation Rules",
                    description="The .sops.yaml file exists but does not define any creation_rules. "
                                "Without creation_rules, SOPS will not know which files to encrypt or which keys to use.",
                    severity=Severity.HIGH,
                    file_path=rel_path,
                    recommendation="Add creation_rules to .sops.yaml. Example:\n"
                                  "creation_rules:\n"
                                  "  - path_regex: secrets/*\n"
                                  "    age: age1abc123...\n"
                                  "  - path_regex: .*enc.yaml\n"
                                  "    pgp: FINGERPRINT...",
                ))

            yaml_data = self._try_parse_yaml(content)
            if not self._has_key_provider(content, yaml_data):
                findings.append(self._create_finding(
                    scan_id=scan_id,
                    rule_id="SOPS-CONFIG-NO-KEYS",
                    title="SOPS Configuration Missing Encryption Keys",
                    description="The .sops.yaml file does not specify any encryption keys "
                                "(age, pgp, kms, gcp_kms, azure_keyvault, or hc_vault). "
                                "At least one key provider must be configured.",
                    severity=Severity.CRITICAL,
                    file_path=rel_path,
                    recommendation="Configure at least one key provider in .sops.yaml. "
                                  "Example with age:\n"
                                  "creation_rules:\n"
                                  "  - age: age1abc123def456...\n"
                                  "Example with PGP:\n"
                                  "creation_rules:\n"
                                  "  - pgp: FINGERPRINT...",
                ))

            if isinstance(yaml_data, dict) and isinstance(
                yaml_data.get("creation_rules"), list
            ):
                for i, rule in enumerate(yaml_data["creation_rules"]):
                    if not isinstance(rule, dict):
                        continue
                    has_key = any(
                        rule.get(key)
                        for key in (
                            "age", "pgp", "kms", "gcp_kms",
                            "azure_keyvault", "hc_vault",
                        )
                    )
                    if not has_key:
                        findings.append(self._create_finding(
                            scan_id=scan_id,
                            rule_id=f"SOPS-RULE-{i}-NO-KEYS",
                            title=f"Creation Rule {i} Missing Encryption Keys",
                            description=f"Creation rule at index {i} does not specify any encryption keys.",
                            severity=Severity.HIGH,
                            file_path=rel_path,
                            recommendation=f"Add encryption keys (age, pgp, kms, etc.) to creation rule {i}.",
                        ))

        except Exception as e:
            logger.warning("Failed to validate SOPS config %s: %s", config_path, e)

        return findings

    def _check_encrypted_files(self, target_path: Path, scan_id: str) -> List[Finding]:
        findings: List[Finding] = []
        try:
            for path in self._iter_files(target_path):
                ext = self._has_encrypted_extension(path.name)
                if not ext:
                    continue
                try:
                    rel_path = path.relative_to(target_path).as_posix()
                except ValueError:
                    rel_path = str(path)
                content = self._read_text_safely(path)
                if content is None:
                    continue

                has_sops_metadata = (
                    '"sops"' in content
                    or bool(re.search(r"(?m)^\s*sops\s*:", content))
                )
                if not has_sops_metadata:
                    findings.append(self._create_finding(
                        scan_id=scan_id,
                        rule_id="SOPS-FILE-NOT-ENCRYPTED",
                        title=f"File with Encrypted Extension is Not Encrypted: {rel_path}",
                        description=f"The file {rel_path} has an encrypted file extension ({ext}) "
                                    f"but does not contain SOPS metadata. It may be a plaintext file "
                                    f"with a misleading extension.",
                        severity=Severity.HIGH,
                        file_path=rel_path,
                        recommendation=f"Either encrypt the file with `sops -e {rel_path}` or "
                                      f"remove the {ext} extension if the file is not meant to be encrypted.",
                        line=1,
                    ))
                    continue

                mac_present = bool(
                    re.search(r"""(?im)^\s*["']?mac["']?\s*:\s*\S+""", content)
                )
                if not mac_present and ext.endswith(".json"):
                    try:
                        sops_data = json.loads(content)
                        if isinstance(sops_data, dict):
                            mac = (sops_data.get("sops") or {}).get("mac", "")
                            mac_present = bool(mac)
                    except json.JSONDecodeError:
                        mac_present = False
                if not mac_present:
                    line_no = 1
                    for idx, line in enumerate(content.splitlines(), 1):
                        if re.search(r"(?i)\bsops\b", line):
                            line_no = idx
                            break
                    findings.append(self._create_finding(
                        scan_id=scan_id,
                        rule_id="SOPS-FILE-MISSING-MAC",
                        title=f"SOPS-Encrypted File Missing MAC: {rel_path}",
                        description=f"The file {rel_path} has SOPS metadata but is missing "
                                    f"a MAC (Message Authentication Code). The file integrity "
                                    f"cannot be verified.",
                        severity=Severity.MEDIUM,
                        file_path=rel_path,
                        recommendation=f"Re-encrypt the file with `sops -e -i {rel_path}` "
                                      f"to ensure MAC is generated.",
                        line=line_no,
                    ))

            for path in self._iter_files(target_path):
                if self._has_encrypted_extension(path.name):
                    continue
                try:
                    rel_path = path.relative_to(target_path).as_posix()
                except ValueError:
                    rel_path = str(path)
                content = self._read_text_safely(path)
                if not content or '"sops"' not in content:
                    continue
                try:
                    data = json.loads(content)
                except json.JSONDecodeError:
                    continue
                if not (isinstance(data, dict) and isinstance(data.get("sops"), dict)):
                    continue
                encrypted = data.get("sops", {})
                if encrypted.get("encrypted_regex") or any(
                    k for k in data.keys() if k != "sops"
                ):
                    line_no = 1
                    for idx, line in enumerate(content.splitlines(), 1):
                        if '"sops"' in line:
                            line_no = idx
                            break
                    findings.append(self._create_finding(
                        scan_id=scan_id,
                        rule_id="SOPS-FILE-NONSTANDARD-EXT",
                        title=f"SOPS-Encrypted File with Non-Standard Extension: {rel_path}",
                        description=f"The file {rel_path} contains SOPS encryption metadata "
                                    f"but does not use a standard encrypted extension "
                                    f"({', '.join(sorted(self.ENCRYPTED_EXTENSIONS))}). "
                                    f"This may cause confusion about the file's encryption status.",
                        severity=Severity.LOW,
                        file_path=rel_path,
                        recommendation=f"Rename the file to use a standard encrypted extension "
                                      f"(e.g., {path.name}.enc.yaml) or ensure team conventions "
                                      f"are documented.",
                        line=line_no,
                    ))

        except Exception as e:
            logger.warning("Error checking encrypted files in %s: %s", target_path, e)

        return findings

    def _find_sensitive_line(self, content: str) -> Optional[int]:
        patterns = [
            re.compile(r"(?<![a-z0-9_])" + re.escape(p) + r"(?![a-z0-9_])", re.IGNORECASE)
            for p in self.SENSITIVE_CONFIG_PATTERNS
        ]
        for line_no, line in enumerate(content.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if ":" not in stripped and "=" not in stripped:
                continue
            if any(pattern.search(stripped) for pattern in patterns):
                return line_no
        return None

    def _find_unencrypted_secrets(self, target_path: Path, scan_id: str) -> List[Finding]:
        findings: List[Finding] = []
        sensitive_dirs = {"secrets", "config", "deploy", "deployment", "env", "environments"}
        try:
            for path in self._iter_files(target_path):
                if self._has_encrypted_extension(path.name):
                    continue
                try:
                    relative = path.relative_to(target_path)
                except ValueError:
                    relative = path
                parent_parts = {part.lower() for part in relative.parts[:-1]}
                matched_dir = next(
                    (d for d in sensitive_dirs if d in parent_parts), None
                )
                if not matched_dir:
                    continue
                if path.name.startswith(".sops"):
                    continue
                lowered_name = path.name.lower()
                if not any(
                    lowered_name.endswith(ext)
                    for ext in (".yaml", ".yml", ".json", ".env", ".properties")
                ):
                    continue
                content = self._read_text_safely(path)
                if not content:
                    continue
                if re.search(r"(?m)^\s*sops\s*:", content) or '"sops"' in content:
                    continue
                line_no = self._find_sensitive_line(content)
                if line_no is None:
                    continue
                rel_path = relative.as_posix() if hasattr(relative, "as_posix") else str(relative)
                findings.append(self._create_finding(
                    scan_id=scan_id,
                    rule_id="SOPS-UNENCRYPTED-SECRETS",
                    title=f"Potential Unencrypted Secrets: {rel_path}",
                    description=f"The file {rel_path} is in a sensitive directory "
                                f"({matched_dir}) and contains potential secret values "
                                f"(passwords, tokens, keys) but is not encrypted with SOPS.",
                    severity=Severity.MEDIUM,
                    file_path=rel_path,
                    recommendation=f"Encrypt this file with SOPS: `sops -e -i {rel_path}`. "
                                  f"Add a creation rule to .sops.yaml to automate this.",
                    line=line_no,
                ))

        except Exception as e:
            logger.warning("Error checking unencrypted secrets in %s: %s", target_path, e)

        return findings

    def _create_missing_config_finding(self, scan_id: str) -> Finding:
        return Finding(
            id=f"sops-{scan_id}-missing-config",
            source="sops",
            rule_id="SOPS-CONFIG-MISSING",
            title="SOPS Configuration File Not Found",
            description="No .sops.yaml or .sops.yml configuration file was found in the repository. "
                        "SOPS (Secrets OPerationS) is a tool for encrypting secrets in Git repositories. "
                        "Without a configuration file, encrypted secret management cannot be enforced.",
            severity=Severity.MEDIUM,
            confidence="HIGH",
            location={"file": ".sops.yaml"},
            recommendation="Create a .sops.yaml file to configure SOPS encryption for your secrets. "
                          "See https://github.com/mozilla/sops for documentation.",
            scan_type=ScanType.SECRETS,
        )

    def _create_finding(
        self, scan_id: str, rule_id: str, title: str, description: str,
        severity: Severity, file_path: str, recommendation: str,
        line: int = 1,
    ) -> Finding:
        location = {"file": file_path, "line": line}
        loc_slug = re.sub(r"[^a-z0-9]+", "-", f"{file_path}:{line}".lower()).strip("-")
        loc_slug = loc_slug[:80] or "finding"
        return Finding(
            id=f"sops-{scan_id}-{rule_id.lower()}-{loc_slug}",
            source="sops",
            rule_id=rule_id,
            title=title,
            description=description,
            severity=severity,
            confidence="HIGH",
            location=location,
            recommendation=recommendation,
            scan_type=ScanType.SECRETS,
        )

    def _try_parse_yaml(self, content: str) -> Optional[Dict[str, Any]]:
        try:
            import yaml
            loaded = yaml.safe_load(content)
            return loaded if isinstance(loaded, dict) else None
        except ImportError:
            # Optional dependency is unavailable; use the fallback path.
            pass
        except Exception:
            # Best-effort operation; a recoverable failure must not mask the primary result.
            _ = None
        result: Dict[str, Any] = {}
        current_rule = None
        current_key = None
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("#") or not stripped:
                continue
            if not line.startswith(" ") and not line.startswith("\t"):
                current_key = stripped.rstrip(":")
                if current_key:
                    result[current_key] = []
                current_rule = None
            elif stripped.startswith("- ") and current_key:
                rule_text = stripped[2:].strip()
                if rule_text.rstrip(",").isdigit():
                    result[current_key].append(int(rule_text.rstrip(",")))
                else:
                    result[current_key].append({})
                    current_rule = result[current_key][-1]
            elif current_rule is not None:
                if ":" in stripped:
                    k, v = stripped.split(":", 1)
                    current_rule[k.strip()] = v.strip()
        return result if result else None
