"""Test RBAC system initialization - department seeding and rules."""
import pytest
from sqlalchemy.orm import Session
from app.db import SessionLocal, Base, engine
from app.rbac import seed_standard_departments, seed_default_rbac_rules
# Import models to register them with Base
from app.rbac_models import Department, RBACRule  # noqa: F401
from app import models  # noqa: F401 - ensure all models are registered


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    """Ensure RBAC tables exist."""
    # Create all RBAC tables (safe - existing tables are skipped)
    try:
        Base.metadata.create_all(bind=engine)
    except Exception as e:
        # Tables might already exist - that's OK
        print(f"Database setup note: {e}")

    yield


def get_db():
    """Get database session for testing."""
    return SessionLocal()


def test_seed_standard_departments():
    """Test seeding standard departments."""
    db = get_db()
    try:
        # Seed departments
        seed_standard_departments(db)

        # Verify they were created
        departments = db.query(Department).filter(
            Department.type == "STANDARD"
        ).all()

        assert len(departments) >= 8, f"Expected at least 8 standard departments, got {len(departments)}"

        # Check specific departments exist
        dept_names = {d.name for d in departments}
        expected = {"HR", "Finance", "Developer", "Sales", "Marketing", "Operations"}
        assert expected.issubset(dept_names), f"Missing departments. Have: {dept_names}"

        # Verify they're marked as standard
        for dept in departments:
            assert dept.type == "STANDARD"
            assert dept.is_default == True
            assert dept.is_active == True

        print(f"✓ Seeded {len(departments)} standard departments")
        print(f"  Departments: {', '.join(sorted(dept_names))}")

    finally:
        db.close()


def test_seed_rbac_rules():
    """Test seeding RBAC rules."""
    db = get_db()
    try:
        # Seed rules
        seed_default_rbac_rules(db)

        # Verify rules were created
        rules = db.query(RBACRule).all()
        assert len(rules) > 0, "No RBAC rules were seeded"

        # Check specific roles have rules
        roles = {r.role for r in rules}
        expected_roles = {"manager", "viewer", "member", "admin"}
        assert expected_roles.issubset(roles), f"Missing roles. Have: {roles}"

        # Verify manager can view meetings
        manager_rules = db.query(RBACRule).filter(
            RBACRule.role == "manager",
            RBACRule.resource == "meetings",
            RBACRule.action == "view"
        ).all()
        assert len(manager_rules) > 0, "Manager should be able to view meetings"
        assert manager_rules[0].allow == True

        # Verify viewer can only view (not edit)
        viewer_edit_rules = db.query(RBACRule).filter(
            RBACRule.role == "viewer",
            RBACRule.resource == "meetings",
            RBACRule.action == "edit"
        ).all()
        assert len(viewer_edit_rules) == 0, "Viewer should NOT be able to edit meetings"

        print(f"✓ Seeded {len(rules)} RBAC rules")
        print(f"  Roles: {', '.join(sorted(roles))}")

    finally:
        db.close()


def test_seed_idempotent():
    """Test that seeding is idempotent (can run multiple times)."""
    db = get_db()
    try:
        # Seed once
        seed_standard_departments(db)
        count1 = db.query(Department).filter(Department.type == "STANDARD").count()

        # Seed again
        seed_standard_departments(db)
        count2 = db.query(Department).filter(Department.type == "STANDARD").count()

        # Should be same count (idempotent)
        assert count1 == count2, f"Seeding not idempotent: {count1} vs {count2}"

        print(f"✓ Seeding is idempotent ({count1} departments)")

    finally:
        db.close()


if __name__ == "__main__":
    print("Running RBAC Seeding Tests...\n")

    test_seed_standard_departments()
    test_seed_rbac_rules()
    test_seed_idempotent()

    print("\n✓ All RBAC seeding tests passed!")
