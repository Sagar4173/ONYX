from typing import Optional

from pydantic import BaseModel, Field, HttpUrl, field_validator, model_validator

from utils.dast_targets import normalize_dast_target_url
from utils.scan_selection import (
    DAST_SCANNER_NAMES,
    HOST_AUDIT_SCANNER_NAMES,
    REPOSITORY_SCAN_TYPES,
    resolve_canonical_scanner_selection,
    resolve_repository_scan_types,
)
from utils.url_redaction import has_embedded_credentials


class ScanRequest(BaseModel):
    repository_url: HttpUrl
    branch: str = "main"
    scan_types: list[str] = Field(
        default_factory=lambda: list(REPOSITORY_SCAN_TYPES)
    )
    access_token: Optional[str] = None
    project_id: Optional[str] = None
    dast_target_url: Optional[str] = None
    host_audit_enabled: bool = False

    @field_validator("scan_types")
    @classmethod
    def _require_executable_scan_types(cls, value: list[str]) -> list[str]:
        _, selected, unsupported = resolve_repository_scan_types(value)
        if not selected:
            raise ValueError(
                "Unsupported repository scan types: "
                + ", ".join(unsupported or value)
            )
        return value

    @field_validator("repository_url")
    @classmethod
    def _reject_embedded_credentials(cls, value: HttpUrl) -> HttpUrl:
        if has_embedded_credentials(str(value)):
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
    def _validate_scanner_prerequisites(self) -> "ScanRequest":
        # An empty selection is treated like the default repository stages, not
        # as every canonical scanner (which would pull in DAST and Lynis).
        selected, _ = resolve_canonical_scanner_selection(
            self.scan_types or list(REPOSITORY_SCAN_TYPES)
        )
        if any(name in DAST_SCANNER_NAMES for name in selected) and not self.dast_target_url:
            raise ValueError(
                "DAST scanners (Nuclei, ZAP) require a target URL."
            )
        if any(name in HOST_AUDIT_SCANNER_NAMES for name in selected):
            if not self.host_audit_enabled:
                raise ValueError(
                    "Lynis requires explicit host audit opt-in."
                )
        return self
