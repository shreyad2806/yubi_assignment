"""Business logic for policies and immutable policy version publishing."""

from __future__ import annotations

import hashlib
import json
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    InvalidPolicyTransitionError,
    PolicyKeyConflictError,
    PolicyNotFoundError,
)
from app.core.logging import get_logger
from app.models.enums import PolicyStatus
from app.models.policy import Policy, PolicyVersion
from app.repositories.audit import AuditRepository
from app.repositories.base import extract_constraint_name
from app.repositories.policy import (
    PolicyCreateData,
    PolicyRepository,
    PolicyVersionCreateData,
)
from app.schemas.policy import PolicyCreateRequest, PolicyVersionCreateInput

logger = get_logger(__name__)


def _compute_version_content_hash(
    *,
    severity: str,
    evaluation_mode: str,
    rule_definition: dict,
) -> str:
    canonical = {
        "severity": severity,
        "evaluation_mode": evaluation_mode,
        "rule_definition": rule_definition,
    }
    encoded = json.dumps(
        canonical,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _build_version_data(values: PolicyVersionCreateInput) -> PolicyVersionCreateData:
    assert values.severity is not None
    assert values.evaluation_mode is not None
    content_hash = _compute_version_content_hash(
        severity=values.severity.value,
        evaluation_mode=values.evaluation_mode.value,
        rule_definition=values.rules,
    )
    return PolicyVersionCreateData(
        severity=values.severity.value,
        evaluation_mode=values.evaluation_mode.value,
        rule_definition=values.rules,
        content_hash=content_hash,
        version_label=values.version_label,
        change_summary=values.change_summary,
        rationale=values.rationale,
    )


class PolicyService:
    """Coordinates policy lifecycle and append-only policy version publishing."""

    @staticmethod
    async def create_policy(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        request: PolicyCreateRequest,
        request_id: str | None = None,
        ip_address: str | None = None,
    ) -> Policy:
        """Create a policy, its immutable version 1, and an audit event atomically."""
        assert request.policy_key is not None
        policy_values = PolicyCreateData(
            policy_key=request.policy_key,
            name=request.name,
            category=request.category,
            description=request.description,
            status=PolicyStatus.DRAFT.value,
        )
        version_values = _build_version_data(request.initial_version)

        try:
            policy = await PolicyRepository.create(
                session,
                workspace_id=workspace_id,
                values=policy_values,
                initial_version=version_values,
            )
            await AuditRepository.create(
                session,
                workspace_id=workspace_id,
                action="policy.created",
                entity_type="policy",
                entity_id=policy.id,
                request_id=request_id,
                ip_address=ip_address,
                metadata={
                    "policy_key": policy.policy_key,
                    "name": policy.name,
                    "category": policy.category,
                    "status": policy.status,
                    "version_id": str(policy.current_version_id),
                    "version_number": 1,
                },
            )
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            if extract_constraint_name(exc) == "uq_policies_workspace_policy_key":
                raise PolicyKeyConflictError() from exc
            raise
        except Exception:
            await session.rollback()
            raise

        reloaded = await PolicyRepository.get_by_id(
            session,
            workspace_id=workspace_id,
            policy_id=policy.id,
        )
        assert reloaded is not None
        logger.info(
            "policy_created",
            workspace_id=str(workspace_id),
            policy_id=str(reloaded.id),
            policy_key=reloaded.policy_key,
        )
        return reloaded

    @staticmethod
    async def list_policies(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        limit: int,
        offset: int,
        search: str | None = None,
        status: str | None = None,
        category: str | None = None,
    ) -> tuple[list[Policy], int]:
        """List policies scoped to the active workspace."""
        return await PolicyRepository.list(
            session,
            workspace_id=workspace_id,
            limit=limit,
            offset=offset,
            search=search,
            status=status,
            category=category,
        )

    @staticmethod
    async def get_policy(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        policy_id: UUID,
    ) -> Policy:
        """Retrieve a policy and its current version summary."""
        policy = await PolicyRepository.get_by_id(
            session,
            workspace_id=workspace_id,
            policy_id=policy_id,
        )
        if policy is None:
            raise PolicyNotFoundError()
        return policy

    @staticmethod
    async def publish_version(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        policy_id: UUID,
        request: PolicyVersionCreateInput,
        request_id: str | None = None,
        ip_address: str | None = None,
    ) -> PolicyVersion:
        """Publish a new immutable policy version without mutating prior versions."""
        version_values = _build_version_data(request)
        try:
            policy = await PolicyRepository.get_by_id(
                session,
                workspace_id=workspace_id,
                policy_id=policy_id,
                for_update=True,
            )
            if policy is None:
                raise PolicyNotFoundError()

            if policy.status == PolicyStatus.ARCHIVED.value:
                raise InvalidPolicyTransitionError(
                    "Cannot publish a new version for an archived policy."
                )

            version = await PolicyRepository.publish_version(
                session,
                workspace_id=workspace_id,
                policy=policy,
                values=version_values,
            )
            await AuditRepository.create(
                session,
                workspace_id=workspace_id,
                action="policy.version_published",
                entity_type="policy",
                entity_id=policy.id,
                request_id=request_id,
                ip_address=ip_address,
                metadata={
                    "policy_key": policy.policy_key,
                    "version_id": str(version.id),
                    "version_number": version.version_number,
                    "content_hash": version.content_hash,
                },
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise

        logger.info(
            "policy_version_published",
            workspace_id=str(workspace_id),
            policy_id=str(policy_id),
            version_number=version.version_number,
        )
        return version

    @staticmethod
    async def list_versions(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        policy_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[PolicyVersion], int]:
        """List immutable version history for a workspace-owned policy."""
        policy = await PolicyRepository.get_by_id(
            session,
            workspace_id=workspace_id,
            policy_id=policy_id,
        )
        if policy is None:
            raise PolicyNotFoundError()

        return await PolicyRepository.list_versions(
            session,
            workspace_id=workspace_id,
            policy_id=policy_id,
            limit=limit,
            offset=offset,
        )

    @staticmethod
    async def activate_policy(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        policy_id: UUID,
        request_id: str | None = None,
        ip_address: str | None = None,
    ) -> Policy:
        """Transition an eligible policy to active status."""
        try:
            policy = await PolicyRepository.get_by_id(
                session,
                workspace_id=workspace_id,
                policy_id=policy_id,
                for_update=True,
            )
            if policy is None:
                raise PolicyNotFoundError()

            if policy.status == PolicyStatus.ARCHIVED.value:
                raise InvalidPolicyTransitionError(
                    "Archived policies cannot be activated."
                )
            if policy.status == PolicyStatus.ACTIVE.value:
                raise InvalidPolicyTransitionError("Policy is already active.")
            if policy.current_version_id is None:
                raise InvalidPolicyTransitionError(
                    "Policy must have a current version before activation."
                )

            previous_status = policy.status
            policy.status = PolicyStatus.ACTIVE.value
            await session.flush()

            await AuditRepository.create(
                session,
                workspace_id=workspace_id,
                action="policy.activated",
                entity_type="policy",
                entity_id=policy.id,
                request_id=request_id,
                ip_address=ip_address,
                metadata={
                    "policy_key": policy.policy_key,
                    "previous_status": previous_status,
                    "new_status": policy.status,
                    "current_version_id": str(policy.current_version_id),
                },
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise

        reloaded = await PolicyRepository.get_by_id(
            session,
            workspace_id=workspace_id,
            policy_id=policy_id,
        )
        assert reloaded is not None
        logger.info(
            "policy_activated",
            workspace_id=str(workspace_id),
            policy_id=str(policy_id),
        )
        return reloaded

    @staticmethod
    async def archive_policy(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        policy_id: UUID,
        reason: str | None = None,
        request_id: str | None = None,
        ip_address: str | None = None,
    ) -> Policy:
        """Transition a policy to archived status while preserving version history."""
        try:
            policy = await PolicyRepository.get_by_id(
                session,
                workspace_id=workspace_id,
                policy_id=policy_id,
                for_update=True,
            )
            if policy is None:
                raise PolicyNotFoundError()

            if policy.status == PolicyStatus.ARCHIVED.value:
                raise InvalidPolicyTransitionError("Policy is already archived.")

            previous_status = policy.status
            policy.status = PolicyStatus.ARCHIVED.value
            await session.flush()

            details: dict[str, object] = {
                "policy_key": policy.policy_key,
                "previous_status": previous_status,
                "new_status": policy.status,
            }
            if reason is not None:
                details["reason"] = reason

            await AuditRepository.create(
                session,
                workspace_id=workspace_id,
                action="policy.archived",
                entity_type="policy",
                entity_id=policy.id,
                request_id=request_id,
                ip_address=ip_address,
                metadata=details,
            )
            await session.commit()
        except Exception:
            await session.rollback()
            raise

        reloaded = await PolicyRepository.get_by_id(
            session,
            workspace_id=workspace_id,
            policy_id=policy_id,
        )
        assert reloaded is not None
        logger.info(
            "policy_archived",
            workspace_id=str(workspace_id),
            policy_id=str(policy_id),
        )
        return reloaded
