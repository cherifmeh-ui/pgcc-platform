"""PostgreSQL enforcement for immutable TPRM snapshots, access reviews and submitted assessments."""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.asset import Asset
from app.models.supplier import (
    Supplier, SupplierAccessRequest, SupplierAccessReview, SupplierAssetLink,
    SupplierRiskSnapshot, SupplierAssessment,
)
from app.models.user import User

DATABASE_URL = os.getenv("PGCC_INTEGRATION_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="PGCC_INTEGRATION_DATABASE_URL not configured; requires migrated PostgreSQL",
)


@pytest.mark.asyncio
async def test_supplier_risk_snapshots_reject_update_and_delete():
    engine = create_async_engine(DATABASE_URL, pool_size=2, max_overflow=0)
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            sessions = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            marker = uuid4()
            actor = User(
                email=f"supplier-snapshot-{marker.hex}@example.invalid",
                full_name="Supplier snapshot immutability test",
                role="admin",
                password_hash="not-used",
                is_active=True,
            )
            snapshot_month = date(2500 + marker.int % 7000, marker.int % 12 + 1, 1)
            try:
                async with sessions() as session:
                    session.add(actor)
                    await session.flush()
                    snapshot = SupplierRiskSnapshot(
                        snapshot_month=snapshot_month,
                        indicators={"suppliers": {"total_active": 1}},
                        captured_by_id=actor.id,
                    )
                    session.add(snapshot)
                    await session.flush()
                    snapshot_id = snapshot.id

                    with pytest.raises(DBAPIError):
                        async with session.begin_nested():
                            await session.execute(
                                update(SupplierRiskSnapshot)
                                .where(SupplierRiskSnapshot.id == snapshot_id)
                                .values(indicators={"tampered": True})
                            )

                    with pytest.raises(DBAPIError):
                        async with session.begin_nested():
                            await session.execute(
                                delete(SupplierRiskSnapshot).where(
                                    SupplierRiskSnapshot.id == snapshot_id
                                )
                            )

                    persisted = await session.scalar(
                        select(SupplierRiskSnapshot).where(
                            SupplierRiskSnapshot.id == snapshot_id
                        )
                    )
                    assert persisted is not None
                    assert persisted.indicators == {"suppliers": {"total_active": 1}}
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()



@pytest.mark.asyncio
async def test_supplier_access_reviews_reject_update_and_delete():
    engine = create_async_engine(DATABASE_URL, pool_size=2, max_overflow=0)
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            sessions = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            marker = uuid4()
            actor_id = uuid4()
            actor = User(
                id=actor_id,
                email=f"supplier-review-{marker.hex}@example.invalid",
                full_name="Supplier access review immutability test",
                role="admin",
                password_hash="not-used",
                is_active=True,
            )
            supplier = Supplier(
                code=f"SRV-{marker.hex[:12]}",
                legal_name=f"Supplier review test {marker.hex[:8]}",
                status="Approuvé",
                criticality="Moyenne",
                dependency_level="Moyenne",
            )
            asset = Asset(
                reference=f"SRV-{marker.hex[:12]}",
                name="Supplier review test asset",
                asset_type="hardware",
                lifecycle_status="Actif",
            )
            today = date.today()
            now = datetime.now(timezone.utc)
            try:
                async with sessions() as session:
                    session.add_all([actor, supplier, asset])
                    await session.flush()
                    link = SupplierAssetLink(
                        supplier_id=supplier.id,
                        asset_id=asset.id,
                        relationship_type="Maintient",
                        access_level="Standard",
                        data_access=False,
                        status="Actif",
                        created_by_id=actor_id,
                    )
                    session.add(link)
                    await session.flush()
                    access = SupplierAccessRequest(
                        supplier_id=supplier.id,
                        supplier_asset_link_id=link.id,
                        asset_id=asset.id,
                        access_level="Standard",
                        data_access=False,
                        justification="Autorisation de maintenance de test",
                        scope="Intervention contrôlée sur le serveur",
                        start_date=today,
                        end_date=today + timedelta(days=30),
                        review_due_at=today + timedelta(days=15),
                        status="Approuvé",
                        requested_by_id=actor_id,
                        decided_by_id=actor_id,
                        decided_at=now,
                    )
                    session.add(access)
                    await session.flush()
                    review = SupplierAccessReview(
                        access_request_id=access.id,
                        reviewed_by_id=actor_id,
                        outcome="Maintenue",
                        comment="Revue périodique conforme",
                        previous_access_level="Standard",
                        previous_data_access=False,
                        resulting_access_level="Standard",
                        resulting_data_access=False,
                        next_review_at=today + timedelta(days=10),
                    )
                    session.add(review)
                    await session.flush()
                    review_id = review.id

                    with pytest.raises(DBAPIError):
                        async with session.begin_nested():
                            await session.execute(
                                update(SupplierAccessReview)
                                .where(SupplierAccessReview.id == review_id)
                                .values(comment="Revue altérée")
                            )

                    with pytest.raises(DBAPIError):
                        async with session.begin_nested():
                            await session.execute(
                                delete(SupplierAccessReview).where(
                                    SupplierAccessReview.id == review_id
                                )
                            )

                    persisted = await session.scalar(
                        select(SupplierAccessReview).where(
                            SupplierAccessReview.id == review_id
                        )
                    )
                    assert persisted is not None
                    assert persisted.comment == "Revue périodique conforme"
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()



@pytest.mark.asyncio
async def test_supplier_assessment_content_freezes_after_submission_but_allows_validation():
    engine = create_async_engine(DATABASE_URL, pool_size=2, max_overflow=0)
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            sessions = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            marker = uuid4()
            evaluator_id, validator_id = uuid4(), uuid4()
            evaluator = User(
                id=evaluator_id,
                email=f"supplier-assessment-evaluator-{marker.hex}@example.invalid",
                full_name="Supplier assessment evaluator",
                role="admin",
                password_hash="not-used",
                is_active=True,
            )
            validator = User(
                id=validator_id,
                email=f"supplier-assessment-validator-{marker.hex}@example.invalid",
                full_name="Supplier assessment validator",
                role="admin",
                password_hash="not-used",
                is_active=True,
            )
            supplier = Supplier(
                code=f"SA-{marker.hex[:12]}",
                legal_name=f"Supplier assessment test {marker.hex[:8]}",
                status="Approuvé",
                criticality="Moyenne",
                dependency_level="Moyenne",
            )
            today = date.today()
            now = datetime.now(timezone.utc)
            try:
                async with sessions() as session:
                    session.add_all([evaluator, validator, supplier])
                    await session.flush()
                    assessment = SupplierAssessment(
                        supplier_id=supplier.id,
                        assessment_type="Initiale",
                        scope="Périmètre de test",
                        questionnaire_version="CTF-TPRM-1.0",
                        questionnaire_snapshot=[{
                            "id": "access", "label": "Gestion des accès",
                            "weight": 1, "max_score": 5, "required": True,
                        }],
                        answers=[{"question_id": "access", "score": 3}],
                        status="À valider",
                        score=60,
                        risk_level="Moyen",
                        assessed_by_id=evaluator_id,
                        submitted_at=now,
                        next_review_at=today + timedelta(days=30),
                    )
                    session.add(assessment)
                    await session.flush()
                    assessment_id = assessment.id

                    with pytest.raises(DBAPIError):
                        async with session.begin_nested():
                            await session.execute(
                                update(SupplierAssessment)
                                .where(SupplierAssessment.id == assessment_id)
                                .values(answers=[{"question_id": "access", "score": 5}])
                            )

                    with pytest.raises(DBAPIError):
                        async with session.begin_nested():
                            await session.execute(
                                delete(SupplierAssessment).where(
                                    SupplierAssessment.id == assessment_id
                                )
                            )

                    # The legitimate maker-checker validation transition remains allowed.
                    await session.execute(
                        update(SupplierAssessment)
                        .where(SupplierAssessment.id == assessment_id)
                        .values(
                            status="Validée",
                            decision="Approuvé",
                            validated_by_id=validator_id,
                            validated_at=now,
                            next_review_at=today + timedelta(days=60),
                        )
                    )

                    with pytest.raises(DBAPIError):
                        async with session.begin_nested():
                            await session.execute(
                                update(SupplierAssessment)
                                .where(SupplierAssessment.id == assessment_id)
                                .values(decision="Refusé")
                            )

                    with pytest.raises(DBAPIError):
                        async with session.begin_nested():
                            await session.execute(
                                delete(SupplierAssessment).where(
                                    SupplierAssessment.id == assessment_id
                                )
                            )

                    persisted = (
                        await session.execute(
                            select(
                                SupplierAssessment.status,
                                SupplierAssessment.answers,
                                SupplierAssessment.decision,
                            ).where(SupplierAssessment.id == assessment_id)
                        )
                    ).one()
                    assert persisted.status == "Validée"
                    assert persisted.answers == [{"question_id": "access", "score": 3}]
                    assert persisted.decision == "Approuvé"

                    high_risk = SupplierAssessment(
                        supplier_id=supplier.id,
                        assessment_type="Périodique",
                        scope="Périmètre critique",
                        questionnaire_version="CTF-TPRM-1.0",
                        questionnaire_snapshot=[{"id": "access", "weight": 1, "max_score": 5, "required": True}],
                        answers=[{"question_id": "access", "score": 1}],
                        status="À valider",
                        score=95,
                        risk_level="Critique",
                        assessed_by_id=evaluator_id,
                        submitted_at=now,
                    )
                    self_validation = SupplierAssessment(
                        supplier_id=supplier.id,
                        assessment_type="Périodique",
                        scope="Périmètre maker-checker",
                        questionnaire_version="CTF-TPRM-1.0",
                        questionnaire_snapshot=[{"id": "access", "weight": 1, "max_score": 5, "required": True}],
                        answers=[{"question_id": "access", "score": 3}],
                        status="À valider",
                        score=60,
                        risk_level="Moyen",
                        assessed_by_id=evaluator_id,
                        submitted_at=now,
                    )
                    session.add_all([high_risk, self_validation])
                    await session.flush()

                    with pytest.raises(DBAPIError):
                        async with session.begin_nested():
                            await session.execute(
                                update(SupplierAssessment)
                                .where(SupplierAssessment.id == high_risk.id)
                                .values(
                                    status="Validée", decision="Approuvé",
                                    validated_by_id=validator_id, validated_at=now,
                                )
                            )

                    with pytest.raises(DBAPIError):
                        async with session.begin_nested():
                            await session.execute(
                                update(SupplierAssessment)
                                .where(SupplierAssessment.id == self_validation.id)
                                .values(
                                    status="Validée", decision="Approuvé",
                                    validated_by_id=evaluator_id, validated_at=now,
                                )
                            )
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()
