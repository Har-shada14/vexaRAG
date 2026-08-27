"""RBAC models for department-wise data segregation and access control."""
from datetime import datetime, timezone
import uuid
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, String, Enum, JSON
from .db import Base  # Use same Base as all other models


def _new_id() -> str:
    return uuid.uuid4().hex


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Department(Base):
    """Departments for data segregation (standard + custom)."""
    __tablename__ = "departments"

    id = Column(String, primary_key=True, default=_new_id)
    name = Column(String(255), nullable=False, index=True)
    type = Column(String(20), nullable=False, default='STANDARD')  # STANDARD or CUSTOM
    description = Column(String(1000), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    is_default = Column(Boolean, nullable=False, default=False)  # For standard depts
    created_by = Column(String, nullable=True)  # user_id who created (NULL for standard)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        Index("ix_departments_name", "name"),
        Index("ix_departments_type", "type"),
    )


class UserDepartmentAccess(Base):
    """User-to-department mappings (allows multi-department users)."""
    __tablename__ = "user_department_access"

    id = Column(String, primary_key=True, default=_new_id)
    user_id = Column(String, nullable=False, index=True)  # From auth service
    department_id = Column(String, ForeignKey("departments.id"), nullable=False)
    role = Column(String(50), nullable=False, default='member')  # member, viewer, manager, admin
    is_primary = Column(Boolean, nullable=False, default=False)  # Primary dept for this user
    assigned_by = Column(String, nullable=True)  # user_id who assigned
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        Index("ix_user_dept_user", "user_id"),
        Index("ix_user_dept_dept", "department_id"),
        Index("ix_user_dept_composite", "user_id", "department_id"),
    )


class RBACRule(Base):
    """RBAC rules for permission management."""
    __tablename__ = "rbac_rules"

    id = Column(String, primary_key=True, default=_new_id)
    role = Column(String(50), nullable=False, index=True)  # manager, viewer, admin, etc
    resource = Column(String(50), nullable=False)  # meetings, knowledge_graph, notes, email, etc
    action = Column(String(50), nullable=False)  # view, edit, delete, export
    department_id = Column(String, ForeignKey("departments.id"), nullable=True)  # NULL = applies to all
    allow = Column(Boolean, nullable=False, default=True)  # Allow or deny
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        Index("ix_rbac_role", "role"),
        Index("ix_rbac_resource", "resource"),
        Index("ix_rbac_composite", "role", "resource", "action"),
    )


class AuditLog(Base):
    """Audit log for access tracking and compliance."""
    __tablename__ = "audit_logs"

    id = Column(String, primary_key=True, default=_new_id)
    user_id = Column(String, nullable=False, index=True)
    department_id = Column(String, nullable=True, index=True)
    resource = Column(String(100), nullable=False)  # meetings, knowledge_graph, etc
    action = Column(String(50), nullable=False)  # view, edit, delete, etc
    result = Column(String(20), nullable=False)  # allow, deny
    reason = Column(String(500), nullable=True)  # Why was it denied
    context = Column(JSON, nullable=True)  # Additional context (renamed from metadata to avoid SQLAlchemy reserved word)
    timestamp = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)

    __table_args__ = (
        Index("ix_audit_user", "user_id"),
        Index("ix_audit_dept", "department_id"),
        Index("ix_audit_timestamp", "timestamp"),
    )
