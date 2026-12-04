"""User ORM model."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import UserStatus, sql_enum_values

if TYPE_CHECKING:
    from app.models.workspace import WorkspaceMembership


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Platform user account that can belong to one or more workspaces."""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        CheckConstraint(
            f"status IN ({sql_enum_values(UserStatus)})",
            name="valid_status",
        ),
        CheckConstraint("length(trim(email)) > 0", name="non_empty_email"),
        Index("ix_users_status", "status"),
    )

    email: Mapped[str] = mapped_column(String(320), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=UserStatus.ACTIVE.value,
        server_default=text(f"'{UserStatus.ACTIVE.value}'"),
    )

    memberships: Mapped[list[WorkspaceMembership]] = relationship(
        back_populates="user",
        foreign_keys="[WorkspaceMembership.user_id]",
    )
