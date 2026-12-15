from typing import Optional

from pydantic import BaseModel, Field, HttpUrl, field_validator

from utils.scan_selection import (
    REPOSITORY_SCAN_TYPES,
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
