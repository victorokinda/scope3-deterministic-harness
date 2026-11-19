"""Immutable local document registry and content-addressed artifact store."""

from __future__ import annotations

import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

from ..exceptions import ContractError, ExceptionMetadata
from ..models.enums import ExceptionCode
from ..models.ingestion import DocumentRegistry
from .fingerprint import sha256_file


class DocumentRegistryStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = root / "registry.sqlite3"
        with sqlite3.connect(self.db_path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS documents (sha256 TEXT PRIMARY KEY, "
                "document_id TEXT NOT NULL, record_json TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS intake_events (event_id TEXT PRIMARY KEY, "
                "sha256 TEXT NOT NULL, received_at TEXT NOT NULL)"
            )

    def register(
        self,
        path: Path,
        *,
        media_type: str,
        document_category: str = "unknown",
        source_uri: str | None = None,
        upload_actor: str | None = "local_import",
        parser_name: str = "unparsed",
        parser_version: str = "unparsed",
    ) -> tuple[DocumentRegistry, bool]:
        digest = sha256_file(path)
        document_id = str(uuid5(NAMESPACE_URL, f"scope3-document:{digest}"))
        record = DocumentRegistry(
            document_id=document_id,
            sha256=digest,
            original_filename=path.name,
            media_type=media_type,
            byte_length=path.stat().st_size,
            ingested_at=datetime.now(UTC),
            source_uri=source_uri,
            upload_actor=upload_actor,
            document_category=document_category,
            parser_name=parser_name,
            parser_version=parser_version,
            parse_status="registered",
            artifact_uri=f"sha256/{digest}/source/{path.name}",
        )
        with sqlite3.connect(self.db_path) as db:
            existing = db.execute(
                "SELECT record_json FROM documents WHERE sha256=?", (digest,)
            ).fetchone()
            created = existing is None
            if created:
                destination = self.root / "sha256" / digest / "source" / path.name
                destination.parent.mkdir(parents=True, exist_ok=True)
                if not destination.exists():
                    shutil.copyfile(path, destination)
                if sha256_file(destination) != digest:
                    destination.unlink(missing_ok=True)
                    raise ContractError(
                        ExceptionMetadata(
                            ExceptionCode.SOURCE_CHANGED,
                            "Source bytes changed while being registered.",
                            (str(path),),
                            True,
                            "Retry ingestion from a stable source file.",
                        )
                    )
                db.execute(
                    "INSERT INTO documents VALUES (?, ?, ?)",
                    (digest, document_id, record.model_dump_json()),
                )
            else:
                record = DocumentRegistry.model_validate_json(existing[0])
            db.execute(
                "INSERT INTO intake_events VALUES (?, ?, ?)",
                (str(uuid4()), digest, datetime.now(UTC).isoformat()),
            )
        return record, created

    def get_by_hash(self, digest: str) -> DocumentRegistry | None:
        with sqlite3.connect(self.db_path) as db:
            result = db.execute(
                "SELECT record_json FROM documents WHERE sha256=?", (digest,)
            ).fetchone()
        return DocumentRegistry.model_validate_json(result[0]) if result else None

    def source_path(self, record: DocumentRegistry) -> Path:
        """Resolve the immutable registered copy used by parsers."""
        path = self.root / record.artifact_uri
        if not path.is_file() or sha256_file(path) != record.sha256:
            raise ContractError(
                ExceptionMetadata(
                    ExceptionCode.SOURCE_CHANGED,
                    "Registered source bytes are missing or no longer match their hash.",
                    (record.document_id,),
                    False,
                    "Restore the content-addressed source from a verified copy.",
                )
            )
        return path
