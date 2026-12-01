# backend/app/api/v1/endpoints/documents.py
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Request
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, delete, or_, and_
from sqlalchemy.exc import IntegrityError
from pydantic import BaseModel, ConfigDict
from typing import List, Optional
import uuid
import hashlib
import re
from datetime import datetime

from app.api.deps import require_permission
from app.core.database import get_db
from app.models.document import Document
from app.models.audit import AuditEvidenceLink
from app.models.document_chunk import DocumentChunk
from app.models.iso_control_evidence import IsoControlEvidence
from app.models.supplier import SupplierAssessment, SupplierContractVersion
from app.models.entity_link import EntityLink, EntityType
from app.services.antivirus import scan_document_bytes, AntivirusUnavailable, MalwareDetected
from app.services.isolated_parser_client import extract_document_text, ParserUnavailable, ParserRejected
from app.models.user import User
from app.services.security_logger import enqueue_audit_event
from app.services.document_access import (
    INTERNAL_DOCUMENT_TYPES, can_read_document, document_classification, document_integrity_valid,
)

# Le service RAG est une dépendance obligatoire : une erreur d'import doit
# empêcher le démarrage plutôt que désactiver silencieusement l'indexation.
from app.services.rag_service import rag_service

router = APIRouter(prefix="/documents", tags=["Gestion Documentaire"])

# Viewer access is limited to employee-facing policy/procedure material. Contracts,
# audit reports and unknown legacy document types fail closed as RESTRICTED.
class DocumentResponse(BaseModel):
    id: str          # String explicite pour éviter les bugs Pydantic v2 stricts
    title: str
    doc_type: str
    classification: str
    filename: str
    version: Optional[str] = None
    author: Optional[str] = None
    file_size_kb: float
    is_indexed: bool
    created_at: str  # ISO String explicite
    
    model_config = ConfigDict(from_attributes=True)


@router.post("/upload", response_model=DocumentResponse, status_code=201)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(..., min_length=1, max_length=200, description="Titre humain du document"),
    doc_type: str = Form(..., min_length=1, max_length=50, description="Type: PSSI, Procedure, Contrat, Audit_Report"),
    version: Optional[str] = Form(None, max_length=20),
    author: Optional[str] = Form(None, max_length=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("documents", "create"),
):
    """
    Uploade un document (PDF/DOCX), extrait son texte et le sauvegarde.
    """
    # Read at most the configured limit plus one byte to avoid unbounded memory use.
    MAX_SIZE_BYTES = 10 * 1024 * 1024
    contents = await file.read(MAX_SIZE_BYTES + 1)
    if not contents:
        raise HTTPException(status_code=400, detail="Fichier vide.")
    if len(contents) > MAX_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="Fichier trop volumineux (Max 10 Mo).")

    raw_filename = (file.filename or "").replace("\\", "/").split("/")[-1]
    safe_filename = re.sub(r"[^A-Za-z0-9._ -]", "_", raw_filename).strip(" .")
    if not safe_filename or len(safe_filename) > 200:
        raise HTTPException(status_code=400, detail="Nom de fichier invalide ou trop long.")
    extension = safe_filename.rsplit(".", 1)[-1].lower() if "." in safe_filename else ""
    if extension not in {"pdf", "docx"}:
        raise HTTPException(status_code=400, detail="Formats autorisés : PDF et DOCX.")

    # Validate file signatures rather than trusting extension or client MIME.
    if extension == "pdf" and not contents.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Signature PDF invalide.")
    if extension == "docx" and not contents.startswith(b"PK"):
        raise HTTPException(status_code=400, detail="Signature DOCX invalide.")

    # Mandatory antivirus gate: no parser, database write or RAG content before a clean verdict.
    try:
        await scan_document_bytes(contents)
    except MalwareDetected as exc:
        raise HTTPException(status_code=422, detail="Fichier malveillant détecté ; dépôt refusé.") from exc
    except AntivirusUnavailable as exc:
        raise HTTPException(status_code=503, detail="Analyse antivirus indisponible ; dépôt refusé par sécurité.") from exc

    try:
        extracted_text, detected_format = await extract_document_text(contents, safe_filename)
    except ParserRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ParserUnavailable as exc:
        raise HTTPException(status_code=503, detail="Service d'extraction indisponible ; dépôt refusé par sécurité.") from exc

    size_kb = int((len(contents) + 1023) / 1024)
    existing_q = await db.execute(
        select(Document).where(
            func.lower(func.btrim(Document.filename)) == safe_filename.lower()
        )
    )
    if existing_q.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Un document portant ce nom existe déjà.")

    # 5. Créer l'objet ORM
    new_doc = Document(
        title=title,
        doc_type=doc_type.strip().upper(), 
        version=version,
        author=author,
        filename=safe_filename,
        content_text=extracted_text,
        file_data=contents, # Stocker le binaire aussi (utile pour download futur)
        file_sha256=hashlib.sha256(contents).hexdigest(),
        owner_id=current_user.id,
        department=(current_user.department or "").strip() or None,
        file_size_kb=size_kb,
        mime_type="application/pdf" if detected_format == "PDF" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        is_indexed=False # Pas encore vectorisé
    )
    
    db.add(new_doc)
    try:
        await db.flush()
        await enqueue_audit_event(
            db, user_email=current_user.email, action="UPLOAD", resource="documents",
            resource_id=str(new_doc.id), details=f"Document uploaded: {safe_filename}",
            event_type="DOCUMENT", request=request,
        )
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Un document portant ce nom existe déjà.",
        ) from exc
    except Exception:
        await db.rollback()
        raise
    await db.refresh(new_doc)
    
    # CONSTRUCTION MANUELLE DE LA RÉPONSE POUR ÉVITER LES BUGS PYDANTIC
    return {
        "id": str(new_doc.id),
        "title": new_doc.title,
        "doc_type": new_doc.doc_type,
        "classification": document_classification(new_doc.doc_type),
        "filename": new_doc.filename,
        "version": new_doc.version,
        "author": new_doc.author,
        "file_size_kb": float(new_doc.file_size_kb or 0),
        "is_indexed": bool(new_doc.is_indexed),
        "created_at": new_doc.created_at.isoformat() if new_doc.created_at else ""
    }


@router.get("/", response_model=List[DocumentResponse])
async def list_documents(
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("documents", "read"),
):
    query = select(Document).order_by(Document.created_at.desc())
    if (current_user.role or "").strip().lower() == "viewer":
        viewer_scope = [
            and_(Document.owner_id.is_(None), Document.department.is_(None)),
        ]
        owner_access = None
        if current_user.id is not None:
            owner_access = Document.owner_id == current_user.id
            viewer_scope.append(owner_access)
        user_department = current_user.department
        if isinstance(user_department, str) and user_department.strip():
            viewer_scope.append(
                func.lower(func.btrim(Document.department))
                == user_department.strip().lower()
            )
        internal_scope = and_(
            func.upper(func.btrim(Document.doc_type)).in_(tuple(INTERNAL_DOCUMENT_TYPES)),
            or_(*viewer_scope),
        )
        query = query.where(or_(owner_access, internal_scope)) if owner_access is not None else query.where(internal_scope)
    result = await db.execute(query)
    docs = result.scalars().all()
    
    # ✅ MAPPING EXPLICITE VERS UN DICTIONNAIRE PYTHON STANDARD
    formatted_docs = []
    for doc in docs:
        formatted_docs.append({
            "id": str(doc.id),
            "title": doc.title,
            "doc_type": doc.doc_type,
            "classification": document_classification(doc.doc_type),
            "filename": doc.filename,
            "version": doc.version,
            "author": doc.author,
            "file_size_kb": float(doc.file_size_kb or 0),
            "is_indexed": bool(doc.is_indexed),
            "created_at": doc.created_at.isoformat() if doc.created_at else ""
        })
        
    return formatted_docs


@router.delete("/{doc_id}", status_code=204)
async def delete_document(
    doc_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("documents", "delete"),
):
    try:
        uid = uuid.UUID(doc_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID invalide")
        
    result = await db.execute(select(Document).where(Document.id == uid).with_for_update())
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document introuvable")
        
    filename = doc.filename
    evidence_result = await db.execute(
        select(IsoControlEvidence).where(IsoControlEvidence.document_id == doc.id)
    )
    linked_evidence = evidence_result.scalars().all()
    if linked_evidence:
        raise HTTPException(
            status_code=409,
            detail="Ce document est utilisé comme preuve ISO. Retirez ses associations de preuve avant de le supprimer.",
        )
    supplier_assessment_evidence_result = await db.execute(
        select(SupplierAssessment.id)
        .where(SupplierAssessment.answers.contains([{"evidence_document_id": str(doc.id)}]))
        .limit(1)
    )
    if supplier_assessment_evidence_result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=409,
            detail="Ce document est utilisé comme preuve dans une évaluation fournisseur. Son historique probant interdit sa suppression.",
        )
    supplier_contract_version_evidence_result = await db.execute(
        select(SupplierContractVersion.id)
        .where(SupplierContractVersion.snapshot.contains({"document_id": str(doc.id)}))
        .limit(1)
    )
    if supplier_contract_version_evidence_result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=409,
            detail="Ce document est référencé dans l'historique d'un contrat fournisseur. Son historique probant interdit sa suppression.",
        )
    audit_evidence_result = await db.execute(
        select(AuditEvidenceLink.id).where(AuditEvidenceLink.document_id == doc.id).limit(1)
    )
    if audit_evidence_result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=409,
            detail="Ce document est référencé dans un dossier d'audit. Son historique probant interdit sa suppression.",
        )
    entity_link_result = await db.execute(
        select(EntityLink.id)
        .where(
            or_(
                and_(
                    EntityLink.source_type == EntityType.DOCUMENT,
                    EntityLink.source_id == doc.id,
                ),
                and_(
                    EntityLink.target_type == EntityType.DOCUMENT,
                    EntityLink.target_id == doc.id,
                ),
            )
        )
        .limit(1)
    )
    if entity_link_result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=409,
            detail="Ce document est référencé par une relation inter-entités. Son historique ne peut pas être supprimé.",
        )
    # Delete child rows in SQL before the parent. Using ORM delete() for each
    # chunk and then deleting the parent can race with the database ON DELETE
    # CASCADE and produce stale-row-count warnings during concurrent cleanup.
    await db.execute(
        delete(DocumentChunk).where(DocumentChunk.document_id == doc.id)
    )
    await db.delete(doc)
    try:
        await db.flush()
        await enqueue_audit_event(
            db, user_email=current_user.email, action="DELETE", resource="documents",
            resource_id=str(uid), details=f"Document deleted: {filename}",
            event_type="DOCUMENT", request=request,
        )
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Conflit lors de la suppression du document.") from exc
    except Exception:
        await db.rollback()
        raise


# ===================================================================
# NOUVEL ENDPOINT : DÉCLENCHEMENT DE L'INDEXATION VECTORIELLE (RAG)
# ===================================================================
@router.post("/{doc_id}/index", status_code=200)
async def trigger_indexation(
    doc_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("documents", "update"),
):
    """
    Déclenche l'indexation vectorielle (RAG) d'un document.
    Le traitement est exécuté de manière synchrone dans cette version; le endpoint retourne 200 après son résultat.
    """
    try:
        uid = uuid.UUID(doc_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID invalide")
        
    # Vérifier existence
    result = await db.execute(select(Document).where(Document.id == uid))
    doc = result.scalar_one_or_none()
    if not doc or not can_read_document(current_user, doc):
        raise HTTPException(status_code=404, detail="Document introuvable")
    if not document_integrity_valid(doc):
        raise HTTPException(
            status_code=409,
            detail="Intégrité du fichier documentaire compromise ou non vérifiable ; indexation bloquée.",
        )
        
    if doc.is_indexed:
         return {"message": "Document déjà indexé.", "status": "completed"}

    # Lancer l'indexation (Attention : Bloquant si gros volume, idéalement Celery/RQ)
    # Pour MVP Dev, on attend le résultat directement.
    try:
        success = await rag_service.index_document(
            db, str(uid), user_email=current_user.email, request=request
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail="Échec de l'indexation documentaire. Vérifiez le service d'embeddings.") from exc
    if success:
        return {"message": f"Indexation réussie pour '{doc.title}'.", "status": "indexed"}
    else:
        raise HTTPException(status_code=500, detail="Échec partiel ou complet de l'indexation.")


@router.get("/{doc_id}/download")
async def download_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("documents", "read"),
):
    """Download the original file after enforcing document-read permission."""
    try:
        uid = uuid.UUID(doc_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID invalide")

    result = await db.execute(select(Document).where(Document.id == uid))
    doc = result.scalar_one_or_none()
    if not doc or not can_read_document(current_user, doc):
        raise HTTPException(status_code=404, detail="Document introuvable")
    if not doc.file_data:
        raise HTTPException(status_code=404, detail="Fichier original indisponible.")
    if not document_integrity_valid(doc):
        raise HTTPException(status_code=409, detail="Intégrité du fichier documentaire compromise. Téléchargement bloqué.")

    # Filenames are sanitized at upload; quote defensively for HTTP headers.
    filename = (doc.filename or "document").replace('"', "_").replace("\\r", "").replace("\\n", "")
    return Response(
        content=doc.file_data,
        media_type=doc.mime_type or "application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )



@router.get("/{doc_id}/preview")
async def preview_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = require_permission("documents", "read"),
):
    """Return a bounded preview of extracted document text."""
    try:
        uid = uuid.UUID(doc_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID invalide")

    result = await db.execute(select(Document).where(Document.id == uid))
    doc = result.scalar_one_or_none()
    if not doc or not can_read_document(current_user, doc):
        raise HTTPException(status_code=404, detail="Document introuvable")

    # When the original binary or a digest is stored, never expose extracted
    # text if the source no longer matches its persisted SHA-256. Legacy
    # text-only records (both fields absent) remain previewable.
    if (doc.file_data is not None or doc.file_sha256) and not document_integrity_valid(doc):
        raise HTTPException(
            status_code=409,
            detail="Intégrité du document compromise ou non vérifiable. Aperçu bloqué.",
        )

    text_content = doc.content_text or ""
    preview_limit = 20_000
    return {
        "id": str(doc.id),
        "title": doc.title,
        "filename": doc.filename,
        "doc_type": doc.doc_type,
        "classification": document_classification(doc.doc_type),
        "version": doc.version,
        "author": doc.author,
        "preview": text_content[:preview_limit],
        "truncated": len(text_content) > preview_limit,
    }
