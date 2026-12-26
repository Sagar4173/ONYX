"""Project-scoped secret detection history and response joins."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from beanie.operators import In, NotIn, Or
from bson import ObjectId

from models.project import Project
from models.report import ScannerType, ScanReport
from models.secret_history import (
    SecretRecord,
    SecretResponse,
    SecretResponseAction,
    SecretResponseStatus,
    SecretTrendPoint,
)
from services.scanning.secrets.secret_response_service import SecretResponseService

logger = logging.getLogger(__name__)

LEGACY_CLAIM_LIMIT = 500


class SecretHistoryService:
    def __init__(self, response_service: Optional[SecretResponseService] = None):
        self.response_service = response_service or SecretResponseService()

    async def update_from_scan(self, scan_report: ScanReport):
        try:
            project_id = scan_report.project_id
            project_name = scan_report.project_name
            secrets_found: List[Dict[str, Any]] = []

            report_metadata = getattr(scan_report, "metadata", None)
            scan_types = (
                report_metadata.get("scan_types")
                if isinstance(report_metadata, dict)
                else None
            )
            if isinstance(scan_types, (list, tuple, set)) and "secrets" not in scan_types:
                return
            failed_stages = (
                report_metadata.get("failed_stages")
                if isinstance(report_metadata, dict)
                else None
            )
            if isinstance(failed_stages, (list, tuple, set)) and "secrets" in failed_stages:
                return

            for scan_result in scan_report.scan_results:
                if scan_result.scanner not in (
                    ScannerType.DETECT_SECRETS,
                    ScannerType.GITLEAKS,
                    ScannerType.SOPS,
                ):
                    continue
                scanner_name = (
                    scan_result.scanner.value
                    if hasattr(scan_result.scanner, "value")
                    else str(scan_result.scanner)
                )
                for finding in scan_result.findings:
                    raw = finding.metadata or {}
                    secrets_found.append(
                        {
                            "secret_hash": raw.get("hashed_secret", "") or finding.id,
                            "file_path": finding.file_path,
                            "secret_type": (
                                raw.get("secret_type")
                                or raw.get("type")
                                or finding.rule_id
                            ),
                            "rule_id": finding.rule_id or "",
                            "line_number": finding.line_start or 0,
                            "severity": finding.severity.value,
                            "scan_id": scan_report.scan_id,
                            "scanner": scanner_name,
                        }
                    )

            if not secrets_found:
                await self._resolve_unseen_secrets(project_id, scan_report.scan_id)
                await self._record_trend_point(project_id, project_name)
                return

            seen_keys: Set[tuple] = set()
            for secret in secrets_found:
                key = (secret["secret_hash"], secret["file_path"])
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                await self._upsert_secret(secret, project_id, project_name, scan_report.user_id)

            await self._resolve_unseen_secrets(project_id, scan_report.scan_id, seen_keys)
            await self._record_trend_point(project_id, project_name)

        except Exception as e:
            logger.error("Failed to update secret history: %s", e)

    async def _upsert_secret(
        self,
        secret: Dict[str, Any],
        project_id: Optional[str],
        project_name: str,
        user_id: Optional[str],
    ):
        existing = None
        if project_id:
            existing = await SecretRecord.find_one(
                SecretRecord.project_id == project_id,
                SecretRecord.secret_hash == secret["secret_hash"],
                SecretRecord.file_path == secret["file_path"],
            )
            if not existing:
                legacy = await SecretRecord.find_one(
                    {"project_id": None},
                    SecretRecord.project_name == project_name,
                    SecretRecord.secret_hash == secret["secret_hash"],
                    SecretRecord.file_path == secret["file_path"],
                )
                if legacy is not None and await self._legacy_record_matches_project(
                    legacy, project_id
                ):
                    existing = legacy
        else:
            existing = await SecretRecord.find_one(
                SecretRecord.project_name == project_name,
                SecretRecord.secret_hash == secret["secret_hash"],
                SecretRecord.file_path == secret["file_path"],
            )

        now = datetime.now(timezone.utc)

        if existing:
            reappeared = existing.status == "resolved"
            existing.last_seen_at = now
            existing.appearance_count += 1
            existing.status = "active"
            existing.resolved_at = None
            existing.secret_type = secret["secret_type"]
            existing.rule_id = secret["rule_id"]
            existing.scanner = secret["scanner"]
            existing.line_number = secret["line_number"]
            existing.severity = secret["severity"]
            if project_id and not existing.project_id:
                existing.project_id = project_id
            if user_id and not existing.user_id:
                existing.user_id = user_id
            if secret["scan_id"] not in existing.scan_ids:
                existing.scan_ids.append(secret["scan_id"])
            await existing.save()

            if reappeared and existing.project_id:
                try:
                    await self.response_service.append_system_event(
                        record_id=str(existing.id),
                        action=SecretResponseAction.DETECTED_AGAIN,
                        note="Detected again after being absent from a scan.",
                    )
                except Exception as exc:
                    logger.warning(
                        "Could not append secret re-detection event for %s: %s",
                        existing.id,
                        exc,
                    )
        else:
            await SecretRecord(
                secret_hash=secret["secret_hash"],
                file_path=secret["file_path"],
                secret_type=secret["secret_type"],
                rule_id=secret["rule_id"],
                scanner=secret["scanner"],
                line_number=secret["line_number"],
                severity=secret["severity"],
                project_name=project_name,
                project_id=project_id,
                user_id=user_id,
                first_seen_at=now,
                last_seen_at=now,
                scan_ids=[secret["scan_id"]],
                appearance_count=1,
                status="active",
            ).save()

    async def _legacy_record_matches_project(
        self, record: SecretRecord, project_id: str
    ) -> bool:
        """Only claim an unowned record when its scans prove ownership."""
        if not record.scan_ids:
            return False
        report_map = await self._scan_report_map(set(record.scan_ids))
        resolved_projects = {
            report.get("project_id")
            for report in report_map.values()
            if report.get("project_id")
        }
        return resolved_projects == {project_id}

    async def _resolve_unseen_secrets(
        self,
        project_id: Optional[str],
        scan_id: str,
        seen_keys: Optional[Set[tuple]] = None,
    ):
        # Without a project id we cannot safely resolve records across tenants
        # that share a repository name. The next project-linked scan will do it.
        if not project_id:
            return

        if seen_keys is None:
            seen_keys = set()

        cursor = SecretRecord.find(
            SecretRecord.project_id == project_id,
            SecretRecord.status == "active",
        )
        async for record in cursor:
            key = (record.secret_hash, record.file_path)
            if key not in seen_keys and scan_id not in record.scan_ids:
                record.status = "resolved"
                record.resolved_at = datetime.now(timezone.utc)
                await record.save()

    async def _record_trend_point(
        self,
        project_id: Optional[str],
        project_name: str,
    ):
        if not project_id:
            return

        today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

        existing = await SecretTrendPoint.find_one(
            SecretTrendPoint.project_id == project_id,
            SecretTrendPoint.date == today,
        )

        total_active = await SecretRecord.find(
            SecretRecord.project_id == project_id,
            SecretRecord.status == "active",
        ).count()

        if existing:
            existing.total_active = total_active
            existing.project_name = project_name
            await existing.save()
        else:
            await SecretTrendPoint(
                project_name=project_name,
                project_id=project_id,
                date=today,
                total_active=total_active,
            ).save()

    async def claim_legacy_records(self, project: Project, limit: int = LEGACY_CLAIM_LIMIT) -> int:
        """Attach unowned records to a project only when the evidence is unambiguous."""
        project_id = str(project.id)
        scan_ids = await self._project_scan_ids(project_id)
        if not scan_ids:
            return 0

        claimed = 0
        candidates = await SecretRecord.find(
            {"project_id": None},
            In(SecretRecord.scan_ids, list(scan_ids)),
        ).limit(limit).to_list()
        if not candidates:
            return 0

        report_map = await self._scan_report_map(
            {scan_id for candidate in candidates for scan_id in candidate.scan_ids}
        )
        for candidate in candidates:
            resolved_projects = {
                report.get("project_id")
                for scan_id, report in report_map.items()
                if scan_id in candidate.scan_ids and report.get("project_id")
            }
            if resolved_projects != {project_id}:
                continue
            matched_report = next(
                (
                    report
                    for scan_id, report in report_map.items()
                    if scan_id in candidate.scan_ids
                    and report.get("project_id") == project_id
                ),
                None,
            )
            candidate.project_id = project_id
            candidate.user_id = (
                (matched_report or {}).get("user_id") or project.owner_id
            )
            await candidate.save()
            claimed += 1
        return claimed

    async def resolve_record_project(self, record: SecretRecord) -> Optional[Project]:
        """Resolve and, when possible, claim the project that owns a record."""
        if record.project_id:
            try:
                return await Project.get(record.project_id)
            except Exception:
                return None

        if not record.scan_ids:
            return None

        report_map = await self._scan_report_map(set(record.scan_ids))
        resolved_projects = {
            report.get("project_id")
            for report in report_map.values()
            if report.get("project_id")
        }
        if len(resolved_projects) != 1:
            return None

        project_id = next(iter(resolved_projects))
        try:
            project = await Project.get(project_id)
        except Exception:
            return None
        if project is None:
            return None

        record.project_id = project_id
        matched_report = next(
            (report for report in report_map.values() if report.get("project_id") == project_id),
            None,
        )
        record.user_id = (matched_report or {}).get("user_id") or project.owner_id
        await record.save()
        return project

    async def get_secret_history(
        self,
        project: Project,
        limit: int = 50,
        offset: int = 0,
        status: Optional[str] = None,
        response_status: Optional[SecretResponseStatus] = None,
    ) -> Dict[str, Any]:
        project_id = str(project.id)
        await self.claim_legacy_records(project)

        query = SecretRecord.find(SecretRecord.project_id == project_id)
        if status:
            query = query.find(SecretRecord.status == status)

        if response_status:
            query = await self._apply_response_filter(query, project_id, response_status)

        total = await query.count()
        records = (
            await query.sort(-SecretRecord.last_seen_at)
            .skip(offset)
            .limit(limit)
            .to_list()
        )
        response_map = await self.response_service.get_for_records(
            [str(record.id) for record in records]
        )

        return {
            "total": total,
            "offset": offset,
            "limit": limit,
            "records": [
                self.serialize_record(record, response_map.get(str(record.id)))
                for record in records
            ],
        }

    async def _apply_response_filter(self, query, project_id: str, response_status):
        responses = await self.response_service.get_for_project(project_id)
        all_ids = [response.secret_record_id for response in responses]
        if response_status == SecretResponseStatus.NEEDS_REVIEW:
            needs_ids = [
                response.secret_record_id
                for response in responses
                if response.status == SecretResponseStatus.NEEDS_REVIEW
            ]
            conditions = []
            needs_object_ids = _object_ids(needs_ids)
            if needs_object_ids:
                conditions.append(In(SecretRecord.id, needs_object_ids))
            missing_condition = NotIn(SecretRecord.id, _object_ids(all_ids))
            return query.find(
                Or(*conditions, missing_condition) if conditions else missing_condition
            )

        matching_ids = [
            response.secret_record_id
            for response in responses
            if response.status == response_status
        ]
        object_ids = _object_ids(matching_ids)
        if not object_ids:
            return query.find(SecretRecord.id == ObjectId("000000000000000000000000"))
        return query.find(In(SecretRecord.id, object_ids))

    async def get_summary(self, project: Project) -> Dict[str, Any]:
        project_id = str(project.id)
        await self.claim_legacy_records(project)

        total = await SecretRecord.find(SecretRecord.project_id == project_id).count()
        active = await SecretRecord.find(
            SecretRecord.project_id == project_id,
            SecretRecord.status == "active",
        ).count()
        resolved = await SecretRecord.find(
            SecretRecord.project_id == project_id,
            SecretRecord.status == "resolved",
        ).count()
        dismissed = await SecretRecord.find(
            SecretRecord.project_id == project_id,
            SecretRecord.status == "dismissed",
        ).count()

        responses = await self.response_service.get_for_project(project_id)
        counts = {status.value: 0 for status in SecretResponseStatus}
        responded_ids = set()
        for response in responses:
            counts[response.status.value] += 1
            responded_ids.add(response.secret_record_id)
        counts[SecretResponseStatus.NEEDS_REVIEW.value] += max(
            0, total - len(responded_ids)
        )

        return {
            "total": total,
            "active": active,
            "resolved": resolved,
            "dismissed": dismissed,
            "responses": counts,
        }

    async def get_trends(self, project: Project, limit: int = 30) -> List[Dict[str, Any]]:
        points = (
            await SecretTrendPoint.find(
                SecretTrendPoint.project_id == str(project.id),
            )
            .sort(-SecretTrendPoint.date)
            .limit(limit)
            .to_list()
        )

        ordered = list(reversed(points))
        result = []
        for i, point in enumerate(ordered):
            new_count = 0
            resolved_count = 0
            if i > 0:
                prev = ordered[i - 1]
                new_count = max(0, point.total_active - prev.total_active)
                resolved_count = max(0, prev.total_active - point.total_active)

            result.append(
                {
                    "date": _iso(point.date),
                    "total_active": point.total_active,
                    "new_secrets": new_count,
                    "resolved_secrets": resolved_count,
                }
            )

        return result

    async def get_record(self, record_id: str) -> Optional[SecretRecord]:
        try:
            return await SecretRecord.get(record_id)
        except Exception:
            return None

    def serialize_record(
        self,
        record: SecretRecord,
        response: Optional[SecretResponse],
    ) -> Dict[str, Any]:
        response_status = (
            response.status if response else SecretResponseStatus.NEEDS_REVIEW
        )
        return {
            "id": str(record.id),
            "secret_hash": record.secret_hash[:16] + "...",
            "file_path": record.file_path,
            "secret_type": record.secret_type,
            "rule_id": record.rule_id,
            "scanner": record.scanner,
            "line_number": record.line_number,
            "severity": record.severity,
            "project_id": record.project_id,
            "project_name": record.project_name,
            "first_seen_at": _iso(record.first_seen_at),
            "last_seen_at": _iso(record.last_seen_at),
            "resolved_at": _iso(record.resolved_at),
            "appearance_count": record.appearance_count,
            "status": record.status,
            "response_status": response_status.value,
            "response_owner": response.owner if response else None,
            "response_updated_at": _iso(response.updated_at) if response else None,
            "response_revision": response.revision if response else 0,
        }

    async def _project_scan_ids(self, project_id: str) -> Set[str]:
        cursor = ScanReport.get_motor_collection().find(
            {"project_id": project_id},
            {"scan_id": 1},
        )
        return {doc["scan_id"] async for doc in cursor if doc.get("scan_id")}

    async def _scan_report_map(self, scan_ids: Set[str]) -> Dict[str, Dict[str, Any]]:
        if not scan_ids:
            return {}
        cursor = ScanReport.get_motor_collection().find(
            {"scan_id": {"$in": list(scan_ids)}},
            {"scan_id": 1, "project_id": 1, "user_id": 1},
        )
        return {doc["scan_id"]: doc async for doc in cursor if doc.get("scan_id")}


def _object_ids(values) -> List[ObjectId]:
    result = []
    for value in values:
        try:
            result.append(ObjectId(str(value)))
        except Exception as exc:
            logger.debug("Skipping invalid object identifier: %s", type(exc).__name__)
            continue
    return result


def _iso(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


__all__ = ["LEGACY_CLAIM_LIMIT", "SecretHistoryService"]
