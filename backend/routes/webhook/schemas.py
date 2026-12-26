from typing import List, Optional

from pydantic import BaseModel, Field, HttpUrl, field_validator, model_validator

from utils.dast_targets import normalize_dast_target_url, require_dast_authorization
from utils.scan_selection import (
    DAST_SCANNER_NAMES,
    HOST_AUDIT_SCANNER_NAMES,
    REPOSITORY_SCAN_TYPES,
    ScanMode,
    default_scanners_for_mode,
    infer_scan_mode,
    normalize_scan_mode,
    resolve_canonical_scanner_selection,
    resolve_repository_scan_types,
)
from utils.url_redaction import has_embedded_credentials


class ScanRequest(BaseModel):
    scan_mode: Optional[ScanMode] = None
    repository_url: Optional[HttpUrl] = None
    branch: str = "main"
    scan_types: List[str] = Field(default_factory=list)
    access_token: Optional[str] = None
    project_id: Optional[str] = None
    dast_target_url: Optional[str] = None
    dast_authorized: bool = False
    host_audit_enabled: bool = False

    @field_validator("repository_url")
    @classmethod
    def _reject_embedded_credentials(
        cls, value: Optional[HttpUrl]
    ) -> Optional[HttpUrl]:
        if value is not None and has_embedded_credentials(str(value)):
            raise ValueError(
                "Repository URL must not embed credentials; use access_token instead"
            )
        return value

    @field_validator("dast_target_url")
    @classmethod
    def _validate_dast_target(cls, value: Optional[str]) -> Optional[str]:
        if not value:
            return None
        return normalize_dast_target_url(value)

    @model_validator(mode="after")
    def _validate_scan_request(self) -> "ScanRequest":
        repo_present = self.repository_url is not None
        raw_types = list(self.scan_types or [])
        if self.scan_mode is None:
            self.scan_mode = infer_scan_mode(
                None,
                repository_present=repo_present,
                enabled_scanners=raw_types,
                dast_target_url=self.dast_target_url,
                host_audit_enabled=self.host_audit_enabled,
            )
        else:
            self.scan_mode = normalize_scan_mode(self.scan_mode)

        if raw_types:
            _, selected_types, unsupported = resolve_repository_scan_types(
                raw_types
            )
            if unsupported and (
                not selected_types or self.scan_mode != ScanMode.REPOSITORY
            ):
                raise ValueError(
                    "Unsupported repository scan types: "
                    + ", ".join(unsupported)
                )
            self.scan_types = raw_types
        elif self.scan_mode == ScanMode.REPOSITORY:
            self.scan_types = list(REPOSITORY_SCAN_TYPES)
        else:
            self.scan_types = default_scanners_for_mode(self.scan_mode)

        final_scanners, _ = resolve_canonical_scanner_selection(self.scan_types)
        dast_selected = any(
            name in DAST_SCANNER_NAMES for name in final_scanners
        )
        host_selected = any(
            name in HOST_AUDIT_SCANNER_NAMES for name in final_scanners
        )
        only_dast = bool(final_scanners) and all(
            name in DAST_SCANNER_NAMES for name in final_scanners
        )

        if self.scan_mode == ScanMode.LIVE:
            if repo_present:
                raise ValueError(
                    "Live Application Scan does not accept a repository URL."
                )
            if not final_scanners or not only_dast:
                raise ValueError(
                    "Live Application Scan supports only DAST scanners "
                    "(Nuclei, ZAP)."
                )
            if not self.dast_target_url:
                raise ValueError(
                    "DAST scanners (Nuclei, ZAP) require a target URL."
                )
            self.dast_target_url = normalize_dast_target_url(
                self.dast_target_url
            )
            require_dast_authorization(self.dast_authorized)
            self.host_audit_enabled = False
            # Live scans always execute the canonical DAST scanner names.
            self.scan_types = list(final_scanners)
        elif self.scan_mode == ScanMode.REPOSITORY:
            if not repo_present:
                raise ValueError(
                    "Repository URL is required for Repository Scans."
                )
            if dast_selected:
                raise ValueError(
                    "DAST scanners require full_assessment or live scan mode."
                )
            if host_selected:
                raise ValueError(
                    "Lynis host audit requires full_assessment scan mode."
                )
            self.dast_target_url = None
            self.dast_authorized = False
            self.host_audit_enabled = False
        else:
            if not repo_present:
                raise ValueError(
                    "Repository URL is required for Full Security Assessments."
                )
            if not dast_selected:
                raise ValueError(
                    "Full Security Assessment requires at least one DAST "
                    "scanner (Nuclei or ZAP)."
                )
            if not self.dast_target_url:
                raise ValueError(
                    "DAST scanners (Nuclei, ZAP) require a target URL."
                )
            self.dast_target_url = normalize_dast_target_url(
                self.dast_target_url
            )
            require_dast_authorization(self.dast_authorized)
            if host_selected and not self.host_audit_enabled:
                raise ValueError(
                    "Lynis requires explicit host audit opt-in."
                )
            if not host_selected:
                self.host_audit_enabled = False
        return self
