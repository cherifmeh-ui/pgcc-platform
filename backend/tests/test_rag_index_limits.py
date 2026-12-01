from unittest.mock import AsyncMock, MagicMock
import hashlib

import pytest

from app.services import rag_service


@pytest.mark.asyncio
async def test_index_document_rejects_chunk_count_over_limit(monkeypatch):
    document = MagicMock()
    document.content_text = "text"
    document.file_data = b"%PDF-test"
    document.file_sha256 = hashlib.sha256(document.file_data).hexdigest()
    document.is_indexed = False
    result = MagicMock()
    result.scalar_one_or_none.return_value = document

    db = AsyncMock()
    db.execute.return_value = result

    monkeypatch.setattr(
        rag_service,
        "_split_text",
        lambda text, size, overlap: ["chunk"] * (rag_service.MAX_CHUNKS_PER_DOCUMENT + 1),
    )
    monkeypatch.setattr(rag_service, "_generate_embeddings", AsyncMock())

    with pytest.raises(RuntimeError, match="Document trop volumineux"):
        await rag_service.RAGService.index_document(db, "document-id")

    db.commit.assert_not_awaited()
    rag_service._generate_embeddings.assert_not_awaited()


@pytest.mark.parametrize(
    ("file_data", "file_sha256"),
    [
        (b"%PDF-test", None),
        (b"%PDF-tampered", hashlib.sha256(b"%PDF-original").hexdigest()),
        (None, hashlib.sha256(b"%PDF-original").hexdigest()),
    ],
)
@pytest.mark.asyncio
async def test_index_document_fails_closed_when_source_integrity_is_unverifiable(
    monkeypatch, file_data, file_sha256
):
    document = MagicMock()
    document.content_text = "sensitive extracted text"
    document.file_data = file_data
    document.file_sha256 = file_sha256
    document.is_indexed = False
    result = MagicMock()
    result.scalar_one_or_none.return_value = document

    db = AsyncMock()
    db.execute.return_value = result
    generate = AsyncMock()
    monkeypatch.setattr(rag_service, "_generate_embeddings", generate)

    with pytest.raises(RuntimeError, match="Intégrité du fichier documentaire"):
        await rag_service.RAGService.index_document(db, "document-id")

    generate.assert_not_awaited()
    db.commit.assert_not_awaited()
    db.rollback.assert_awaited_once()
