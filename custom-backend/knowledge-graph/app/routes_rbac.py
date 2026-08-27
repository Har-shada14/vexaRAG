"""RBAC-aware API routes for knowledge graph with department segregation."""
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional, List
from .db import get_db
from .rbac import RBACManager, RBACContext
from .semantica_client import SemanticaClient
from .rbac_models import Department
from .jwt_utils import verify_token, extract_token_from_header
from sqlalchemy import select


router = APIRouter(prefix="/api/knowledge-graph", tags=["knowledge-graph"])


def get_rbac_context(
    authorization: Optional[str] = Header(None),
    department_id: Optional[str] = Query(None),
    db: Session = Depends(get_db)
) -> RBACContext:
    """Extract RBAC context from JWT token and optionally override department_id."""
    # Extract and validate token
    token = extract_token_from_header(authorization)
    token_data = verify_token(token)

    # Use provided department_id if given, otherwise use from token
    selected_dept = department_id or token_data.department_id

    # Create RBAC context from token
    rbac_context = RBACContext(
        user_id=token_data.user_id,
        selected_department_id=selected_dept,
        role=token_data.role,
        primary_department_id=token_data.department_id
    )

    return rbac_context


@router.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "ok", "service": "knowledge-graph"}


@router.get("/departments")
async def list_departments(db: Session = Depends(get_db)):
    """
    List all departments (standard + custom).
    PUBLIC - no RBAC check needed
    """
    result = db.execute(
        select(Department)
        .where(Department.is_active == True)
        .order_by(Department.type.desc(), Department.name)
    )
    departments = result.scalars().all()

    return {
        "departments": [
            {
                "id": dept.id,
                "name": dept.name,
                "type": dept.type,
                "description": dept.description
            }
            for dept in departments
        ]
    }


@router.post("/departments")
async def create_custom_department(
    name: str = Query(...),
    description: Optional[str] = Query(None),
    rbac_context: RBACContext = Depends(get_rbac_context),
    db: Session = Depends(get_db)
):
    """
    Create a custom department.
    REQUIRES: admin or manager role
    """
    rbac = RBACManager(db)

    # Check permission
    if not rbac.check_access(
        rbac_context.user_id,
        rbac_context.selected_department_id,
        "departments",
        "create"
    ):
        raise HTTPException(status_code=403, detail="Permission denied")

    # Create department
    dept = Department(
        name=name,
        type="CUSTOM",
        description=description,
        is_active=True,
        created_by=rbac_context.user_id
    )
    db.add(dept)
    db.commit()
    db.refresh(dept)

    return {
        "id": dept.id,
        "name": dept.name,
        "type": dept.type,
        "description": dept.description
    }


@router.get("/")
async def get_knowledge_graph(
    rbac_context: RBACContext = Depends(get_rbac_context),
    db: Session = Depends(get_db)
):
    """
    Get knowledge graph for selected department.
    RBAC FILTERED: Only entities from accessible meetings
    """
    rbac = RBACManager(db)

    # Check permission
    if not rbac.check_access(
        rbac_context.user_id,
        rbac_context.selected_department_id,
        "knowledge_graph",
        "view"
    ):
        raise HTTPException(status_code=403, detail="Permission denied")

    # Get Semantica graph (filtered by department)
    semantica = SemanticaClient(db)
    graph = semantica.get_graph_for_department(
        rbac_context.selected_department_id
    )

    # Export as JSON for visualization
    graph_json = semantica.export_graph_as_json(graph)
    graph_json["metadata"]["department_id"] = rbac_context.selected_department_id
    graph_json["metadata"]["department_name"] = "HR Department"  # TODO: Fetch from DB
    graph_json["metadata"]["user_id"] = rbac_context.user_id
    graph_json["metadata"]["filtered"] = True

    return graph_json


@router.get("/entities")
async def list_entities(
    meeting_id: Optional[str] = Query(None),
    rbac_context: RBACContext = Depends(get_rbac_context),
    db: Session = Depends(get_db)
):
    """
    List entities in knowledge graph.
    RBAC FILTERED: Only entities from accessible meetings
    """
    rbac = RBACManager(db)

    if not rbac.check_access(
        rbac_context.user_id,
        rbac_context.selected_department_id,
        "knowledge_graph",
        "view"
    ):
        raise HTTPException(status_code=403, detail="Permission denied")

    semantica = SemanticaClient(db)

    if meeting_id:
        graph = semantica.get_graph_for_meeting(meeting_id)
    else:
        graph = semantica.get_graph_for_department(
            rbac_context.selected_department_id
        )

    return {
        "count": len(graph.entities),
        "entities": [
            {
                "id": entity.id,
                "name": entity.name,
                "type": entity.type,
                "meeting_id": entity.meeting_id
            }
            for entity in graph.entities
        ]
    }


@router.get("/relationships")
async def list_relationships(
    meeting_id: Optional[str] = Query(None),
    rbac_context: RBACContext = Depends(get_rbac_context),
    db: Session = Depends(get_db)
):
    """
    List relationships in knowledge graph.
    RBAC FILTERED: Only relationships between accessible entities
    """
    rbac = RBACManager(db)

    if not rbac.check_access(
        rbac_context.user_id,
        rbac_context.selected_department_id,
        "knowledge_graph",
        "view"
    ):
        raise HTTPException(status_code=403, detail="Permission denied")

    semantica = SemanticaClient(db)

    if meeting_id:
        graph = semantica.get_graph_for_meeting(meeting_id)
    else:
        graph = semantica.get_graph_for_department(
            rbac_context.selected_department_id
        )

    return {
        "count": len(graph.relationships),
        "relationships": [
            {
                "id": rel.id,
                "source_entity_id": rel.source_entity_id,
                "target_entity_id": rel.target_entity_id,
                "type": rel.relationship_type
            }
            for rel in graph.relationships
        ]
    }


@router.get("/audit-log")
async def get_audit_log(
    limit: int = Query(100),
    rbac_context: RBACContext = Depends(get_rbac_context),
    db: Session = Depends(get_db)
):
    """
    Get audit log (admin only).
    Shows who accessed what, when
    """
    rbac = RBACManager(db)

    # Admin only
    if rbac_context.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")

    # TODO: Fetch audit logs
    return {
        "count": 0,
        "logs": []
    }
