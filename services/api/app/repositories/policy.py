"""Workspace-scoped repository for policies and immutable policy versions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.enums import PolicyStatus
from app.models.policy import Policy, PolicyVersion
from app.repositories.base import escape_like, execute_paginated


@dataclass(frozen=True, slots=True)
class PolicyVersionCreateData:
    """Validated immutable policy version attributes."""

    severity: str
    evaluation_mode: str
    rule_definition: dict[str, Any]
    content_hash: str
    version_label: str | None = None
    change_summary: str | None = None
    rationale: str | None = None


@dataclass(frozen=True, slots=True)
class PolicyCreateData:
    """Validated policy container attributes."""

    policy_key: str
    name: str
    category: str
    description: str | None = None
    status: str = PolicyStatus.DRAFT.value


class PolicyRepository:
    """Data access methods for policies and append-only policy_versions."""

    @staticmethod
    async def create(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        values: PolicyCreateData,
        initial_version: PolicyVersionCreateData,
    ) -> Policy:
        policy = Policy(
            workspace_id=workspace_id,
            policy_key=values.policy_key,
            name=values.name,
            category=values.category,
            description=values.description,
            status=values.status,
        )
        session.add(policy)
        await session.flush()

        version = PolicyVersion(
            workspace_id=workspace_id,
            policy_id=policy.id,
            version_number=1,
            version_label=initial_version.version_label,
            severity=initial_version.severity,
            evaluation_mode=initial_version.evaluation_mode,
            rule_definition=initial_version.rule_definition,
            change_summary=initial_version.change_summary,
            rationale=initial_version.rationale,
            content_hash=initial_version.content_hash,
            is_published=True,
        )
        session.add(version)
        await session.flush()

        policy.current_version_id = version.id
        await session.flush()
        await session.refresh(policy)
        await session.refresh(policy, attribute_names=["current_version"])
        return policy

    @staticmethod
    async def get_by_id(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        policy_id: UUID,
        for_update: bool = False,
    ) -> Policy | None:
        stmt = (
            select(Policy)
            .options(selectinload(Policy.current_version))
            .where(
                Policy.workspace_id == workspace_id,
                Policy.id == policy_id,
            )
        )
        if for_update:
            stmt = stmt.with_for_update()
        return (await session.execute(stmt)).scalar_one_or_none()

    @staticmethod
    async def list(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        limit: int,
        offset: int,
        search: str | None = None,
        status: str | None = None,
        category: str | None = None,
    ) -> tuple[list[Policy], int]:
        stmt = (
            select(Policy)
            .options(selectinload(Policy.current_version))
            .where(Policy.workspace_id == workspace_id)
        )

        if status is not None:
            stmt = stmt.where(Policy.status == status)
        if category is not None and category.strip():
            stmt = stmt.where(Policy.category == category.strip())
        if search is not None and search.strip():
            pattern = f"%{escape_like(search.strip())}%"
            stmt = stmt.where(
                or_(
                    Policy.name.ilike(pattern, escape="\\"),
                    Policy.policy_key.ilike(pattern, escape="\\"),
                    Policy.description.ilike(pattern, escape="\\"),
                )
            )

        stmt = stmt.order_by(Policy.created_at.desc(), Policy.id.desc())
        return await execute_paginated(session, stmt, limit=limit, offset=offset)

    @staticmethod
    async def publish_version(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        policy: Policy,
        values: PolicyVersionCreateData,
    ) -> PolicyVersion:
        """Append a new immutable PolicyVersion under row lock on the parent Policy."""
        max_ver_stmt = select(func.coalesce(func.max(PolicyVersion.version_number), 0)).where(
            PolicyVersion.workspace_id == workspace_id,
            PolicyVersion.policy_id == policy.id,
        )
        current_max = int((await session.execute(max_ver_stmt)).scalar_one())
        next_version = current_max + 1

        new_version = PolicyVersion(
            workspace_id=workspace_id,
            policy_id=policy.id,
            version_number=next_version,
            version_label=values.version_label,
            severity=values.severity,
            evaluation_mode=values.evaluation_mode,
            rule_definition=values.rule_definition,
            change_summary=values.change_summary,
            rationale=values.rationale,
            content_hash=values.content_hash,
            is_published=True,
        )
        session.add(new_version)
        await session.flush()

        policy.current_version_id = new_version.id
        await session.flush()
        await session.refresh(new_version)
        return new_version

    @staticmethod
    async def list_versions(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        policy_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[PolicyVersion], int]:
        stmt = (
            select(PolicyVersion)
            .where(
                PolicyVersion.workspace_id == workspace_id,
                PolicyVersion.policy_id == policy_id,
            )
            .order_by(PolicyVersion.version_number.desc(), PolicyVersion.id.desc())
        )
        return await execute_paginated(session, stmt, limit=limit, offset=offset)
