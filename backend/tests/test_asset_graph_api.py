from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest

from app.api.v1.endpoints.assets import get_asset_dependency_graph


A = UUID("00000000-0000-0000-0000-000000000001")
B = UUID("00000000-0000-0000-0000-000000000002")


@pytest.mark.asyncio
async def test_graph_returns_active_assets_and_relationships():
    db = AsyncMock()
    asset_result = MagicMock()
    asset_result.scalars.return_value.all.return_value = [
        MagicMock(id=A, reference="AST-001", name="Serveur", asset_type="hardware", criticality="Critique", direction="DI"),
        MagicMock(id=B, reference="AST-002", name="Application", asset_type="application", criticality="Élevée", direction="DI"),
    ]
    relation_result = MagicMock()
    relation_result.scalars.return_value.all.return_value = [
        MagicMock(id=UUID("00000000-0000-0000-0000-000000000004"), source_asset_id=B, target_asset_id=A, relationship_type="depends_on", description="Application hébergée"),
    ]
    db.execute.side_effect = [asset_result, relation_result]

    result = await get_asset_dependency_graph(db=db, current_user=MagicMock(role="admin"))

    assert result["node_count"] == 2
    assert result["edge_count"] == 1
    assert {node["id"] for node in result["nodes"]} == {A, B}
    assert result["edges"][0]["source"] == B
    assert result["edges"][0]["target"] == A
    assert db.execute.await_count == 2
    asset_statement = str(db.execute.await_args_list[0].args[0]).lower()
    assert "assets.reference" in asset_statement
    assert "assets.lifecycle_status" in asset_statement
    assert "assets.serial_number" not in asset_statement
    assert "assets.description" not in asset_statement

    relation_statement = str(db.execute.await_args_list[1].args[0]).lower()
    assert "asset_relationships.relationship_type" in relation_statement
    assert "asset_relationships.source_asset_id in (select" in relation_statement
    assert "asset_relationships.created_at" not in relation_statement
    assert "asset_relationships.description" in relation_statement
    assert "asset_relationships.target_asset_id in (select" in relation_statement
    assert "assets.retired_at is null" in relation_statement


@pytest.mark.asyncio
async def test_graph_returns_empty_graph_when_inventory_empty():
    db = AsyncMock()
    asset_result = MagicMock()
    asset_result.scalars.return_value.all.return_value = []
    relation_result = MagicMock()
    relation_result.scalars.return_value.all.return_value = []
    db.execute.side_effect = [asset_result, relation_result]

    result = await get_asset_dependency_graph(db=db, current_user=MagicMock(role="admin"))

    assert result == {"nodes": [], "edges": [], "node_count": 0, "edge_count": 0}


@pytest.mark.asyncio
async def test_impact_rejects_retired_source_before_loading_dependency_graph():
    from fastapi import HTTPException
    from app.api.v1.endpoints.assets import get_asset_impact

    retired = MagicMock(
        id=A, reference="AST-RETIRED", name="Actif retiré",
        lifecycle_status="Retiré", retired_at=None,
    )
    source_result = MagicMock()
    source_result.scalar_one_or_none.return_value = retired
    db = AsyncMock()
    db.execute.return_value = source_result

    with pytest.raises(HTTPException) as exc:
        await get_asset_impact(
            asset_id=A, db=db, current_user=MagicMock(role="viewer"),
        )

    assert exc.value.status_code == 404
    db.execute.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["viewer", "executive"])
async def test_impact_excludes_retired_assets_from_dependency_edges(role):
    from app.api.v1.endpoints.assets import get_asset_impact

    source = MagicMock(
        id=A, reference="AST-ACTIVE", name="Actif source",
        lifecycle_status="Actif", retired_at=None,
    )
    source_result = MagicMock()
    source_result.scalar_one_or_none.return_value = source
    relation_result = MagicMock()
    relation_result.all.return_value = []
    source_risk_id = UUID("00000000-0000-0000-0000-000000000099")
    risk_result = MagicMock()
    risk_result.all.return_value = [
        (A, source_risk_id, "RISK-SOURCE-001", "Source-only risk", 20, "Ouvert"),
    ]
    db = AsyncMock()
    db.execute.side_effect = [source_result, relation_result, risk_result]

    result = await get_asset_impact(
        asset_id=A, db=db, current_user=MagicMock(role=role),
    )

    assert result["source"]["id"] == A
    assert result["impacted_assets"] == []
    assert result["total_impacted"] == 0
    if role == "viewer":
        # Viewer cannot read the global risk register, so impact synthesis
        # must not reveal linked risk identifiers or severity.
        assert result["source"]["linked_risks"] == []
        assert result["risk_summary"]["total"] == 0
        assert result["risk_summary"]["unacceptable"] == 0
        assert db.execute.await_count == 2
    else:
        assert result["source"]["linked_risks"] == [{
            "id": source_risk_id,
            "ref": "RISK-SOURCE-001",
            "title": "Source-only risk",
            "risk_level": 20,
            "status": "Ouvert",
        }]
        assert result["risk_summary"]["total"] == 1
        assert result["risk_summary"]["unacceptable"] == 1
        assert db.execute.await_count == 3
    assert result["supplier_access_available"] is False

    relation_sql = str(db.execute.await_args_list[1].args[0]).lower()
    assert "asset_relationships.relationship_type =" in relation_sql
    assert "depends_on" in str(db.execute.await_args_list[1].args[0].compile().params.values())
    assert relation_sql.count("retired_at is null") == 2
    bound_values = str(db.execute.await_args_list[1].args[0].compile().params.values())
    assert "Retiré" in bound_values
    assert "Décommissionné" in bound_values

@pytest.mark.asyncio
async def test_auditor_impact_includes_supplier_sections_only_after_permission_check():
    from app.api.v1.endpoints.assets import get_asset_impact

    source = MagicMock(
        id=A, reference="AST-AUDIT", name="Actif audité",
        lifecycle_status="Actif", retired_at=None,
    )
    source_result = MagicMock()
    source_result.scalar_one_or_none.return_value = source
    relation_result = MagicMock()
    relation_result.all.return_value = []
    supplier_links_result = MagicMock()
    supplier_links_result.all.return_value = []
    authorizations_result = MagicMock()
    authorizations_result.all.return_value = []
    risks_result = MagicMock()
    risks_result.all.return_value = []
    db = AsyncMock()
    db.execute.side_effect = [
        source_result,
        relation_result,
        supplier_links_result,
        authorizations_result,
        risks_result,
    ]

    result = await get_asset_impact(
        asset_id=A,
        db=db,
        current_user=MagicMock(role="auditor"),
    )

    assert result["supplier_access_available"] is True
    assert result["supplier_summary"] == {
        "total_suppliers": 0,
        "active_relationships": 0,
        "declared_privileged_relationships": 0,
        "declared_data_access_relationships": 0,
        "active_authorizations": 0,
        "authorized_privileged_access": 0,
        "authorized_data_access": 0,
    }
    assert db.execute.await_count == 5
    supplier_query = str(db.execute.await_args_list[2].args[0]).lower()
    authorization_query = str(db.execute.await_args_list[3].args[0]).lower()
    assert "supplier_asset_links" in supplier_query
    assert "supplier_access_requests" in authorization_query

