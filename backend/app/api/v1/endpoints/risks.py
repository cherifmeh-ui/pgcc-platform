# backend/app/api/v1/endpoints/risks.py
from datetime import datetime, timezone
from typing import List
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.core.database import get_db
from app.models.risk import Risk
from app.models.risk_lifecycle import (
    RiskAssessment, RiskMethodology, RiskTreatmentDecision, RiskTreatmentActionLink,
    RiskStatusEvent, RiskAcceptance,
)
from app.models.asset import Asset, AssetRiskLink
from app.models.supplier import SupplierRiskLink
from app.models.action_item import ActionItem
from app.models.user import User
from app.schemas.risk import RiskCreate, RiskResponse, RiskUpdate
from app.schemas.risk_lifecycle import (
    RiskAssessmentCreate, RiskAssessmentResponse,
    RiskMethodologyCreate, RiskMethodologyResponse,
    RiskTreatmentDecisionCreate, RiskTreatmentDecisionResponse,
    RiskStatusTransitionCreate, RiskStatusEventResponse,
    RiskAcceptanceCreate, RiskAcceptanceResponse,
)
from app.services.risk_lifecycle import calculate_methodology_score
from app.services.security_logger import enqueue_audit_event, log_action  # log_action retained for test/integration patch compatibility
from app.services.risk_scoring import calculate_risk_level
from app.utils.rbac import role_has_permission

router = APIRouter(prefix="/risks", tags=["Risques SI"])


class RiskAssetResponse(BaseModel):
    id: UUID
    reference: str
    name: str
    asset_type: str
    criticality: str
    lifecycle_status: str
    relationship_context: str | None = None

    model_config = ConfigDict(from_attributes=True)


@router.get("/", response_model=List[RiskResponse])
async def list_risks(
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("risks", "read"),
):
    result = await db.execute(select(Risk).order_by(Risk.risk_level.desc(), Risk.created_at.desc()))
    risks = result.scalars().all()

    return [
        RiskResponse(
            id=risk.id,
            ref=risk.ref,
            title=risk.title,
            description=risk.description,
            threat=risk.threat,
            impact=risk.impact,
            likelihood=risk.likelihood,
            risk_level=risk.risk_level,
            site=risk.site,
            owner_id=risk.owner_id,
            status=risk.status,
            treatment_plan=risk.treatment_plan,
            created_at=risk.created_at.isoformat() if risk.created_at else None,
            updated_at=risk.updated_at.isoformat() if risk.updated_at else None,
        )
        for risk in risks
    ]


@router.post("/", response_model=RiskResponse, status_code=status.HTTP_201_CREATED)
async def create_risk(
    risk_data: RiskCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("risks", "create"),
):
    normalized_ref = risk_data.ref.strip().lower()
    existing = await db.execute(
        select(Risk.id).where(func.lower(func.btrim(Risk.ref)) == normalized_ref)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"La référence de risque {risk_data.ref} existe déjà.",
        )

    data = risk_data.model_dump()
    if data.get("owner_id") is not None:
        owner_result = await db.execute(select(User.id).where(User.id == data["owner_id"], User.is_active.is_(True)))
        if owner_result.scalar_one_or_none() is None:
            raise HTTPException(status_code=400, detail="Le propriétaire du risque n'existe pas ou son compte est inactif.")
    # CALCUL BACKEND DU NIVEAU DE RISQUE (source de vérité)
    data["risk_level"] = calculate_risk_level(data["impact"], data["likelihood"])

    new_risk = Risk(**data)
    db.add(new_risk)
    try:
        await db.flush()
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="CREATE",
            resource="risks",
            resource_id=new_risk.ref,
            details=f"Risque créé: {new_risk.title} (Niveau: {new_risk.risk_level})",
            request=request,
        )
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Référence de risque déjà utilisée ou contrainte d'intégrité invalide.",
        ) from exc
    except Exception:
        await db.rollback()
        raise
    await db.refresh(new_risk)

    return RiskResponse(
        id=new_risk.id,
        ref=new_risk.ref,
        title=new_risk.title,
        description=new_risk.description,
        threat=new_risk.threat,
        impact=new_risk.impact,
        likelihood=new_risk.likelihood,
        risk_level=new_risk.risk_level,
        site=new_risk.site,
        owner_id=new_risk.owner_id,
        status=new_risk.status,
        treatment_plan=new_risk.treatment_plan,
        created_at=new_risk.created_at.isoformat() if new_risk.created_at else None,
        updated_at=new_risk.updated_at.isoformat() if new_risk.updated_at else None,
    )


@router.put("/{risk_id}", response_model=RiskResponse)
async def update_risk(
    risk_id: UUID,
    risk_data: RiskUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("risks", "update"),
):
    result = await db.execute(select(Risk).where(Risk.id == risk_id).with_for_update())
    risk = result.scalar_one_or_none()

    if not risk:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Risque non trouvé.",
        )

    update_data = risk_data.model_dump(exclude_unset=True)
    if "status" in update_data:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Le statut ne peut pas être modifié par cette route. Utilisez /risks/{risk_id}/transitions pour une transition motivée ; l’acceptation formelle exige une décision de gouvernance distincte.",
        )
    status_change_reason = update_data.pop("status_change_reason", None)
    previous_status = risk.status

    # Validate the effective state, not only fields present in a partial update.
    effective_status = update_data.get("status", risk.status)
    effective_treatment_plan = update_data.get("treatment_plan", risk.treatment_plan)
    if effective_status in {"En traitement", "Traité", "Accepté"} and not (effective_treatment_plan or "").strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Un risque en traitement, traité ou accepté doit comporter un plan ou une justification documentée.",
        )

    if "owner_id" in update_data and update_data["owner_id"] is not None:
        owner_result = await db.execute(select(User.id).where(User.id == update_data["owner_id"], User.is_active.is_(True)))
        if owner_result.scalar_one_or_none() is None:
            raise HTTPException(status_code=400, detail="Le propriétaire du risque n'existe pas.")

    # RECALCULER LE NIVEAU SI IMPACT OU LIKELIHOOD CHANGENT
    if "impact" in update_data or "likelihood" in update_data:
        risk.impact = update_data.pop("impact", risk.impact)
        risk.likelihood = update_data.pop("likelihood", risk.likelihood)
        risk.risk_level = calculate_risk_level(risk.impact, risk.likelihood)

    for field, value in update_data.items():
        setattr(risk, field, value)

    if risk.status != previous_status:
        db.add(RiskStatusEvent(
            risk_id=risk.id,
            from_status=previous_status,
            to_status=risk.status,
            reason=(status_change_reason.strip() if status_change_reason else None),
            actor_id=current_user.id,
            source_kind="legacy_api",
        ))

    await enqueue_audit_event(
        db,
        user_email=current_user.email,
        action="UPDATE",
        resource="risks",
        resource_id=risk.ref,
        details=f"Risque modifié: {risk.title}",
        request=request,
    )
    await db.commit()
    await db.refresh(risk)

    return RiskResponse(
        id=risk.id,
        ref=risk.ref,
        title=risk.title,
        description=risk.description,
        threat=risk.threat,
        impact=risk.impact,
        likelihood=risk.likelihood,
        risk_level=risk.risk_level,
        site=risk.site,
        owner_id=risk.owner_id,
        status=risk.status,
        treatment_plan=risk.treatment_plan,
        created_at=risk.created_at.isoformat() if risk.created_at else None,
        updated_at=risk.updated_at.isoformat() if risk.updated_at else None,
    )


@router.get(
    "/{risk_id}/acceptances",
    response_model=List[RiskAcceptanceResponse],
)
async def list_risk_acceptance_proposals(
    risk_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("risks", "read"),
):
    exists = await db.execute(select(Risk.id).where(Risk.id == risk_id))
    if exists.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Risque introuvable.")
    result = await db.execute(
        select(RiskAcceptance)
        .where(RiskAcceptance.risk_id == risk_id)
        .order_by(RiskAcceptance.proposed_at.desc(), RiskAcceptance.id.desc())
    )
    return [
        RiskAcceptanceResponse(
            id=item.id, risk_id=item.risk_id,
            residual_assessment_id=item.residual_assessment_id,
            justification=item.justification,
            acceptance_status=item.acceptance_status,
            proposed_by_id=item.proposed_by_id,
            proposed_at=item.proposed_at.isoformat(),
            source_reference=item.source_reference,
        )
        for item in result.scalars().all()
    ]


@router.post(
    "/{risk_id}/acceptances",
    response_model=RiskAcceptanceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def propose_risk_acceptance(
    risk_id: UUID,
    payload: RiskAcceptanceCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("risks", "propose_acceptance"),
):
    """Create a request only. Approval/authority semantics are deliberately absent."""
    risk_result = await db.execute(
        select(Risk).where(Risk.id == risk_id).with_for_update()
    )
    risk = risk_result.scalar_one_or_none()
    if risk is None:
        raise HTTPException(status_code=404, detail="Risque introuvable.")

    assessment_result = await db.execute(
        select(RiskAssessment)
        .where(
            RiskAssessment.id == payload.residual_assessment_id,
            RiskAssessment.risk_id == risk_id,
            RiskAssessment.assessment_kind == "residual",
        )
        .with_for_update()
    )
    residual_assessment = assessment_result.scalar_one_or_none()
    if residual_assessment is None:
        raise HTTPException(
            status_code=422,
            detail="Une évaluation résiduelle appartenant à ce risque est obligatoire.",
        )

    item = RiskAcceptance(
        id=uuid4(),
        risk_id=risk_id,
        residual_assessment_id=residual_assessment.id,
        justification=payload.justification.strip(),
        acceptance_status="proposed",
        proposed_by_id=current_user.id,
        proposed_at=datetime.now(timezone.utc),
        source_reference=payload.source_reference.strip() if payload.source_reference else None,
    )
    db.add(item)
    try:
        await db.flush()
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="PROPOSE_ACCEPTANCE",
            resource="risks",
            resource_id=risk.ref,
            details=(
                "Demande d'acceptation du risque résiduel enregistrée en proposition ; "
                "aucune approbation ni acceptation formelle n'est créée."
            ),
            request=request,
        )
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Conflit d'intégrité lors de l'enregistrement de la demande d'acceptation.",
        ) from exc
    except Exception:
        await db.rollback()
        raise
    await db.refresh(item)
    return RiskAcceptanceResponse(
        id=item.id, risk_id=item.risk_id,
        residual_assessment_id=item.residual_assessment_id,
        justification=item.justification,
        acceptance_status=item.acceptance_status,
        proposed_by_id=item.proposed_by_id,
        proposed_at=item.proposed_at.isoformat(),
        source_reference=item.source_reference,
    )


@router.get(
    "/{risk_id}/status-history",
    response_model=List[RiskStatusEventResponse],
)
async def list_risk_status_history(
    risk_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("risks", "read"),
):
    exists = await db.execute(select(Risk.id).where(Risk.id == risk_id))
    if exists.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Risque introuvable.")
    result = await db.execute(
        select(RiskStatusEvent)
        .where(RiskStatusEvent.risk_id == risk_id)
        .order_by(RiskStatusEvent.occurred_at.desc(), RiskStatusEvent.id.desc())
    )
    return [
        RiskStatusEventResponse(
            id=item.id, risk_id=item.risk_id, from_status=item.from_status,
            to_status=item.to_status, reason=item.reason, actor_id=item.actor_id,
            source_kind=item.source_kind, occurred_at=item.occurred_at.isoformat(),
        )
        for item in result.scalars().all()
    ]


@router.post(
    "/{risk_id}/transitions",
    response_model=RiskResponse,
)
async def transition_risk_status(
    risk_id: UUID,
    payload: RiskStatusTransitionCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("risks", "update"),
):
    result = await db.execute(
        select(Risk).where(Risk.id == risk_id).with_for_update()
    )
    risk = result.scalar_one_or_none()
    if risk is None:
        raise HTTPException(status_code=404, detail="Risque introuvable.")
    if risk.status == "Accepté":
        raise HTTPException(
            status_code=409,
            detail="Le statut historique « Accepté » ne peut pas être modifié par une transition générique. Une procédure de réexamen dédiée est nécessaire.",
        )
    if payload.target_status == risk.status:
        raise HTTPException(status_code=409, detail="Le risque possède déjà ce statut.")
    if payload.target_status in {"En traitement", "Traité"} and not (risk.treatment_plan or "").strip():
        raise HTTPException(
            status_code=422,
            detail="Un plan de traitement documenté est obligatoire pour ce statut.",
        )

    previous_status = risk.status
    risk.status = payload.target_status
    db.add(RiskStatusEvent(
        risk_id=risk.id,
        from_status=previous_status,
        to_status=payload.target_status,
        reason=payload.reason.strip(),
        actor_id=current_user.id,
        source_kind="transition_api",
    ))
    try:
        await db.flush()
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="TRANSITION",
            resource="risks",
            resource_id=risk.ref,
            details=f"Transition du risque: {previous_status} → {risk.status}",
            request=request,
        )
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    await db.refresh(risk)
    return RiskResponse(
        id=risk.id, ref=risk.ref, title=risk.title, description=risk.description,
        threat=risk.threat, impact=risk.impact, likelihood=risk.likelihood,
        risk_level=risk.risk_level, site=risk.site, owner_id=risk.owner_id,
        status=risk.status, treatment_plan=risk.treatment_plan,
        created_at=risk.created_at.isoformat() if risk.created_at else None,
        updated_at=risk.updated_at.isoformat() if risk.updated_at else None,
    )


@router.delete("/{risk_id}")
async def delete_risk(
    risk_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("risks", "delete"),
):
    result = await db.execute(select(Risk).where(Risk.id == risk_id).with_for_update())
    risk = result.scalar_one_or_none()

    if not risk:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Risque non trouvé.",
        )

    risk_ref = risk.ref
    risk_title = risk.title

    # Preserve both corrective-action history and asset-risk traceability.
    action_count_result = await db.execute(
        select(func.count(ActionItem.id)).where(ActionItem.risk_id == risk.id)
    )
    if action_count_result.scalar_one() > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ce risque possède des plans d'action associés. La suppression est refusée afin de préserver la traçabilité. Utilisez une procédure d'archivage.",
        )

    asset_link_count_result = await db.execute(
        select(func.count(AssetRiskLink.id)).where(AssetRiskLink.risk_id == risk.id)
    )
    if asset_link_count_result.scalar_one() > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ce risque est associé à un ou plusieurs actifs. Supprimez explicitement les associations ou utilisez une procédure d'archivage.",
        )

    supplier_link_count_result = await db.execute(
        select(func.count(SupplierRiskLink.id)).where(SupplierRiskLink.risk_id == risk.id)
    )
    if supplier_link_count_result.scalar_one() > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ce risque est associé à un ou plusieurs fournisseurs. Supprimez explicitement les associations ou utilisez une procédure d'archivage.",
        )

    # Only after legacy blockers have been checked, protect new immutable GRC records.
    assessment_count = await db.execute(
        select(func.count(RiskAssessment.id)).where(RiskAssessment.risk_id == risk.id)
    )
    if assessment_count.scalar_one() > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ce risque possède un historique d'évaluations immuables. La suppression est refusée.",
        )

    treatment_count = await db.execute(
        select(func.count(RiskTreatmentDecision.id)).where(
            RiskTreatmentDecision.risk_id == risk.id
        )
    )
    if treatment_count.scalar_one() > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ce risque possède des propositions de traitement historisées. La suppression est refusée.",
        )

    status_event_count = await db.execute(
        select(func.count(RiskStatusEvent.id)).where(RiskStatusEvent.risk_id == risk.id)
    )
    if status_event_count.scalar_one() > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ce risque possède un historique de statuts immuable. La suppression est refusée.",
        )

    await db.delete(risk)
    await enqueue_audit_event(
        db,
        user_email=current_user.email,
        action="DELETE",
        resource="risks",
        resource_id=risk_ref,
        details=f"Risque supprimé: {risk_title}",
        request=request,
    )
    await db.commit()

    return {"message": f"Risque {risk_ref} supprimé"}


@router.get("/owners")
async def list_risk_owners(
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("risks", "read"),
):
    """Return minimal active-user data for assigning risk ownership."""
    owners_query = select(User.id, User.full_name, User.department).where(
        User.is_active.is_(True)
    )
    # Non-admin readers only need identities already used as risk owners. The full
    # active-user directory is needed solely by administrators assigning ownership.
    if (current_user.role or "").strip().lower() != "admin":
        owners_query = owners_query.join(Risk, Risk.owner_id == User.id).distinct()
    result = await db.execute(owners_query.order_by(User.full_name.asc()))
    return [
        {"id": str(user.id), "full_name": user.full_name, "department": user.department}
        for user in result.all()
    ]


@router.get("/{risk_id}/assets", response_model=List[RiskAssetResponse])
async def list_risk_assets(
    risk_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("risks", "read"),
):
    if not role_has_permission((current_user.role or "").strip().lower(), "assets", "read"):
        raise HTTPException(status_code=403, detail="Accès refusé : permission assets:read requise.")
    risk_result = await db.execute(select(Risk.id).where(Risk.id == risk_id))
    if risk_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Risque introuvable")
    result = await db.execute(
        select(Asset, AssetRiskLink.relationship_context)
        .join(AssetRiskLink, AssetRiskLink.asset_id == Asset.id)
        .where(AssetRiskLink.risk_id == risk_id)
        .order_by(Asset.name.asc())
    )
    return [
        RiskAssetResponse(
            id=asset.id, reference=asset.reference, name=asset.name,
            asset_type=asset.asset_type, criticality=asset.criticality,
            lifecycle_status=asset.lifecycle_status, relationship_context=context,
        )
        for asset, context in result.all()
    ]



@router.get("/methodologies", response_model=List[RiskMethodologyResponse])
async def list_risk_methodologies(
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("risks", "read"),
):
    result = await db.execute(
        select(RiskMethodology).order_by(
            RiskMethodology.code.asc(), RiskMethodology.version.desc()
        )
    )
    return [
        RiskMethodologyResponse(
            id=item.id, code=item.code, version=item.version, name=item.name,
            description=item.description, scale_definition=item.scale_definition,
            scoring_rule=item.scoring_rule, status=item.status,
            created_by_id=item.created_by_id, created_at=item.created_at.isoformat(),
        )
        for item in result.scalars().all()
    ]


@router.post(
    "/methodologies",
    response_model=RiskMethodologyResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_risk_methodology(
    payload: RiskMethodologyCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("risks", "manage_methodologies"),
):
    """Register a methodology as draft; publication requires a separate governance decision."""
    item = RiskMethodology(
        **payload.model_dump(),
        status="draft",
        created_by_id=current_user.id,
    )
    db.add(item)
    try:
        await db.flush()
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="CREATE_DRAFT",
            resource="risk_methodologies",
            resource_id=f"{item.code}:{item.version}",
            details="Méthodologie de risque créée en brouillon, non activée.",
            request=request,
        )
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cette version de méthodologie existe déjà ou viole une contrainte.",
        ) from exc
    except Exception:
        await db.rollback()
        raise
    await db.refresh(item)
    return RiskMethodologyResponse(
        id=item.id, code=item.code, version=item.version, name=item.name,
        description=item.description, scale_definition=item.scale_definition,
        scoring_rule=item.scoring_rule, status=item.status,
        created_by_id=item.created_by_id, created_at=item.created_at.isoformat(),
    )


@router.get(
    "/{risk_id}/assessments",
    response_model=List[RiskAssessmentResponse],
)
async def list_risk_assessments(
    risk_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("risks", "read"),
):
    exists = await db.execute(select(Risk.id).where(Risk.id == risk_id))
    if exists.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Risque introuvable.")
    result = await db.execute(
        select(RiskAssessment)
        .where(RiskAssessment.risk_id == risk_id)
        .order_by(RiskAssessment.assessed_at.desc(), RiskAssessment.id.desc())
    )
    return [
        RiskAssessmentResponse(
            id=item.id, risk_id=item.risk_id, methodology_id=item.methodology_id,
            assessment_kind=item.assessment_kind, impact=item.impact,
            likelihood=item.likelihood, score=item.score, rationale=item.rationale,
            assessed_by_id=item.assessed_by_id, assessed_at=item.assessed_at.isoformat(),
            supersedes_assessment_id=item.supersedes_assessment_id,
            source_kind=item.source_kind, source_reference=item.source_reference,
        )
        for item in result.scalars().all()
    ]


@router.post(
    "/{risk_id}/assessments",
    response_model=RiskAssessmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_risk_assessment(
    risk_id: UUID,
    payload: RiskAssessmentCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("risks", "assess"),
):
    risk_result = await db.execute(
        select(Risk).where(Risk.id == risk_id).with_for_update()
    )
    risk = risk_result.scalar_one_or_none()
    if risk is None:
        raise HTTPException(status_code=404, detail="Risque introuvable.")

    methodology_result = await db.execute(
        select(RiskMethodology)
        .where(RiskMethodology.id == payload.methodology_id)
        .with_for_update()
    )
    methodology = methodology_result.scalar_one_or_none()
    if methodology is None:
        raise HTTPException(status_code=404, detail="Méthodologie introuvable.")
    if methodology.status != "active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La méthodologie n'est pas active. Aucune évaluation ne peut être enregistrée avec un brouillon.",
        )
    try:
        score = calculate_methodology_score(
            methodology, payload.impact, payload.likelihood
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if payload.supersedes_assessment_id is not None:
        previous_result = await db.execute(
            select(RiskAssessment)
            .where(RiskAssessment.id == payload.supersedes_assessment_id)
            .with_for_update()
        )
        previous = previous_result.scalar_one_or_none()
        if previous is None or previous.risk_id != risk_id or previous.assessment_kind != payload.assessment_kind:
            raise HTTPException(
                status_code=422,
                detail="L'évaluation remplacée doit appartenir au même risque et au même type.",
            )
        already_superseded = await db.execute(
            select(RiskAssessment.id).where(
                RiskAssessment.supersedes_assessment_id == previous.id
            ).limit(1)
        )
        if already_superseded.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=409,
                detail="Cette évaluation a déjà été remplacée.",
            )

    item = RiskAssessment(
        risk_id=risk_id,
        methodology_id=methodology.id,
        assessment_kind=payload.assessment_kind,
        impact=payload.impact,
        likelihood=payload.likelihood,
        score=score,
        rationale=payload.rationale.strip(),
        assessed_by_id=current_user.id,
        supersedes_assessment_id=payload.supersedes_assessment_id,
        source_kind=payload.source_kind,
        source_reference=(payload.source_reference.strip() if payload.source_reference else None),
    )
    db.add(item)
    try:
        await db.flush()
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="CREATE_ASSESSMENT",
            resource="risks",
            resource_id=risk.ref,
            details=(
                f"Évaluation {payload.assessment_kind} enregistrée "
                f"(score={score}, methodology={methodology.code}:{methodology.version})."
            ),
            request=request,
        )
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Conflit d'intégrité : évaluation déjà remplacée ou relation invalide.",
        ) from exc
    except Exception:
        await db.rollback()
        raise
    await db.refresh(item)
    return RiskAssessmentResponse(
        id=item.id, risk_id=item.risk_id, methodology_id=item.methodology_id,
        assessment_kind=item.assessment_kind, impact=item.impact,
        likelihood=item.likelihood, score=item.score, rationale=item.rationale,
        assessed_by_id=item.assessed_by_id, assessed_at=item.assessed_at.isoformat(),
        supersedes_assessment_id=item.supersedes_assessment_id,
        source_kind=item.source_kind, source_reference=item.source_reference,
    )



@router.get(
    "/{risk_id}/treatment-decisions",
    response_model=List[RiskTreatmentDecisionResponse],
)
async def list_risk_treatment_decisions(
    risk_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("risks", "read"),
):
    exists = await db.execute(select(Risk.id).where(Risk.id == risk_id))
    if exists.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Risque introuvable.")
    result = await db.execute(
        select(RiskTreatmentDecision)
        .where(RiskTreatmentDecision.risk_id == risk_id)
        .order_by(
            RiskTreatmentDecision.proposed_at.desc(),
            RiskTreatmentDecision.id.desc(),
        )
    )
    decisions = result.scalars().all()
    decision_ids = [item.id for item in decisions]
    links_by_decision = {decision_id: [] for decision_id in decision_ids}
    if decision_ids:
        links = await db.execute(
            select(RiskTreatmentActionLink.decision_id, RiskTreatmentActionLink.action_item_id)
            .where(RiskTreatmentActionLink.decision_id.in_(decision_ids))
            .order_by(RiskTreatmentActionLink.action_item_id)
        )
        for decision_id, action_id in links.all():
            links_by_decision[decision_id].append(action_id)
    return [
        RiskTreatmentDecisionResponse(
            id=item.id, risk_id=item.risk_id, strategy_code=item.strategy_code,
            strategy_label=item.strategy_label, scope=item.scope,
            rationale=item.rationale, decision_status=item.decision_status,
            proposed_by_id=item.proposed_by_id, proposed_at=item.proposed_at.isoformat(),
            supersedes_decision_id=item.supersedes_decision_id,
            source_reference=item.source_reference,
            action_ids=links_by_decision[item.id],
        )
        for item in decisions
    ]


@router.post(
    "/{risk_id}/treatment-decisions",
    response_model=RiskTreatmentDecisionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_risk_treatment_decision(
    risk_id: UUID,
    payload: RiskTreatmentDecisionCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("risks", "propose_treatment"),
):
    """Record an immutable proposal only; it is not an approved treatment decision."""
    risk_result = await db.execute(
        select(Risk).where(Risk.id == risk_id).with_for_update()
    )
    risk = risk_result.scalar_one_or_none()
    if risk is None:
        raise HTTPException(status_code=404, detail="Risque introuvable.")

    if payload.action_ids:
        action_result = await db.execute(
            select(ActionItem.id).where(
                ActionItem.id.in_(payload.action_ids),
                ActionItem.risk_id == risk_id,
            )
        )
        valid_action_ids = set(action_result.scalars().all())
        if valid_action_ids != set(payload.action_ids):
            raise HTTPException(
                status_code=422,
                detail="Chaque action associée doit exister et appartenir au même risque.",
            )

    if payload.supersedes_decision_id is not None:
        previous_result = await db.execute(
            select(RiskTreatmentDecision)
            .where(RiskTreatmentDecision.id == payload.supersedes_decision_id)
            .with_for_update()
        )
        previous = previous_result.scalar_one_or_none()
        if previous is None or previous.risk_id != risk_id:
            raise HTTPException(
                status_code=422,
                detail="La proposition remplacée doit appartenir au même risque.",
            )
        successor_result = await db.execute(
            select(RiskTreatmentDecision.id).where(
                RiskTreatmentDecision.supersedes_decision_id == previous.id
            ).limit(1)
        )
        if successor_result.scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail="Cette proposition a déjà été remplacée.")

    item = RiskTreatmentDecision(
        risk_id=risk_id,
        strategy_code=payload.strategy_code.strip(),
        strategy_label=payload.strategy_label.strip(),
        scope=payload.scope.strip() if payload.scope else None,
        rationale=payload.rationale.strip(),
        decision_status="proposed",
        proposed_by_id=current_user.id,
        supersedes_decision_id=payload.supersedes_decision_id,
        source_reference=payload.source_reference.strip() if payload.source_reference else None,
    )
    db.add(item)
    try:
        await db.flush()
        for action_id in payload.action_ids:
            db.add(RiskTreatmentActionLink(
                decision_id=item.id,
                action_item_id=action_id,
            ))
        await db.flush()
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="PROPOSE_TREATMENT",
            resource="risks",
            resource_id=risk.ref,
            details=(
                f"Proposition de traitement enregistrée : "
                f"{item.strategy_code} ({len(payload.action_ids)} action(s) liée(s)). "
                "Statut : proposée, non approuvée."
            ),
            request=request,
        )
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Conflit d'intégrité : proposition remplacée, action liée ou relation invalide.",
        ) from exc
    except Exception:
        await db.rollback()
        raise
    await db.refresh(item)
    return RiskTreatmentDecisionResponse(
        id=item.id, risk_id=item.risk_id, strategy_code=item.strategy_code,
        strategy_label=item.strategy_label, scope=item.scope,
        rationale=item.rationale, decision_status=item.decision_status,
        proposed_by_id=item.proposed_by_id, proposed_at=item.proposed_at.isoformat(),
        supersedes_decision_id=item.supersedes_decision_id,
        source_reference=item.source_reference, action_ids=payload.action_ids,
    )
