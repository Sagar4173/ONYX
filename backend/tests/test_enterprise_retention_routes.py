from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from routes.enterprise.schemas import RetentionPolicyCreate, RetentionPolicyUpdate


class FakeUpdateResult:
    def __init__(self, matched_count):
        self.matched_count = matched_count


class FakeDeleteResult:
    def __init__(self, deleted_count):
        self.deleted_count = deleted_count


class FakeCollection:
    def __init__(self, docs):
        self.docs = docs

    @staticmethod
    def _matches(doc, query):
        if "$or" in query:
            return any(FakeCollection._matches(doc, part) for part in query["$or"])
        return all(doc.get(key) == value for key, value in query.items())

    async def update_one(self, query, update):
        for doc in self.docs:
            if self._matches(doc, query):
                doc.update(update["$set"])
                return FakeUpdateResult(1)
        return FakeUpdateResult(0)

    async def delete_one(self, query):
        for index, doc in enumerate(self.docs):
            if self._matches(doc, query):
                self.docs.pop(index)
                return FakeDeleteResult(1)
        return FakeDeleteResult(0)


def _db():
    return {"retention_policies": FakeCollection([])}


@pytest.mark.asyncio
async def test_update_retention_policy_updates_fields():
    from routes.enterprise.retention import update_retention_policy

    db = _db()
    db["retention_policies"].docs.append(
        {
            "policy_id": "retention_1",
            "policy_type": "scan_results",
            "retention_days": 365,
            "action": "delete",
            "enabled": True,
        }
    )

    result = await update_retention_policy(
        "retention_1",
        RetentionPolicyUpdate(
            retention_days=30, action="archive", enabled=False, compliance_requirement="SOX"
        ),
        current_user=None,
        db=db,
    )

    assert result == {"success": True, "policy_id": "retention_1"}
    policy = db["retention_policies"].docs[0]
    assert policy["retention_days"] == 30
    assert policy["action"] == "archive"
    assert policy["enabled"] is False
    assert policy["compliance_requirement"] == "SOX"


@pytest.mark.asyncio
async def test_update_retention_policy_rejects_invalid_action():
    from routes.enterprise.retention import update_retention_policy

    with pytest.raises(HTTPException) as excinfo:
        await update_retention_policy(
            "retention_1",
            RetentionPolicyUpdate(action="not-an-action"),
            current_user=None,
            db=_db(),
        )

    assert excinfo.value.status_code == 400


@pytest.mark.asyncio
async def test_update_retention_policy_missing_returns_404():
    from routes.enterprise.retention import update_retention_policy

    with pytest.raises(HTTPException) as excinfo:
        await update_retention_policy(
            "missing",
            RetentionPolicyUpdate(enabled=False),
            current_user=None,
            db=_db(),
        )

    assert excinfo.value.status_code == 404


@pytest.mark.asyncio
async def test_delete_retention_policy_removes_document():
    from routes.enterprise.retention import delete_retention_policy

    db = _db()
    db["retention_policies"].docs.append({"policy_id": "retention_1"})

    result = await delete_retention_policy(
        "retention_1", current_user=None, db=db
    )

    assert result == {"success": True, "policy_id": "retention_1"}
    assert db["retention_policies"].docs == []


@pytest.mark.asyncio
async def test_delete_retention_policy_missing_returns_404():
    from routes.enterprise.retention import delete_retention_policy

    with pytest.raises(HTTPException) as excinfo:
        await delete_retention_policy("missing", current_user=None, db=_db())

    assert excinfo.value.status_code == 404


@pytest.mark.asyncio
async def test_create_retention_policy_forwards_compliance_requirement():
    from routes.enterprise.retention import create_retention_policy

    service = AsyncMock()
    service.create_retention_policy = AsyncMock(
        return_value={"success": True, "policy_id": "retention_1"}
    )

    with patch(
        "routes.enterprise.retention.get_retention_service", return_value=service
    ):
        result = await create_retention_policy(
            RetentionPolicyCreate(
                policy_type="scan_results",
                retention_days=30,
                action="delete",
                compliance_requirement="SOX",
            ),
            current_user=None,
            db=_db(),
        )

    assert result["success"] is True
    service.create_retention_policy.assert_awaited_once()
    kwargs = service.create_retention_policy.await_args.kwargs
    assert kwargs["retention_days"] == 30
    assert kwargs["enabled"] is True
    assert kwargs["compliance_requirement"] == "SOX"
    assert kwargs["policy_type"].value == "scan_results"
    assert kwargs["action"].value == "delete"
