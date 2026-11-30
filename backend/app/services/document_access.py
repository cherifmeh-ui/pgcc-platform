"""Centralized access and integrity checks for controlled documents."""
from __future__ import annotations

import hashlib
import hmac
from uuid import UUID

from app.models.document import Document
from app.models.user import User

INTERNAL_DOCUMENT_TYPES = frozenset({"PSSI", "PROCEDURE", "REGLEMENT_INTERIEUR"})
PRIVILEGED_DOCUMENT_ROLES = frozenset({"admin", "executive", "auditor"})


def document_classification(doc_type: str | None) -> str:
    normalized = (doc_type or "").strip().upper()
    return "INTERNAL" if normalized in INTERNAL_DOCUMENT_TYPES else "RESTRICTED"


def document_integrity_valid(document: Document) -> bool:
    """Return true only when stored bytes match their persisted SHA-256 digest."""
    if not document.file_data or not document.file_sha256:
        return False
    actual = hashlib.sha256(document.file_data).hexdigest()
    return hmac.compare_digest(actual, document.file_sha256)


def can_read_document(user: User, document: Document) -> bool:
    role = (getattr(user, "role", None) or "").strip().lower()
    if role in PRIVILEGED_DOCUMENT_ROLES:
        return True

    owner_id = getattr(document, "owner_id", None)
    if not isinstance(owner_id, (UUID, str)):
        owner_id = None
    user_id = getattr(user, "id", None)
    if owner_id is not None and user_id is not None and owner_id == user_id:
        return True

    if role != "viewer" or document_classification(document.doc_type) != "INTERNAL":
        return False

    document_department = getattr(document, "department", None)
    if not isinstance(document_department, str):
        document_department = None
    user_department = getattr(user, "department", None)
    if isinstance(document_department, str) and document_department.strip():
        return (
            isinstance(user_department, str)
            and user_department.strip().casefold() == document_department.strip().casefold()
        )

    return document_department is None and owner_id is None
