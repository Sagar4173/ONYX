import json
import logging
from dataclasses import asdict
from enum import Enum
from typing import Any, Dict, Literal, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from models.report import ScanReport
from routes.dependencies import get_current_user
from routes.enterprise_security.access import ensure_project_access
from routes.reports.report_dependencies import get_accessible_scan_report
from services.scanning.utils.sbom import SBOMFormat, get_sbom_service
from utils.error_handling import get_safe_error_detail
from utils.repo_clone import RepoCloneError, repo_cloner, validate_repo_url

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/sbom", tags=["Enterprise Security - SBOM"])

_FORMAT_MAP = {
    "spdx": SBOMFormat.SPDX_JSON,
    "cyclonedx": SBOMFormat.CYCLONEDX_JSON,
    "cyclonedx-xml": SBOMFormat.CYCLONEDX_XML,
}


class SBOMGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repository_url: Optional[str] = Field(
        default=None, description="Remote git repository URL to clone and inspect"
    )
    project_id: Optional[str] = Field(
        default=None, description="Project whose latest scan repository should be inspected"
    )
    scan_id: Optional[str] = Field(
        default=None, description="Scan report whose repository should be inspected"
    )
    format: Literal["spdx", "cyclonedx", "cyclonedx-xml"] = Field(default="spdx")
    include_dev_deps: bool = Field(default=False, description="Include dev dependencies")
    enrich_vulnerabilities: bool = Field(
        default=True, description="Enrich with vulnerability data"
    )

    @model_validator(mode="after")
    def _exactly_one_source(self):
        sources = [self.repository_url, self.project_id, self.scan_id]
        if sum(source is not None for source in sources) != 1:
            raise ValueError("Provide exactly one of repository_url, project_id, or scan_id")
        return self


def _repository_name(url: str) -> str:
    path = urlparse(url.split("?", 1)[0].split("#", 1)[0]).path.rstrip("/")
    name = path.rsplit("/", 1)[-1] or "repository"
    return name[:-4] if name.endswith(".git") else name


async def _resolve_source(
    request: SBOMGenerateRequest, current_user
) -> tuple[str, str, Optional[str], str]:
    """Return (repository_url, project_name, branch, source_description)."""
    if request.repository_url:
        validate_repo_url(request.repository_url)
        return (
            request.repository_url,
            _repository_name(request.repository_url),
            None,
            "repository_url",
        )

    if request.scan_id:
        report = await get_accessible_scan_report(request.scan_id, str(current_user.id))
        if not report:
            raise HTTPException(status_code=404, detail="Scan not found")
        metadata = report.git_metadata
        return (
            metadata.repository_url,
            report.project_name,
            metadata.branch,
            f"scan:{request.scan_id}",
        )

    await ensure_project_access(request.project_id, current_user)
    report = await ScanReport.find({"project_id": request.project_id}).sort(
        "-completed_at"
    ).first_or_none()
    if report:
        metadata = report.git_metadata
        return (
            metadata.repository_url,
            report.project_name,
            metadata.branch,
            f"project:{request.project_id}",
        )

    # Fall back to the project's configured repository when no scan exists yet.
    from models.project import Project

    try:
        project = await Project.get(request.project_id)
    except Exception:
        project = None
    if not project or not project.repository or not project.repository.url:
        raise HTTPException(
            status_code=404,
            detail="No scanned repository is available for this project",
        )
    return (
        project.repository.url,
        project.name,
        project.repository.branch,
        f"project:{request.project_id}",
    )


async def _generate(
    request: SBOMGenerateRequest, current_user
) -> tuple[Dict[str, Any], str]:
    repository_url, project_name, branch, _source = await _resolve_source(
        request, current_user
    )
    sbom_format = _FORMAT_MAP[request.format]

    try:
        clone_info = await repo_cloner.clone_repository(
            repository_url, branch=branch, depth=1
        )
    except RepoCloneError as exc:
        raise HTTPException(status_code=400, detail=get_safe_error_detail(exc))

    local_path = clone_info["local_path"]
    try:
        sbom = await get_sbom_service().generate_sbom(
            project_path=local_path,
            project_name=project_name,
            output_format=sbom_format,
            include_vulnerabilities=request.enrich_vulnerabilities,
            include_licenses=True,
        )
        return _sbom_to_dict(sbom), request.format
    finally:
        await repo_cloner.cleanup_repository(local_path)


@router.post("/generate")
async def generate_sbom(request: SBOMGenerateRequest, current_user=Depends(get_current_user)) -> Dict[str, Any]:
    try:
        sbom_dict, sbom_format = await _generate(request, current_user)
        return {
            "success": True,
            "format": sbom_format,
            "sbom": sbom_dict,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating SBOM: {e}")
        raise HTTPException(status_code=500, detail=get_safe_error_detail(e))


@router.post("/generate/download")
async def generate_sbom_download(
    request: SBOMGenerateRequest, current_user=Depends(get_current_user)
):
    try:
        sbom_dict, sbom_format = await _generate(request, current_user)

        if request.format == "cyclonedx-xml":
            content = dict_to_xml(sbom_dict, root_name="bom")
            media_type = "application/xml"
            filename = f"sbom-{sbom_format}.xml"
        else:
            content = json.dumps(sbom_dict, indent=2)
            media_type = "application/json"
            filename = f"sbom-{sbom_format}.json"

        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating SBOM download: {e}")
        raise HTTPException(status_code=500, detail=get_safe_error_detail(e))


@router.get("/formats")
async def get_supported_sbom_formats() -> Dict[str, Any]:
    return {
        "formats": [
            {
                "id": "spdx",
                "name": "SPDX 2.3",
                "description": "Software Package Data Exchange - Linux Foundation standard",
                "output_types": ["json"],
                "compliance": ["NTIA", "Executive Order 14028"],
            },
            {
                "id": "cyclonedx",
                "name": "CycloneDX 1.5",
                "description": "OWASP lightweight SBOM standard",
                "output_types": ["json", "xml"],
                "compliance": ["OWASP", "FDA", "NTIA"],
            },
        ],
        "supported_languages": [
            "Python",
            "JavaScript",
            "TypeScript",
            "Go",
            "Rust",
            "Java",
            "Ruby",
            ".NET/C#",
        ],
    }


def _sbom_to_dict(sbom) -> dict:
    if isinstance(sbom, dict):
        return sbom
    try:
        result = asdict(sbom)

        def convert_enums(obj):
            if isinstance(obj, dict):
                return {k: convert_enums(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [convert_enums(item) for item in obj]
            elif isinstance(obj, Enum):
                return obj.value
            elif hasattr(obj, "isoformat"):
                return obj.isoformat()
            return obj

        return convert_enums(result)
    except Exception as e:
        logger.warning(f"Failed to convert SBOM to dict via asdict: {e}")
        return vars(sbom) if hasattr(sbom, "__dict__") else str(sbom)


def dict_to_xml(data: dict, root_name: str = "root") -> str:
    def _to_xml(d, parent):
        xml = ""
        if isinstance(d, dict):
            for key, val in d.items():
                xml += f"<{key}>{_to_xml(val, key)}</{key}>"
        elif isinstance(d, list):
            for item in d:
                xml += f"<item>{_to_xml(item, 'item')}</item>"
        else:
            xml = str(d) if d is not None else ""
        return xml

    return f'<?xml version="1.0" encoding="UTF-8"?><{root_name}>{_to_xml(data, root_name)}</{root_name}>'
