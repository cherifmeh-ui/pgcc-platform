"""Initial API for audit programs, engagements and immutable scope entries."""
from datetime import date, datetime, timezone
from uuid import UUID
import hashlib
import json
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from starlette.concurrency import run_in_threadpool
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only

from app.api.deps import require_permission
from app.core.database import get_db
from app.models.audit import AuditEngagement, AuditFinding, AuditFindingDecision, AuditFindingEvent, AuditProgram, AuditScopeItem, AuditRecommendation, AuditRecommendationEvent, AuditReportVersion, AuditReportVersionEvent, AuditEvidenceLink, AuditEvidenceLinkEvent
from app.models.user import User
from app.models.document import Document
from app.services.document_access import can_read_document, document_integrity_valid
from app.models.action_item import ActionItem
from app.models.risk import Risk
from app.schemas.audit import (
    AuditEngagementCreate, AuditEngagementResponse,
    AuditFindingCreate, AuditFindingResponse, AuditFindingEventCreate, AuditFindingEventResponse,
    AuditFindingDecisionCreate, AuditFindingDecisionResponse,
    AuditProgramCreate, AuditProgramResponse,
    AuditScopeItemCreate, AuditScopeItemResponse,
    AuditRecommendationCreate, AuditRecommendationResponse,
    AuditRecommendationEventCreate, AuditRecommendationEventResponse,
    AuditEngagementReportResponse, AuditReportVersionResponse, AuditReportVersionDetailResponse,
    AuditReportVersionEventCreate, AuditReportVersionEventResponse,
    AuditEvidenceLinkCreate, AuditEvidenceLinkResponse, AuditEvidenceLinkReportResponse,
    AuditEvidenceLinkEventCreate, AuditEvidenceLinkEventResponse,
)
from app.services.security_logger import enqueue_audit_event

router = APIRouter(prefix="/audits", tags=["Audit & Gouvernance"])


@router.get("/programs", response_model=list[AuditProgramResponse])
async def list_programs(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "read"),
):
    result = await db.execute(
        select(AuditProgram)
        .order_by(AuditProgram.period_start.desc().nullslast(), AuditProgram.code.asc())
        .limit(limit)
        .offset(offset)
    )
    return result.scalars().all()


@router.post(
    "/programs",
    response_model=AuditProgramResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_program(
    payload: AuditProgramCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "create"),
):
    program = AuditProgram(**payload.model_dump(), created_by_id=current_user.id)
    db.add(program)
    try:
        await db.flush()
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="CREATE",
            resource="audits",
            resource_id=str(program.id),
            details=f"Programme d'audit créé: {program.code}",
            request=request,
        )
        await db.commit()
        await db.refresh(program)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Le code du programme existe déjà ou une contrainte d'intégrité est invalide.",
        ) from exc
    except Exception:
        await db.rollback()
        raise
    return program


@router.get("/engagements", response_model=list[AuditEngagementResponse])
async def list_engagements(
    program_id: UUID | None = None,
    status_filter: str | None = Query(
        default=None,
        alias="status",
        max_length=20,
        pattern=r"^(draft|planned|in_progress|suspended|closed|cancelled)$",
    ),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "read"),
):
    statement = select(AuditEngagement)
    if program_id is not None:
        statement = statement.where(AuditEngagement.program_id == program_id)
    if status_filter is not None:
        statement = statement.where(AuditEngagement.status == status_filter)
    result = await db.execute(
        statement.order_by(AuditEngagement.created_at.desc(), AuditEngagement.id)
        .limit(limit)
        .offset(offset)
    )
    return result.scalars().all()


@router.post(
    "/engagements",
    response_model=AuditEngagementResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_engagement(
    payload: AuditEngagementCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "create"),
):
    if payload.program_id is not None:
        program = await db.scalar(
            select(AuditProgram.id).where(AuditProgram.id == payload.program_id)
        )
        if program is None:
            raise HTTPException(status_code=404, detail="Programme d'audit introuvable.")
    if payload.lead_auditor_id is not None:
        auditor = await db.scalar(
            select(User.id).where(
                User.id == payload.lead_auditor_id,
                User.is_active.is_(True),
            )
        )
        if auditor is None:
            raise HTTPException(status_code=400, detail="Le responsable d'audit n'existe pas ou son compte est inactif.")

    engagement = AuditEngagement(
        **payload.model_dump(),
        created_by_id=current_user.id,
    )
    db.add(engagement)
    try:
        await db.flush()
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="CREATE",
            resource="audits",
            resource_id=str(engagement.id),
            details=f"Mission d'audit créée: {engagement.reference}",
            request=request,
        )
        await db.commit()
        await db.refresh(engagement)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La référence de mission existe déjà ou une contrainte d'intégrité est invalide.",
        ) from exc
    except Exception:
        await db.rollback()
        raise
    return engagement


@router.get(
    "/engagements/{engagement_id}/scope",
    response_model=list[AuditScopeItemResponse],
)
async def list_scope(
    engagement_id: UUID,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "read"),
):
    exists = await db.scalar(
        select(AuditEngagement.id).where(AuditEngagement.id == engagement_id)
    )
    if exists is None:
        raise HTTPException(status_code=404, detail="Mission d'audit introuvable.")
    result = await db.execute(
        select(AuditScopeItem)
        .where(AuditScopeItem.engagement_id == engagement_id)
        .order_by(AuditScopeItem.created_at, AuditScopeItem.id)
        .limit(limit)
        .offset(offset)
    )
    return result.scalars().all()


@router.post(
    "/engagements/{engagement_id}/scope",
    response_model=AuditScopeItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_scope_item(
    engagement_id: UUID,
    payload: AuditScopeItemCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "manage_scope"),
):
    exists = await db.scalar(
        select(AuditEngagement.id).where(AuditEngagement.id == engagement_id)
    )
    if exists is None:
        raise HTTPException(status_code=404, detail="Mission d'audit introuvable.")
    if payload.supersedes_scope_item_id is not None:
        previous = await db.scalar(
            select(AuditScopeItem.id).where(
                AuditScopeItem.id == payload.supersedes_scope_item_id,
                AuditScopeItem.engagement_id == engagement_id,
            )
        )
        if previous is None:
            raise HTTPException(
                status_code=400,
                detail="L'élément remplacé doit appartenir à la même mission d'audit.",
            )
    item = AuditScopeItem(
        engagement_id=engagement_id,
        **payload.model_dump(),
        created_by_id=current_user.id,
    )
    db.add(item)
    try:
        await db.flush()
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="CREATE_SCOPE_ITEM",
            resource="audits",
            resource_id=str(item.id),
            details=f"Élément de périmètre ajouté à la mission {engagement_id}",
            request=request,
        )
        await db.commit()
        await db.refresh(item)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cet élément de périmètre existe déjà ou une contrainte d'intégrité est invalide.",
        ) from exc
    except Exception:
        await db.rollback()
        raise
    return item



@router.get(
    "/engagements/{engagement_id}/findings",
    response_model=list[AuditFindingResponse],
)
async def list_findings(
    engagement_id: UUID,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "read"),
):
    exists = await db.scalar(
        select(AuditEngagement.id).where(AuditEngagement.id == engagement_id)
    )
    if exists is None:
        raise HTTPException(status_code=404, detail="Mission d'audit introuvable.")
    result = await db.execute(
        select(AuditFinding)
        .where(AuditFinding.engagement_id == engagement_id)
        .order_by(AuditFinding.created_at, AuditFinding.reference)
        .limit(limit)
        .offset(offset)
    )
    return result.scalars().all()


@router.post(
    "/engagements/{engagement_id}/findings",
    response_model=AuditFindingResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_finding(
    engagement_id: UUID,
    payload: AuditFindingCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "manage_findings"),
):
    exists = await db.scalar(
        select(AuditEngagement.id).where(AuditEngagement.id == engagement_id)
    )
    if exists is None:
        raise HTTPException(status_code=404, detail="Mission d'audit introuvable.")
    finding = AuditFinding(
        engagement_id=engagement_id,
        **payload.model_dump(),
        created_by_id=current_user.id,
    )
    db.add(finding)
    try:
        await db.flush()
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="CREATE_FINDING",
            resource="audits",
            resource_id=str(finding.id),
            details=f"Constat {finding.reference} enregistré pour la mission {engagement_id}",
            request=request,
        )
        await db.commit()
        await db.refresh(finding)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La référence de constat existe déjà dans cette mission ou une contrainte d'intégrité est invalide.",
        ) from exc
    except Exception:
        await db.rollback()
        raise
    return finding



@router.get(
    "/findings/{finding_id}/events",
    response_model=list[AuditFindingEventResponse],
)
async def list_finding_events(
    finding_id: UUID,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "read"),
):
    exists = await db.scalar(
        select(AuditFinding.id).where(AuditFinding.id == finding_id)
    )
    if exists is None:
        raise HTTPException(status_code=404, detail="Constat d'audit introuvable.")
    result = await db.execute(
        select(AuditFindingEvent)
        .where(AuditFindingEvent.finding_id == finding_id)
        .order_by(AuditFindingEvent.sequence_number)
        .limit(limit)
        .offset(offset)
    )
    return result.scalars().all()


@router.post(
    "/findings/{finding_id}/events",
    response_model=AuditFindingEventResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_finding_event(
    finding_id: UUID,
    payload: AuditFindingEventCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "submit_response"),
):
    # Use the same row lock as decision creation so a new response cannot
    # race with the review of the current latest response.
    finding = await db.scalar(
        select(AuditFinding)
        .where(AuditFinding.id == finding_id)
        .with_for_update()
    )
    if finding is None:
        raise HTTPException(status_code=404, detail="Constat d'audit introuvable.")
    next_sequence = await db.scalar(
        select(func.coalesce(func.max(AuditFindingEvent.sequence_number), 0) + 1)
        .where(AuditFindingEvent.finding_id == finding_id)
    )
    event = AuditFindingEvent(
        finding_id=finding_id,
        sequence_number=next_sequence,
        event_type=payload.event_type,
        content=payload.content.strip(),
        created_by_id=current_user.id,
    )
    db.add(event)
    try:
        await db.flush()
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="ADD_FINDING_EVENT",
            resource="audits",
            resource_id=str(finding_id),
            details=f"Réponse ajoutée au constat {finding.reference}: {payload.event_type}",
            request=request,
        )
        await db.commit()
        await db.refresh(event)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="L'événement de réponse ne respecte pas les contraintes d'intégrité.",
        ) from exc
    except Exception:
        await db.rollback()
        raise
    return event


@router.get(
    "/findings/{finding_id}/decisions",
    response_model=list[AuditFindingDecisionResponse],
)
async def list_finding_decisions(
    finding_id: UUID,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "read"),
):
    exists = await db.scalar(
        select(AuditFinding.id).where(AuditFinding.id == finding_id)
    )
    if exists is None:
        raise HTTPException(status_code=404, detail="Constat d'audit introuvable.")
    result = await db.execute(
        select(AuditFindingDecision)
        .where(AuditFindingDecision.finding_id == finding_id)
        .order_by(AuditFindingDecision.created_at, AuditFindingDecision.id)
        .limit(limit)
        .offset(offset)
    )
    return result.scalars().all()


@router.post(
    "/findings/{finding_id}/decisions",
    response_model=AuditFindingDecisionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def decide_finding_response(
    finding_id: UUID,
    payload: AuditFindingDecisionCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "validate_decision"),
):
    # Lock the finding row to serialize decisions and avoid concurrent approval races.
    finding = await db.scalar(
        select(AuditFinding)
        .where(AuditFinding.id == finding_id)
        .with_for_update()
    )
    if finding is None:
        raise HTTPException(status_code=404, detail="Constat d'audit introuvable.")

    response_event = await db.scalar(
        select(AuditFindingEvent).where(
            AuditFindingEvent.id == payload.response_event_id,
            AuditFindingEvent.finding_id == finding_id,
        )
    )
    if response_event is None:
        raise HTTPException(
            status_code=400,
            detail="La réponse sélectionnée n'appartient pas à ce constat.",
        )

    latest_event = await db.scalar(
        select(AuditFindingEvent)
        .where(AuditFindingEvent.finding_id == finding_id)
        .order_by(AuditFindingEvent.sequence_number.desc())
        .limit(1)
    )
    if latest_event is None or latest_event.id != response_event.id:
        raise HTTPException(
            status_code=409,
            detail="Une réponse plus récente existe. La dernière réponse doit être examinée.",
        )

    if current_user.id == finding.created_by_id:
        raise HTTPException(
            status_code=403,
            detail="L'auteur du constat ne peut pas valider sa propre réponse.",
        )
    if current_user.id == response_event.created_by_id:
        raise HTTPException(
            status_code=403,
            detail="L'auteur de la réponse ne peut pas prendre la décision sur celle-ci.",
        )

    decision = AuditFindingDecision(
        finding_id=finding_id,
        response_event_id=response_event.id,
        decision=payload.decision,
        rationale=payload.rationale.strip(),
        created_by_id=current_user.id,
    )
    db.add(decision)
    try:
        await db.flush()
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="DECIDE_FINDING_RESPONSE",
            resource="audits",
            resource_id=str(finding_id),
            details=f"Décision {payload.decision} sur la réponse du constat {finding.reference}",
            request=request,
        )
        await db.commit()
        await db.refresh(decision)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Une décision existe déjà pour cette réponse ou une contrainte d'intégrité est invalide.",
        ) from exc
    except Exception:
        await db.rollback()
        raise
    return decision


@router.get(
    "/findings/{finding_id}/recommendations",
    response_model=list[AuditRecommendationResponse],
)
async def list_finding_recommendations(
    finding_id: UUID,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "read"),
):
    exists = await db.scalar(select(AuditFinding.id).where(AuditFinding.id == finding_id))
    if exists is None:
        raise HTTPException(status_code=404, detail="Constat d'audit introuvable.")
    result = await db.execute(
        select(AuditRecommendation)
        .where(AuditRecommendation.finding_id == finding_id)
        .order_by(AuditRecommendation.created_at, AuditRecommendation.reference)
        .limit(limit)
        .offset(offset)
    )
    return result.scalars().all()


@router.post(
    "/findings/{finding_id}/recommendations",
    response_model=AuditRecommendationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_finding_recommendation(
    finding_id: UUID,
    payload: AuditRecommendationCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "manage_recommendations"),
):
    finding = await db.scalar(
        select(AuditFinding).where(AuditFinding.id == finding_id).with_for_update()
    )
    if finding is None:
        raise HTTPException(status_code=404, detail="Constat d'audit introuvable.")

    if payload.owner_id is not None:
        owner_exists = await db.scalar(
            select(User.id).where(User.id == payload.owner_id, User.is_active.is_(True))
        )
        if owner_exists is None:
            raise HTTPException(status_code=400, detail="Le responsable désigné n'existe pas ou son compte est inactif.")

    if payload.risk_id is not None:
        risk_exists = await db.scalar(select(Risk.id).where(Risk.id == payload.risk_id))
        if risk_exists is None:
            raise HTTPException(status_code=400, detail="Le risque associé est introuvable.")

    if payload.action_item_id is not None:
        linked_action = await db.scalar(
            select(ActionItem).where(ActionItem.id == payload.action_item_id)
        )
        if linked_action is None:
            raise HTTPException(status_code=400, detail="L'action corrective associée est introuvable.")
        if linked_action.risk_id != payload.risk_id:
            raise HTTPException(
                status_code=400,
                detail="L'action corrective doit être rattachée au même risque que la recommandation.",
            )

    recommendation = AuditRecommendation(
        finding_id=finding_id,
        **payload.model_dump(),
        created_by_id=current_user.id,
    )
    db.add(recommendation)
    try:
        await db.flush()
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="CREATE_AUDIT_RECOMMENDATION",
            resource="audits",
            resource_id=str(recommendation.id),
            details=f"Recommandation {recommendation.reference} créée pour le constat {finding.reference}",
            request=request,
        )
        await db.commit()
        await db.refresh(recommendation)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La référence de recommandation existe déjà pour ce constat ou une contrainte d'intégrité est invalide.",
        ) from exc
    except Exception:
        await db.rollback()
        raise
    return recommendation


@router.get(
    "/recommendations/{recommendation_id}/events",
    response_model=list[AuditRecommendationEventResponse],
)
async def list_recommendation_events(
    recommendation_id: UUID,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "read"),
):
    exists = await db.scalar(
        select(AuditRecommendation.id).where(AuditRecommendation.id == recommendation_id)
    )
    if exists is None:
        raise HTTPException(status_code=404, detail="Recommandation d'audit introuvable.")
    result = await db.execute(
        select(AuditRecommendationEvent)
        .where(AuditRecommendationEvent.recommendation_id == recommendation_id)
        .order_by(AuditRecommendationEvent.sequence_number)
        .limit(limit)
        .offset(offset)
    )
    return result.scalars().all()


@router.post(
    "/recommendations/{recommendation_id}/events",
    response_model=AuditRecommendationEventResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_recommendation_event(
    recommendation_id: UUID,
    payload: AuditRecommendationEventCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "manage_recommendations"),
):
    recommendation = await db.scalar(
        select(AuditRecommendation)
        .where(AuditRecommendation.id == recommendation_id)
        .with_for_update()
    )
    if recommendation is None:
        raise HTTPException(status_code=404, detail="Recommandation d'audit introuvable.")

    latest_event = await db.scalar(
        select(AuditRecommendationEvent)
        .where(AuditRecommendationEvent.recommendation_id == recommendation_id)
        .order_by(AuditRecommendationEvent.sequence_number.desc())
        .limit(1)
    )
    current_status = latest_event.status if latest_event is not None else "open"
    allowed_transitions = {
        "open": {"accepted", "rejected", "in_progress"},
        "accepted": {"rejected", "in_progress"},
        "rejected": {"reopened"},
        "in_progress": {"rejected", "implemented"},
        "implemented": {"in_progress", "verified"},
        "verified": {"reopened", "closed"},
        "closed": {"reopened"},
        "reopened": {"accepted", "rejected", "in_progress"},
    }
    if payload.status not in allowed_transitions.get(current_status, set()):
        raise HTTPException(
            status_code=409,
            detail=f"Transition impossible de '{current_status}' vers '{payload.status}'.",
        )

    next_sequence = await db.scalar(
        select(func.coalesce(func.max(AuditRecommendationEvent.sequence_number), 0) + 1)
        .where(AuditRecommendationEvent.recommendation_id == recommendation_id)
    )
    event = AuditRecommendationEvent(
        recommendation_id=recommendation_id,
        sequence_number=next_sequence,
        status=payload.status,
        comment=payload.comment.strip(),
        created_by_id=current_user.id,
    )
    db.add(event)
    try:
        await db.flush()
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="UPDATE_AUDIT_RECOMMENDATION_STATUS",
            resource="audits",
            resource_id=str(recommendation_id),
            details=f"Recommandation {recommendation.reference}: {current_status} → {payload.status}",
            request=request,
        )
        await db.commit()
        await db.refresh(event)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="L'événement de suivi ne respecte pas les contraintes d'intégrité.",
        ) from exc
    except Exception:
        await db.rollback()
        raise
    return event


@router.get(
    "/engagements/{engagement_id}/report",
    response_model=AuditEngagementReportResponse,
)
async def get_engagement_report(
    engagement_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "read"),
):
    """Return a consistent, read-only consolidated view of an audit engagement."""
    engagement = await db.scalar(
        select(AuditEngagement).where(AuditEngagement.id == engagement_id)
    )
    if engagement is None:
        raise HTTPException(status_code=404, detail="Mission d'audit introuvable.")

    scope_result = await db.execute(
        select(AuditScopeItem)
        .where(AuditScopeItem.engagement_id == engagement_id)
        .order_by(AuditScopeItem.created_at, AuditScopeItem.id)
    )
    scope_items = scope_result.scalars().all()

    evidence_result = await db.execute(
        select(AuditEvidenceLink, Document)
        .join(Document, Document.id == AuditEvidenceLink.document_id)
        .where(AuditEvidenceLink.engagement_id == engagement_id)
        .order_by(AuditEvidenceLink.created_at, AuditEvidenceLink.id)
    )
    evidence_rows = evidence_result.all()
    evidence_link_ids = [link.id for link, _document in evidence_rows]
    evidence_events_by_link = {}
    if evidence_link_ids:
        evidence_event_result = await db.execute(
            select(AuditEvidenceLinkEvent)
            .where(AuditEvidenceLinkEvent.evidence_link_id.in_(evidence_link_ids))
            .order_by(AuditEvidenceLinkEvent.evidence_link_id, AuditEvidenceLinkEvent.sequence_number)
        )
        for event in evidence_event_result.scalars().all():
            evidence_events_by_link.setdefault(event.evidence_link_id, []).append(event)

    evidence_reports = []
    for link, document in evidence_rows:
        if not can_read_document(current_user, document):
            continue
        link_events = evidence_events_by_link.get(link.id, [])
        evidence_reports.append({
            "id": link.id,
            "engagement_id": link.engagement_id,
            "document_id": link.document_id,
            "finding_id": link.finding_id,
            "recommendation_id": link.recommendation_id,
            "rationale": link.rationale,
            "created_by_id": link.created_by_id,
            "created_at": link.created_at,
            "document_title": document.title,
            "filename": document.filename or "",
            "doc_type": document.doc_type,
            "file_sha256": link.file_sha256,
            "document_integrity_valid": document_integrity_valid(document) and document.file_sha256 == link.file_sha256,
            "current_status": link_events[-1].status if link_events else "unknown",
            "events": [
                AuditEvidenceLinkEventResponse.model_validate(event).model_dump()
                for event in link_events
            ],
        })

    finding_result = await db.execute(
        select(AuditFinding)
        .where(AuditFinding.engagement_id == engagement_id)
        .order_by(AuditFinding.created_at, AuditFinding.reference, AuditFinding.id)
    )
    findings = finding_result.scalars().all()
    finding_ids = [finding.id for finding in findings]

    events_by_finding = {}
    decisions_by_finding = {}
    recommendations_by_finding = {}
    recommendation_events_by_id = {}
    recommendations = []

    if finding_ids:
        event_result = await db.execute(
            select(AuditFindingEvent)
            .where(AuditFindingEvent.finding_id.in_(finding_ids))
            .order_by(AuditFindingEvent.finding_id, AuditFindingEvent.sequence_number)
        )
        for event in event_result.scalars().all():
            events_by_finding.setdefault(event.finding_id, []).append(event)

        decision_result = await db.execute(
            select(AuditFindingDecision)
            .where(AuditFindingDecision.finding_id.in_(finding_ids))
            .order_by(AuditFindingDecision.finding_id, AuditFindingDecision.created_at, AuditFindingDecision.id)
        )
        for decision in decision_result.scalars().all():
            decisions_by_finding.setdefault(decision.finding_id, []).append(decision)

        recommendation_result = await db.execute(
            select(AuditRecommendation)
            .where(AuditRecommendation.finding_id.in_(finding_ids))
            .order_by(AuditRecommendation.finding_id, AuditRecommendation.created_at, AuditRecommendation.reference)
        )
        recommendations = recommendation_result.scalars().all()

    recommendation_ids = [recommendation.id for recommendation in recommendations]
    if recommendation_ids:
        recommendation_event_result = await db.execute(
            select(AuditRecommendationEvent)
            .where(AuditRecommendationEvent.recommendation_id.in_(recommendation_ids))
            .order_by(AuditRecommendationEvent.recommendation_id, AuditRecommendationEvent.sequence_number)
        )
        for event in recommendation_event_result.scalars().all():
            recommendation_events_by_id.setdefault(event.recommendation_id, []).append(event)

    for recommendation in recommendations:
        recommendations_by_finding.setdefault(recommendation.finding_id, []).append(
            recommendation
        )

    finding_reports = []
    severity_counts = {"low": 0, "moderate": 0, "high": 0, "critical": 0}
    recommendation_status_counts = {
        "open": 0, "accepted": 0, "rejected": 0, "in_progress": 0,
        "implemented": 0, "verified": 0, "closed": 0, "reopened": 0,
    }
    overdue_count = 0
    today = datetime.now(timezone.utc).date()

    for finding in findings:
        severity_counts[finding.severity] = severity_counts.get(finding.severity, 0) + 1
        recommendation_reports = []
        for recommendation in recommendations_by_finding.get(finding.id, []):
            recommendation_events = recommendation_events_by_id.get(recommendation.id, [])
            current_status = recommendation_events[-1].status if recommendation_events else "open"
            recommendation_status_counts[current_status] = recommendation_status_counts.get(current_status, 0) + 1
            if recommendation.due_date is not None and recommendation.due_date < today and current_status != "closed":
                overdue_count += 1
            recommendation_reports.append({
                **AuditRecommendationResponse.model_validate(recommendation).model_dump(),
                "events": [
                    AuditRecommendationEventResponse.model_validate(event).model_dump()
                    for event in recommendation_events
                ],
            })
        finding_reports.append({
            **AuditFindingResponse.model_validate(finding).model_dump(),
            "events": [
                AuditFindingEventResponse.model_validate(event).model_dump()
                for event in events_by_finding.get(finding.id, [])
            ],
            "decisions": [
                AuditFindingDecisionResponse.model_validate(decision).model_dump()
                for decision in decisions_by_finding.get(finding.id, [])
            ],
            "recommendations": recommendation_reports,
        })

    return {
        "generated_at": datetime.now(timezone.utc),
        "engagement": engagement,
        "scope_items": scope_items,
        "findings": finding_reports,
        "evidence_links": evidence_reports,
        "summary": {
            "findings_total": len(findings),
            "findings_by_severity": severity_counts,
            "recommendations_total": len(recommendations),
            "recommendations_by_status": recommendation_status_counts,
            "overdue_recommendations": overdue_count,
            "evidence_links_total": len(evidence_reports),
        },
    }


@router.post(
    "/engagements/{engagement_id}/report-versions",
    response_model=AuditReportVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_engagement_report_version(
    engagement_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "manage_report_versions"),
):
    """Freeze the current report into a content-addressed, immutable version."""
    engagement = await db.scalar(
        select(AuditEngagement).where(AuditEngagement.id == engagement_id).with_for_update()
    )
    if engagement is None:
        raise HTTPException(status_code=404, detail="Mission d'audit introuvable.")

    report = await get_engagement_report(
        engagement_id=engagement_id, db=db, current_user=current_user
    )
    report_contract = AuditEngagementReportResponse.model_validate(report)
    compromised_evidence = [
        item for item in report_contract.evidence_links
        if item.current_status != "revoked" and not item.document_integrity_valid
    ]
    if compromised_evidence:
        raise HTTPException(
            status_code=409,
            detail="Une ou plusieurs preuves documentaires actives ont une intégrité invalide ; corrigez le dossier avant de figer le rapport.",
        )
    snapshot = report_contract.model_dump(mode="json")
    canonical_snapshot = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hashlib.sha256(canonical_snapshot.encode("utf-8")).hexdigest()
    next_version = await db.scalar(
        select(func.coalesce(func.max(AuditReportVersion.version_number), 0) + 1)
        .where(AuditReportVersion.engagement_id == engagement_id)
    )
    version = AuditReportVersion(
        engagement_id=engagement_id,
        version_number=next_version,
        snapshot=snapshot,
        snapshot_sha256=digest,
        created_by_id=current_user.id,
    )
    db.add(version)
    try:
        await db.flush()
        event = AuditReportVersionEvent(
            report_version_id=version.id,
            sequence_number=1,
            status="submitted_for_review",
            comment="Version figée et soumise à revue indépendante.",
            created_by_id=current_user.id,
        )
        db.add(event)
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="CREATE_AUDIT_REPORT_VERSION",
            resource="audits",
            resource_id=str(version.id),
            details=f"Version {next_version} du rapport {engagement.reference} créée (SHA-256 {digest}).",
            request=request,
        )
        await db.commit()
        await db.refresh(version)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Conflit lors de la création de la version du rapport.") from exc
    except Exception:
        await db.rollback()
        raise
    return version


@router.get(
    "/engagements/{engagement_id}/report-versions",
    response_model=list[AuditReportVersionResponse],
)
async def list_engagement_report_versions(
    engagement_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "read"),
):
    exists = await db.scalar(select(AuditEngagement.id).where(AuditEngagement.id == engagement_id))
    if exists is None:
        raise HTTPException(status_code=404, detail="Mission d'audit introuvable.")
    result = await db.execute(
        select(AuditReportVersion)
        .where(AuditReportVersion.engagement_id == engagement_id)
        .order_by(AuditReportVersion.version_number.desc())
        .limit(limit)
        .offset(offset)
    )
    # A report version contains a frozen copy of evidence metadata. Apply the
    # source-document ACL to every snapshot before returning it in the listing,
    # just as the detail and PDF endpoints do.
    visible_versions = []
    document_acl_cache: dict[UUID, Document] = {}
    for version in result.scalars().all():
        try:
            await _ensure_report_snapshot_documents_readable(
                db, version.snapshot, current_user, document_acl_cache
            )
        except HTTPException as exc:
            if exc.status_code == 404:
                continue
            raise
        visible_versions.append(version)
    return visible_versions


async def _ensure_report_snapshot_documents_readable(
    db: AsyncSession,
    snapshot: dict,
    current_user: User,
    document_cache: dict[UUID, Document] | None = None,
) -> None:
    """Prevent report snapshots from bypassing the source-document ACL."""
    document_ids: set[UUID] = set()
    for evidence in snapshot.get("evidence_links") or []:
        raw_document_id = evidence.get("document_id")
        if not raw_document_id:
            continue
        try:
            document_ids.add(UUID(str(raw_document_id)))
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=409, detail="Référence documentaire invalide dans l'instantané du rapport.") from exc
    if not document_ids:
        return
    cache = document_cache if document_cache is not None else {}
    missing_ids = document_ids.difference(cache)
    if missing_ids:
        result = await db.execute(
            select(Document)
            .options(load_only(
                Document.id, Document.doc_type, Document.owner_id, Document.department
            ))
            .where(Document.id.in_(missing_ids))
        )
        cache.update({document.id: document for document in result.scalars().all()})
    documents = {document_id: cache.get(document_id) for document_id in document_ids}
    if any(
        document is None or not can_read_document(current_user, document)
        for document in documents.values()
    ):
        raise HTTPException(status_code=404, detail="Version de rapport introuvable.")


@router.get(
    "/report-versions/{report_version_id}",
    response_model=AuditReportVersionDetailResponse,
)
async def get_report_version(
    report_version_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "read"),
):
    """Return a frozen report snapshot and verify its canonical SHA-256 digest."""
    version = await db.scalar(
        select(AuditReportVersion).where(AuditReportVersion.id == report_version_id)
    )
    if version is None:
        raise HTTPException(status_code=404, detail="Version de rapport introuvable.")
    await _ensure_report_snapshot_documents_readable(db, version.snapshot, current_user)
    canonical_snapshot = json.dumps(
        version.snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    calculated_digest = hashlib.sha256(canonical_snapshot.encode("utf-8")).hexdigest()
    return {
        "id": version.id,
        "engagement_id": version.engagement_id,
        "version_number": version.version_number,
        "snapshot": version.snapshot,
        "snapshot_sha256": version.snapshot_sha256,
        "created_by_id": version.created_by_id,
        "created_at": version.created_at,
        "integrity_valid": calculated_digest == version.snapshot_sha256,
    }


@router.get(
    "/report-versions/{report_version_id}/pdf",
    response_class=Response,
)
async def download_approved_report_pdf(
    report_version_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "read"),
):
    """Download a PDF only after approval and a successful snapshot integrity check."""
    version = await db.scalar(
        select(AuditReportVersion).where(AuditReportVersion.id == report_version_id)
    )
    if version is None:
        raise HTTPException(status_code=404, detail="Version de rapport introuvable.")
    await _ensure_report_snapshot_documents_readable(db, version.snapshot, current_user)
    latest_event = await db.scalar(
        select(AuditReportVersionEvent)
        .where(AuditReportVersionEvent.report_version_id == report_version_id)
        .order_by(AuditReportVersionEvent.sequence_number.desc())
        .limit(1)
    )
    if latest_event is None or latest_event.status not in {"approved", "archived"}:
        raise HTTPException(
            status_code=409,
            detail="Le PDF n'est disponible qu'après approbation indépendante du rapport.",
        )
    canonical_snapshot = json.dumps(
        version.snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    calculated_digest = hashlib.sha256(canonical_snapshot.encode("utf-8")).hexdigest()
    if calculated_digest != version.snapshot_sha256:
        raise HTTPException(
            status_code=409,
            detail="L'intégrité de l'instantané est invalide ; le PDF est bloqué.",
        )
    evidence_snapshot = version.snapshot.get("evidence_links") or []
    active_evidence = [
        item for item in evidence_snapshot if item.get("current_status") != "revoked"
    ]
    active_document_ids = [
        UUID(item["document_id"]) for item in active_evidence if item.get("document_id")
    ]
    if active_document_ids:
        document_result = await db.execute(
            select(Document).where(Document.id.in_(active_document_ids))
        )
        current_documents = {document.id: document for document in document_result.scalars().all()}
        for evidence in active_evidence:
            document_id = UUID(evidence["document_id"])
            document = current_documents.get(document_id)
            if (
                document is None
                or not document_integrity_valid(document)
                or document.file_sha256 != evidence.get("file_sha256")
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Une preuve documentaire active a changé ou n'est plus intègre ; génération PDF bloquée.",
                )
    if len(canonical_snapshot.encode("utf-8")) > 5_000_000:
        raise HTTPException(
            status_code=413,
            detail="L'instantané dépasse la taille maximale autorisée pour la génération PDF.",
        )
    from app.services.audit_report_pdf import render_audit_report_pdf

    review_result = await db.execute(
        select(AuditReportVersionEvent, User.full_name, User.email)
        .join(User, User.id == AuditReportVersionEvent.created_by_id)
        .where(AuditReportVersionEvent.report_version_id == report_version_id)
        .order_by(AuditReportVersionEvent.sequence_number)
    )
    approval_events = [
        {
            "status": event.status,
            "comment": event.comment,
            "created_at": event.created_at.isoformat(),
            "created_by": full_name or email,
        }
        for event, full_name, email in review_result.all()
    ]
    pdf_content = await run_in_threadpool(
        render_audit_report_pdf,
        version.snapshot,
        version.version_number,
        version.snapshot_sha256,
        approval_events,
    )
    engagement = version.snapshot.get("engagement") or {}
    reference = re.sub(r"[^A-Za-z0-9._-]+", "-", str(engagement.get("reference") or "audit"))
    filename = f"audit-report-{reference}-v{version.version_number}.pdf"
    try:
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="EXPORT_AUDIT_REPORT_PDF",
            resource="audits",
            resource_id=str(report_version_id),
            details=f"PDF exporté : version {version.version_number}, SHA-256 {version.snapshot_sha256}.",
            request=request,
        )
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    return Response(
        content=pdf_content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(
    "/report-versions/{report_version_id}/events",
    response_model=list[AuditReportVersionEventResponse],
)
async def list_report_version_events(
    report_version_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "read"),
):
    version = await db.scalar(
        select(AuditReportVersion).where(AuditReportVersion.id == report_version_id)
    )
    if version is None:
        raise HTTPException(status_code=404, detail="Version de rapport introuvable.")
    await _ensure_report_snapshot_documents_readable(db, version.snapshot, current_user)
    result = await db.execute(
        select(AuditReportVersionEvent)
        .where(AuditReportVersionEvent.report_version_id == report_version_id)
        .order_by(AuditReportVersionEvent.sequence_number)
    )
    return result.scalars().all()


@router.post(
    "/report-versions/{report_version_id}/events",
    response_model=AuditReportVersionEventResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_report_version_event(
    report_version_id: UUID,
    payload: AuditReportVersionEventCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "review_report_versions"),
):
    version = await db.scalar(
        select(AuditReportVersion)
        .where(AuditReportVersion.id == report_version_id)
        .with_for_update()
    )
    if version is None:
        raise HTTPException(status_code=404, detail="Version de rapport introuvable.")
    await _ensure_report_snapshot_documents_readable(db, version.snapshot, current_user)
    canonical_snapshot = json.dumps(
        version.snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    calculated_digest = hashlib.sha256(canonical_snapshot.encode("utf-8")).hexdigest()
    if calculated_digest != version.snapshot_sha256:
        raise HTTPException(
            status_code=409,
            detail="L'intégrité de l'instantané est invalide ; aucune décision de revue ne peut être enregistrée.",
        )
    latest = await db.scalar(
        select(AuditReportVersionEvent)
        .where(AuditReportVersionEvent.report_version_id == report_version_id)
        .order_by(AuditReportVersionEvent.sequence_number.desc())
        .limit(1)
    )
    current_state = latest.status if latest is not None else None
    transitions = {
        "submitted_for_review": {"changes_requested", "approved", "rejected"},
        "changes_requested": set(),
        "approved": {"archived"},
        "rejected": set(),
        "archived": set(),
    }
    if payload.status not in transitions.get(current_state, set()):
        raise HTTPException(status_code=409, detail=f"Transition impossible depuis '{current_state}'.")
    if payload.status == "approved" and current_user.id == version.created_by_id:
        raise HTTPException(status_code=403, detail="L'approbateur doit être différent de l'auteur de la version.")
    next_sequence = await db.scalar(
        select(func.coalesce(func.max(AuditReportVersionEvent.sequence_number), 0) + 1)
        .where(AuditReportVersionEvent.report_version_id == report_version_id)
    )
    event = AuditReportVersionEvent(
        report_version_id=report_version_id,
        sequence_number=next_sequence,
        status=payload.status,
        comment=payload.comment.strip(),
        created_by_id=current_user.id,
    )
    db.add(event)
    try:
        await db.flush()
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="UPDATE_AUDIT_REPORT_VERSION_STATE",
            resource="audits",
            resource_id=str(report_version_id),
            details=f"Version {version.version_number}: {current_state} → {payload.status}",
            request=request,
        )
        await db.commit()
        await db.refresh(event)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Conflit lors de l'enregistrement de l'événement de revue.") from exc
    except Exception:
        await db.rollback()
        raise
    return event


@router.get(
    "/engagements/{engagement_id}/evidence",
    response_model=list[AuditEvidenceLinkResponse],
)
async def list_engagement_evidence(
    engagement_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "read"),
):
    engagement_exists = await db.scalar(
        select(AuditEngagement.id).where(AuditEngagement.id == engagement_id)
    )
    if engagement_exists is None:
        raise HTTPException(status_code=404, detail="Mission d'audit introuvable.")
    result = await db.execute(
        select(AuditEvidenceLink, Document)
        .join(Document, Document.id == AuditEvidenceLink.document_id)
        .where(AuditEvidenceLink.engagement_id == engagement_id)
        .order_by(AuditEvidenceLink.created_at, AuditEvidenceLink.id)
    )
    rows = result.all()
    link_ids = [link.id for link, _document in rows]
    latest_events = {}
    if link_ids:
        event_result = await db.execute(
            select(AuditEvidenceLinkEvent)
            .where(AuditEvidenceLinkEvent.evidence_link_id.in_(link_ids))
            .order_by(AuditEvidenceLinkEvent.evidence_link_id, AuditEvidenceLinkEvent.sequence_number)
        )
        for event in event_result.scalars().all():
            latest_events[event.evidence_link_id] = event
    return [
        {
            "id": link.id,
            "engagement_id": link.engagement_id,
            "document_id": link.document_id,
            "finding_id": link.finding_id,
            "recommendation_id": link.recommendation_id,
            "rationale": link.rationale,
            "created_by_id": link.created_by_id,
            "created_at": link.created_at,
            "document_title": document.title,
            "filename": document.filename or "",
            "doc_type": document.doc_type,
            "file_sha256": link.file_sha256,
            "document_integrity_valid": document_integrity_valid(document) and document.file_sha256 == link.file_sha256,
            "current_status": latest_events[link.id].status if link.id in latest_events else "unknown",
        }
        for link, document in rows
        if can_read_document(current_user, document)
    ]


@router.post(
    "/engagements/{engagement_id}/evidence",
    response_model=AuditEvidenceLinkResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_engagement_evidence_link(
    engagement_id: UUID,
    payload: AuditEvidenceLinkCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "manage_evidence"),
):
    engagement = await db.scalar(
        select(AuditEngagement)
        .where(AuditEngagement.id == engagement_id)
        .with_for_update()
    )
    if engagement is None:
        raise HTTPException(status_code=404, detail="Mission d'audit introuvable.")

    document = await db.scalar(
        select(Document).where(Document.id == payload.document_id).with_for_update()
    )
    if document is None or not can_read_document(current_user, document):
        raise HTTPException(status_code=404, detail="Document introuvable.")
    if not document_integrity_valid(document):
        raise HTTPException(
            status_code=409,
            detail="Le document ne dispose pas d'une empreinte binaire vérifiable ; rattachement refusé.",
        )

    if payload.finding_id is not None:
        target_exists = await db.scalar(
            select(AuditFinding.id).where(
                AuditFinding.id == payload.finding_id,
                AuditFinding.engagement_id == engagement_id,
            )
        )
        if target_exists is None:
            raise HTTPException(status_code=404, detail="Constat introuvable dans cette mission.")
    elif payload.recommendation_id is not None:
        target_exists = await db.scalar(
            select(AuditRecommendation.id)
            .join(AuditFinding, AuditFinding.id == AuditRecommendation.finding_id)
            .where(
                AuditRecommendation.id == payload.recommendation_id,
                AuditFinding.engagement_id == engagement_id,
            )
        )
        if target_exists is None:
            raise HTTPException(status_code=404, detail="Recommandation introuvable dans cette mission.")

    duplicate_query = select(AuditEvidenceLink).where(
        AuditEvidenceLink.engagement_id == engagement_id,
        AuditEvidenceLink.document_id == payload.document_id,
    )
    duplicate_query = duplicate_query.where(
        AuditEvidenceLink.finding_id == payload.finding_id
        if payload.finding_id is not None
        else AuditEvidenceLink.finding_id.is_(None)
    )
    duplicate_query = duplicate_query.where(
        AuditEvidenceLink.recommendation_id == payload.recommendation_id
        if payload.recommendation_id is not None
        else AuditEvidenceLink.recommendation_id.is_(None)
    )
    duplicate = await db.scalar(duplicate_query)
    if duplicate is not None:
        raise HTTPException(status_code=409, detail="Cette preuve est déjà rattachée à cet élément d'audit.")

    link = AuditEvidenceLink(
        engagement_id=engagement_id,
        document_id=payload.document_id,
        file_sha256=document.file_sha256,
        finding_id=payload.finding_id,
        recommendation_id=payload.recommendation_id,
        rationale=payload.rationale.strip(),
        created_by_id=current_user.id,
    )
    db.add(link)
    try:
        await db.flush()
        db.add(AuditEvidenceLinkEvent(
            evidence_link_id=link.id,
            sequence_number=1,
            status="linked",
            comment=f"Preuve rattachée : {payload.rationale.strip()}",
            created_by_id=current_user.id,
        ))
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="LINK_AUDIT_EVIDENCE",
            resource="audits",
            resource_id=str(link.id),
            details=f"Document {document.filename} rattaché à la mission {engagement.reference}.",
            request=request,
        )
        await db.commit()
        await db.refresh(link)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Conflit lors du rattachement de la preuve.") from exc
    except Exception:
        await db.rollback()
        raise
    return {
        "id": link.id,
        "engagement_id": link.engagement_id,
        "document_id": link.document_id,
        "finding_id": link.finding_id,
        "recommendation_id": link.recommendation_id,
        "rationale": link.rationale,
        "created_by_id": link.created_by_id,
        "created_at": link.created_at,
        "document_title": document.title,
        "filename": document.filename or "",
        "doc_type": document.doc_type,
        "file_sha256": link.file_sha256,
        "document_integrity_valid": True,
        "current_status": "linked",
    }


@router.get(
    "/evidence/{evidence_link_id}/events",
    response_model=list[AuditEvidenceLinkEventResponse],
)
async def list_audit_evidence_link_events(
    evidence_link_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "read"),
):
    link_result = await db.execute(
        select(AuditEvidenceLink, Document)
        .join(Document, Document.id == AuditEvidenceLink.document_id)
        .where(AuditEvidenceLink.id == evidence_link_id)
    )
    link_row = link_result.first()
    if link_row is None or not can_read_document(current_user, link_row[1]):
        raise HTTPException(status_code=404, detail="Rattachement de preuve introuvable.")
    result = await db.execute(
        select(AuditEvidenceLinkEvent)
        .where(AuditEvidenceLinkEvent.evidence_link_id == evidence_link_id)
        .order_by(AuditEvidenceLinkEvent.sequence_number)
    )
    return result.scalars().all()


@router.post(
    "/evidence/{evidence_link_id}/events",
    response_model=AuditEvidenceLinkEventResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_audit_evidence_link_event(
    evidence_link_id: UUID,
    payload: AuditEvidenceLinkEventCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("audits", "manage_evidence"),
):
    link = await db.scalar(
        select(AuditEvidenceLink)
        .where(AuditEvidenceLink.id == evidence_link_id)
        .with_for_update()
    )
    if link is None:
        raise HTTPException(status_code=404, detail="Rattachement de preuve introuvable.")
    latest = await db.scalar(
        select(AuditEvidenceLinkEvent)
        .where(AuditEvidenceLinkEvent.evidence_link_id == evidence_link_id)
        .order_by(AuditEvidenceLinkEvent.sequence_number.desc())
        .limit(1)
    )
    allowed = {"linked": {"revoked"}, "revoked": {"linked"}}
    if latest is None or payload.status not in allowed.get(latest.status, set()):
        raise HTTPException(
            status_code=409,
            detail=f"Transition impossible depuis '{latest.status if latest else 'unknown'}'.",
        )
    if payload.status == "linked":
        document = await db.scalar(
            select(Document).where(Document.id == link.document_id).with_for_update()
        )
        if (
            document is None
            or not can_read_document(current_user, document)
            or not document_integrity_valid(document)
            or document.file_sha256 != link.file_sha256
        ):
            raise HTTPException(
                status_code=409,
                detail="La preuve source a changé ou n'est plus intègre ; le rattachement ne peut pas être rétabli.",
            )
    next_sequence = await db.scalar(
        select(func.coalesce(func.max(AuditEvidenceLinkEvent.sequence_number), 0) + 1)
        .where(AuditEvidenceLinkEvent.evidence_link_id == evidence_link_id)
    )
    event = AuditEvidenceLinkEvent(
        evidence_link_id=evidence_link_id,
        sequence_number=next_sequence,
        status=payload.status,
        comment=payload.comment.strip(),
        created_by_id=current_user.id,
    )
    db.add(event)
    try:
        await db.flush()
        await enqueue_audit_event(
            db,
            user_email=current_user.email,
            action="UPDATE_AUDIT_EVIDENCE_LINK",
            resource="audits",
            resource_id=str(evidence_link_id),
            details=f"Preuve {link.document_id}: {latest.status} → {payload.status}. {payload.comment.strip()}",
            request=request,
        )
        await db.commit()
        await db.refresh(event)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Conflit lors de l'historisation du rattachement.") from exc
    except Exception:
        await db.rollback()
        raise
    return event
