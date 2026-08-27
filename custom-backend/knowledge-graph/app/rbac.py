"""RBAC middleware and utilities for department-wise access control."""
import json
from typing import Optional, List
from sqlalchemy import select
from sqlalchemy.orm import Session
from .rbac_models import UserDepartmentAccess, RBACRule, AuditLog, Department
from datetime import datetime, timezone


class RBACContext:
    """Context for current user's RBAC state."""
    def __init__(
        self,
        user_id: str,
        selected_department_id: str,
        role: str,
        primary_department_id: Optional[str] = None
    ):
        self.user_id = user_id
        self.selected_department_id = selected_department_id
        self.role = role
        self.primary_department_id = primary_department_id or selected_department_id


class RBACManager:
    """Manage RBAC checks and audit logging."""

    def __init__(self, db: Session):
        self.db = db

    def get_user_departments(self, user_id: str) -> List[str]:
        """Get all departments user has access to."""
        result = self.db.execute(
            select(UserDepartmentAccess.department_id)
            .where(UserDepartmentAccess.user_id == user_id)
        )
        return [row[0] for row in result]

    def get_primary_department(self, user_id: str) -> Optional[str]:
        """Get user's primary department."""
        result = self.db.execute(
            select(UserDepartmentAccess.department_id)
            .where(
                (UserDepartmentAccess.user_id == user_id)
                & (UserDepartmentAccess.is_primary == True)
            )
        )
        row = result.first()
        return row[0] if row else None

    def get_user_role_in_department(self, user_id: str, department_id: str) -> Optional[str]:
        """Get user's role in a specific department."""
        result = self.db.execute(
            select(UserDepartmentAccess.role)
            .where(
                (UserDepartmentAccess.user_id == user_id)
                & (UserDepartmentAccess.department_id == department_id)
            )
        )
        row = result.first()
        return row[0] if row else None

    def check_permission(
        self,
        role: str,
        resource: str,
        action: str,
        department_id: Optional[str] = None
    ) -> bool:
        """Check if role has permission for resource action."""
        result = self.db.execute(
            select(RBACRule.allow)
            .where(
                (RBACRule.role == role)
                & (RBACRule.resource == resource)
                & (RBACRule.action == action)
                & ((RBACRule.department_id == department_id) | (RBACRule.department_id == None))
            )
        )
        row = result.first()
        return row[0] if row else False

    def check_access(
        self,
        user_id: str,
        department_id: str,
        resource: str,
        action: str
    ) -> bool:
        """
        Comprehensive access check:
        1. User must have access to department
        2. User's role must have permission for resource action
        """
        # Check if user has access to this department
        role = self.get_user_role_in_department(user_id, department_id)
        if not role:
            self._audit_log(user_id, department_id, resource, action, "deny", "No access to department")
            return False

        # Check if role has permission
        allowed = self.check_permission(role, resource, action, department_id)
        if not allowed:
            self._audit_log(user_id, department_id, resource, action, "deny", f"Role '{role}' not allowed")
            return False

        self._audit_log(user_id, department_id, resource, action, "allow")
        return True

    def _audit_log(
        self,
        user_id: str,
        department_id: Optional[str],
        resource: str,
        action: str,
        result: str,
        reason: Optional[str] = None
    ):
        """Log access attempt."""
        log = AuditLog(
            user_id=user_id,
            department_id=department_id,
            resource=resource,
            action=action,
            result=result,
            reason=reason,
            context={},
            timestamp=datetime.now(timezone.utc)
        )
        self.db.add(log)
        self.db.commit()


def seed_standard_departments(db: Session):
    """Seed standard departments (run on startup)."""
    standard_depts = [
        {"name": "HR", "description": "Human Resources"},
        {"name": "Finance", "description": "Finance and Accounting"},
        {"name": "Developer", "description": "Software Development"},
        {"name": "Sales", "description": "Sales Team"},
        {"name": "Marketing", "description": "Marketing and Communications"},
        {"name": "Operations", "description": "Operations"},
        {"name": "Legal", "description": "Legal"},
        {"name": "Support", "description": "Support and Customer Success"},
        {"name": "Management", "description": "Management and Executive"},
    ]

    # Check if standard departments already exist
    existing = db.execute(
        select(Department).where(Department.type == 'STANDARD')
    ).first()

    if existing:
        return  # Already seeded

    for dept_data in standard_depts:
        dept = Department(
            name=dept_data["name"],
            type="STANDARD",
            description=dept_data["description"],
            is_default=True,
            is_active=True,
            created_at=datetime.now(timezone.utc)
        )
        db.add(dept)

    db.commit()


def seed_default_rbac_rules(db: Session):
    """Seed default RBAC rules (run on startup)."""
    rules = [
        # Manager role
        {"role": "manager", "resource": "meetings", "action": "view", "allow": True},
        {"role": "manager", "resource": "meetings", "action": "edit", "allow": True},
        {"role": "manager", "resource": "knowledge_graph", "action": "view", "allow": True},
        {"role": "manager", "resource": "notes", "action": "view", "allow": True},
        {"role": "manager", "resource": "notes", "action": "edit", "allow": True},
        {"role": "manager", "resource": "email_status", "action": "view", "allow": True},

        # Viewer role (read-only)
        {"role": "viewer", "resource": "meetings", "action": "view", "allow": True},
        {"role": "viewer", "resource": "knowledge_graph", "action": "view", "allow": True},
        {"role": "viewer", "resource": "notes", "action": "view", "allow": True},
        {"role": "viewer", "resource": "email_status", "action": "view", "allow": True},

        # Member role (default for new users)
        {"role": "member", "resource": "meetings", "action": "view", "allow": True},
        {"role": "member", "resource": "knowledge_graph", "action": "view", "allow": True},
        {"role": "member", "resource": "notes", "action": "view", "allow": True},

        # Admin role (all access)
        {"role": "admin", "resource": "*", "action": "*", "allow": True},
    ]

    # Check if rules already exist
    existing = db.execute(
        select(RBACRule).limit(1)
    ).first()

    if existing:
        return  # Already seeded

    for rule_data in rules:
        rule = RBACRule(
            role=rule_data["role"],
            resource=rule_data["resource"],
            action=rule_data["action"],
            allow=rule_data["allow"],
            created_at=datetime.now(timezone.utc)
        )
        db.add(rule)

    db.commit()
