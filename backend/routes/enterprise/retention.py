import logging

from fastapi import APIRouter, Depends, HTTPException

from models.user import User, UserRole
from routes.dependencies import auth_service, get_current_user
from routes.enterprise.dependencies import get_database
from routes.enterprise.schemas import RetentionPolicyCreate, RetentionPolicyUpdate
from services.analytics.data_retention_service import (
    RetentionAction,
    RetentionPolicyType,
    build_retention_policy_filter,
    get_retention_service,
)
from utils.error_handling import get_safe_error_detail

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/retention/policies")
async def create_retention_policy(
    policy: RetentionPolicyCreate,
    current_user: User = Depends(auth_service.require_role(UserRole.ADMIN)),
    db=Depends(get_database),
):
    try:
        retention_service = get_retention_service(db)

        try:
            policy_type = RetentionPolicyType(policy.policy_type)
            action = RetentionAction(policy.action)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

        result = await retention_service.create_retention_policy(
            policy_type=policy_type,
            retention_days=policy.retention_days,
            action=action,
            enabled=policy.enabled,
            compliance_requirement=policy.compliance_requirement,
            metadata=policy.metadata,
        )

        if not result.get("success"):
            raise HTTPException(status_code=500, detail=result.get("error"))

        return result

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=get_safe_error_detail(e))


@router.put("/retention/policies/{policy_id}")
async def update_retention_policy(
    policy_id: str,
    policy: RetentionPolicyUpdate,
    current_user: User = Depends(auth_service.require_role(UserRole.ADMIN)),
    db=Depends(get_database),
):
    try:
        updates = {}

        if policy.policy_type is not None:
            try:
                updates["policy_type"] = RetentionPolicyType(policy.policy_type).value
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))
        if policy.action is not None:
            try:
                updates["action"] = RetentionAction(policy.action).value
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))
        if policy.retention_days is not None:
            updates["retention_days"] = policy.retention_days
        if policy.enabled is not None:
            updates["enabled"] = policy.enabled
        if policy.compliance_requirement is not None:
            updates["compliance_requirement"] = policy.compliance_requirement
        if policy.metadata is not None:
            updates["metadata"] = policy.metadata

        if not updates:
            raise HTTPException(status_code=400, detail="No fields to update")

        result = await db["retention_policies"].update_one(
            build_retention_policy_filter(policy_id),
            {"$set": updates},
        )

        if result.matched_count == 0:
            raise HTTPException(status_code=404, detail="Retention policy not found")

        return {"success": True, "policy_id": policy_id}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=get_safe_error_detail(e))


@router.delete("/retention/policies/{policy_id}")
async def delete_retention_policy(
    policy_id: str,
    current_user: User = Depends(auth_service.require_role(UserRole.ADMIN)),
    db=Depends(get_database),
):
    try:
        result = await db["retention_policies"].delete_one(
            build_retention_policy_filter(policy_id)
        )

        if result.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Retention policy not found")

        return {"success": True, "policy_id": policy_id}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=get_safe_error_detail(e))


@router.post("/retention/policies/{policy_id}/execute")
async def execute_retention_policy(
    policy_id: str,
    current_user: User = Depends(auth_service.require_role(UserRole.ADMIN)),
    db=Depends(get_database),
):
    try:
        retention_service = get_retention_service(db)
        result = await retention_service.execute_retention_policy(policy_id)

        if not result.get("success"):
            raise HTTPException(status_code=500, detail=result.get("error"))

        return result

    except Exception as e:
        raise HTTPException(status_code=500, detail=get_safe_error_detail(e))


@router.post("/retention/policies/execute-all")
async def execute_all_retention_policies(
    current_user: User = Depends(auth_service.require_role(UserRole.ADMIN)),
    db=Depends(get_database),
):
    try:
        retention_service = get_retention_service(db)
        result = await retention_service.execute_all_policies()

        if not result.get("success"):
            raise HTTPException(status_code=500, detail=result.get("error"))

        return result

    except Exception as e:
        raise HTTPException(status_code=500, detail=get_safe_error_detail(e))


@router.get("/retention/statistics")
async def get_retention_statistics(
    current_user: User = Depends(get_current_user),
    db=Depends(get_database),
):
    try:
        retention_service = get_retention_service(db)
        result = await retention_service.get_retention_statistics()

        if not result.get("success"):
            raise HTTPException(status_code=500, detail=result.get("error"))

        return result

    except Exception as e:
        raise HTTPException(status_code=500, detail=get_safe_error_detail(e))


@router.post("/retention/initialize-defaults")
async def initialize_default_retention_policies(
    current_user: User = Depends(auth_service.require_role(UserRole.ADMIN)),
    db=Depends(get_database),
):
    try:
        retention_service = get_retention_service(db)
        result = await retention_service.initialize_default_policies()

        if not result.get("success"):
            raise HTTPException(status_code=500, detail=result.get("error"))

        return result

    except Exception as e:
        raise HTTPException(status_code=500, detail=get_safe_error_detail(e))
