"""Lean SQLite store for versioned documents, ledgers, runs, provenance, HITL, and ground truth."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

DEFAULT_DB_PATH = Path.home() / ".local" / "share" / "scope3-harness" / "scope3_v2.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS projects (
    project_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'default',
    config_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    document_id TEXT PRIMARY KEY,
    sha256 TEXT NOT NULL,
    filename TEXT NOT NULL,
    source_path TEXT NOT NULL,
    media_type TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'unknown',
    parser_name TEXT NOT NULL,
    parser_version TEXT NOT NULL,
    parse_version INTEGER NOT NULL DEFAULT 1,
    parsed_json TEXT NOT NULL,
    chart_findings_json TEXT NOT NULL DEFAULT '[]',
    provenance_json TEXT NOT NULL DEFAULT '{}',
    ingested_at TEXT NOT NULL,
    UNIQUE(sha256, parser_name, parser_version)
);

CREATE TABLE IF NOT EXISTS ledger_items (
    item_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    source_file TEXT NOT NULL,
    row_number INTEGER NOT NULL,
    description TEXT NOT NULL,
    supplier TEXT,
    purchase_date TEXT,
    quantity TEXT,
    unit TEXT,
    unit_price TEXT,
    total_price TEXT,
    currency TEXT DEFAULT 'USD',
    eeio_sector TEXT,
    linked_document_id TEXT,
    raw_json TEXT NOT NULL DEFAULT '{}',
    provenance_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    mode TEXT NOT NULL,
    model_tier TEXT NOT NULL DEFAULT 'default',
    model_provider TEXT NOT NULL DEFAULT 'offline',
    model_id TEXT NOT NULL DEFAULT 'offline-mock',
    skill_id TEXT,
    skill_version TEXT,
    skill_sha256 TEXT,
    status TEXT NOT NULL DEFAULT 'running',
    summary_json TEXT NOT NULL DEFAULT '{}',
    started_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS extractions (
    extraction_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    ledger_item_id TEXT,
    skill_id TEXT NOT NULL,
    skill_sha256 TEXT NOT NULL,
    model_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    provenance_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS judgements (
    judgement_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    extraction_id TEXT NOT NULL,
    passed INTEGER NOT NULL,
    triage_state TEXT NOT NULL,
    theta TEXT NOT NULL,
    provenance_complete INTEGER NOT NULL,
    reasons_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS calculations (
    calc_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    ledger_item_id TEXT NOT NULL,
    method TEXT NOT NULL,
    scope_category TEXT NOT NULL,
    total_kg_co2e TEXT NOT NULL,
    total_t_co2e TEXT NOT NULL,
    unit_conversion_json TEXT NOT NULL DEFAULT '{}',
    trace_json TEXT NOT NULL DEFAULT '{}',
    provenance_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS hitl_reviews (
    review_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    ledger_item_id TEXT,
    extraction_id TEXT,
    reviewer TEXT NOT NULL,
    action TEXT NOT NULL,
    override_json TEXT NOT NULL DEFAULT '{}',
    rationale TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ground_truth (
    gt_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL UNIQUE,
    annotator TEXT NOT NULL,
    category TEXT NOT NULL,
    expected_json TEXT NOT NULL,
    notes TEXT DEFAULT '',
    updated_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _dumps(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


class HarnessDB:
    """Simple, self-contained SQLite persistence for Scope 3 v2."""

    def __init__(self, path: Path | str = DEFAULT_DB_PATH) -> None:
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(SCHEMA_SQL)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # -- Projects --
    def upsert_project(
        self,
        *,
        project_id: str | None = None,
        name: str,
        mode: str = "default",
        config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        pid = project_id or "default"
        now = _now()
        cfg = config or {}
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT created_at FROM projects WHERE project_id = ?", (pid,)
            ).fetchone()
            created_at = str(existing["created_at"]) if existing else now
            conn.execute(
                """
                INSERT INTO projects (project_id, name, mode, config_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET
                    name = excluded.name,
                    mode = excluded.mode,
                    config_json = excluded.config_json,
                    updated_at = excluded.updated_at
                """,
                (pid, name, mode, _dumps(cfg), created_at, now),
            )
        return self.get_project(pid)  # type: ignore[return-value]

    def get_project(self, project_id: str = "default") -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
        if not row:
            return None
        data = dict(row)
        data["config"] = json.loads(data.pop("config_json"))
        return data

    # -- Documents (versioned by sha256 + parser) --
    def get_document_by_hash(
        self, sha256: str, parser_name: str, parser_version: str
    ) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM documents
                WHERE sha256 = ? AND parser_name = ? AND parser_version = ?
                """,
                (sha256, parser_name, parser_version),
            ).fetchone()
        return self._decode_doc(row) if row else None

    def find_cached_document(
        self, sha256: str, parser_name: str | None = None
    ) -> dict[str, Any] | None:
        """Fast indexed lookup avoiding deserializing unrelated documents."""
        with self._connect() as conn:
            if parser_name:
                row = conn.execute(
                    """
                    SELECT * FROM documents
                    WHERE sha256 = ? AND parser_name = ?
                    ORDER BY parse_version DESC LIMIT 1
                    """,
                    (sha256, parser_name),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT * FROM documents
                    WHERE sha256 = ?
                    ORDER BY parse_version DESC LIMIT 1
                    """,
                    (sha256,),
                ).fetchone()
        return self._decode_doc(row) if row else None

    def get_document(self, document_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM documents WHERE document_id = ?", (document_id,)
            ).fetchone()
            if not row:
                row = conn.execute(
                    "SELECT * FROM documents WHERE filename = ? ORDER BY ingested_at DESC LIMIT 1",
                    (document_id,),
                ).fetchone()
        return self._decode_doc(row) if row else None

    def upsert_document(
        self,
        *,
        document_id: str,
        sha256: str,
        filename: str,
        source_path: str,
        media_type: str,
        category: str,
        parser_name: str,
        parser_version: str,
        parsed: dict[str, Any],
        chart_findings: list[dict[str, Any]] | None = None,
        provenance: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], bool]:
        existing = self.get_document_by_hash(sha256, parser_name, parser_version)
        if existing is not None:
            return existing, False
        now = _now()
        with self._connect() as conn:
            prior = conn.execute(
                "SELECT MAX(parse_version) AS max_v FROM documents WHERE sha256 = ?", (sha256,)
            ).fetchone()
            parse_version = int(prior["max_v"] or 0) + 1
            conn.execute(
                """
                INSERT OR REPLACE INTO documents (
                    document_id, sha256, filename, source_path, media_type, category,
                    parser_name, parser_version, parse_version, parsed_json,
                    chart_findings_json, provenance_json, ingested_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    document_id,
                    sha256,
                    filename,
                    source_path,
                    media_type,
                    category,
                    parser_name,
                    parser_version,
                    parse_version,
                    _dumps(parsed),
                    _dumps(chart_findings or []),
                    _dumps(provenance or {}),
                    now,
                ),
            )
        return self.get_document(document_id), True  # type: ignore[return-value]

    def update_document_vlm(
        self,
        document_id: str,
        *,
        parsed: dict[str, Any],
        chart_findings: list[dict[str, Any]],
        provenance: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Persist VLM chart findings and derived_tables onto an existing cached document."""
        with self._connect() as conn:
            if provenance is not None:
                conn.execute(
                    """
                    UPDATE documents
                    SET parsed_json = ?, chart_findings_json = ?, provenance_json = ?
                    WHERE document_id = ?
                    """,
                    (_dumps(parsed), _dumps(chart_findings), _dumps(provenance), document_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE documents
                    SET parsed_json = ?, chart_findings_json = ?
                    WHERE document_id = ?
                    """,
                    (_dumps(parsed), _dumps(chart_findings), document_id),
                )
        return self.get_document(document_id)

    def list_documents(self, *, include_parsed: bool = True) -> list[dict[str, Any]]:
        cols = (
            "*"
            if include_parsed
            else (
                "document_id, sha256, filename, source_path, media_type, category, "
                "parser_name, parser_version, parse_version, chart_findings_json, provenance_json, ingested_at"
            )
        )
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT {cols} FROM documents ORDER BY ingested_at DESC"
            ).fetchall()
        if include_parsed:
            return [self._decode_doc(r) for r in rows]
        out = []
        for r in rows:
            d = dict(r)
            d["chart_findings"] = json.loads(d.pop("chart_findings_json"))
            d["provenance"] = json.loads(d.pop("provenance_json"))
            out.append(d)
        return out

    def update_document_category(self, document_id: str, category: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE documents SET category = ? WHERE document_id = ?", (category, document_id)
            )

    @staticmethod
    def _decode_doc(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["parsed"] = json.loads(data.pop("parsed_json"))
        data["chart_findings"] = json.loads(data.pop("chart_findings_json"))
        data["provenance"] = json.loads(data.pop("provenance_json"))
        return data

    # -- Ledger Items --
    def replace_ledger_items(self, project_id: str, items: list[dict[str, Any]]) -> int:
        now = _now()
        with self._connect() as conn:
            conn.execute("DELETE FROM ledger_items WHERE project_id = ?", (project_id,))
            for item in items:
                conn.execute(
                    """
                    INSERT INTO ledger_items (
                        item_id, project_id, source_file, row_number, description, supplier,
                        purchase_date, quantity, unit, unit_price, total_price, currency,
                        eeio_sector, linked_document_id, raw_json, provenance_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(item["item_id"]),
                        project_id,
                        str(item["source_file"]),
                        int(item["row_number"]),
                        str(item["description"]),
                        item.get("supplier"),
                        item.get("purchase_date"),
                        str(item["quantity"]) if item.get("quantity") is not None else None,
                        item.get("unit"),
                        str(item["unit_price"]) if item.get("unit_price") is not None else None,
                        str(item["total_price"]) if item.get("total_price") is not None else None,
                        item.get("currency") or "USD",
                        item.get("eeio_sector"),
                        item.get("linked_document_id"),
                        _dumps(item.get("raw", {})),
                        _dumps(item.get("provenance", {})),
                        now,
                    ),
                )
        return len(items)

    def list_ledger_items(self, project_id: str = "default") -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM ledger_items WHERE project_id = ? ORDER BY row_number ASC",
                (project_id,),
            ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["raw"] = json.loads(d.pop("raw_json"))
            d["provenance"] = json.loads(d.pop("provenance_json"))
            result.append(d)
        return result

    def link_ledger_item_document(self, item_id: str, document_id: str | None) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE ledger_items SET linked_document_id = ? WHERE item_id = ?",
                (document_id, item_id),
            )

    # -- Runs, Extractions, Judgements, Calculations --
    def create_run(
        self,
        *,
        project_id: str = "default",
        mode: str = "default",
        model_tier: str = "default",
        model_provider: str = "offline",
        model_id: str = "offline-mock",
        skill_id: str | None = None,
        skill_version: str | None = None,
        skill_sha256: str | None = None,
    ) -> str:
        run_id = f"run-{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}-{uuid4().hex[:6]}"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO runs (
                    run_id, project_id, mode, model_tier, model_provider, model_id,
                    skill_id, skill_version, skill_sha256, status, summary_json, started_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'running', '{}', ?)
                """,
                (
                    run_id,
                    project_id,
                    mode,
                    model_tier,
                    model_provider,
                    model_id,
                    skill_id,
                    skill_version,
                    skill_sha256,
                    _now(),
                ),
            )
        return run_id

    def finish_run(self, run_id: str, status: str, summary: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE runs SET status = ?, summary_json = ?, finished_at = ? WHERE run_id = ?",
                (status, _dumps(summary), _now(), run_id),
            )

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        if not row:
            return None
        data = dict(row)
        data["summary"] = json.loads(data.pop("summary_json"))
        return data

    def update_run_status(
        self,
        run_id: str,
        status: str,
        summary: dict[str, Any] | None = None,
        *,
        clear_finished_at: bool = False,
    ) -> None:
        with self._connect() as conn:
            if summary is not None and clear_finished_at:
                conn.execute(
                    "UPDATE runs SET status = ?, summary_json = ?, finished_at = NULL WHERE run_id = ?",
                    (status, _dumps(summary), run_id),
                )
            elif summary is not None:
                conn.execute(
                    "UPDATE runs SET status = ?, summary_json = ? WHERE run_id = ?",
                    (status, _dumps(summary), run_id),
                )
            elif clear_finished_at:
                conn.execute(
                    "UPDATE runs SET status = ?, finished_at = NULL WHERE run_id = ?",
                    (status, run_id),
                )
            else:
                conn.execute("UPDATE runs SET status = ? WHERE run_id = ?", (status, run_id))

    def list_completed_ledger_item_ids(self, run_id: str) -> set[str]:
        """Return ledger_item_ids already checkpointed in extractions for this run."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT DISTINCT ledger_item_id
                FROM extractions
                WHERE run_id = ? AND ledger_item_id IS NOT NULL
                """,
                (run_id,),
            ).fetchall()
        return {str(r["ledger_item_id"]) for r in rows}

    def list_spend_calculated_item_ids(self, run_id: str) -> set[str]:
        """Return ledger_item_ids that already have a spend_based calculation in this run."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT DISTINCT ledger_item_id
                FROM calculations
                WHERE run_id = ? AND method = 'spend_based'
                """,
                (run_id,),
            ).fetchall()
        return {str(r["ledger_item_id"]) for r in rows}

    def get_run_checkpoint_stats(self, run_id: str) -> dict[str, Any]:
        """Reconstruct cumulative counters and totals for a paused/resumed run from SQLite."""
        with self._connect() as conn:
            calc_rows = conn.execute(
                "SELECT method, total_kg_co2e FROM calculations WHERE run_id = ?",
                (run_id,),
            ).fetchall()
            # Use the latest judgement per extraction so post-calc blocks override initial pass
            jdg_rows = conn.execute(
                """
                SELECT j.passed
                FROM judgements j
                INNER JOIN (
                    SELECT extraction_id, MAX(rowid) AS max_rowid
                    FROM judgements
                    WHERE run_id = ?
                    GROUP BY extraction_id
                ) latest ON latest.extraction_id = j.extraction_id AND latest.max_rowid = j.rowid
                WHERE j.run_id = ?
                """,
                (run_id, run_id),
            ).fetchall()

        spend_count = 0
        sup_count = 0
        total_spend = Decimal("0")
        total_sup = Decimal("0")
        for row in calc_rows:
            kg = Decimal(str(row["total_kg_co2e"]))
            if row["method"] == "spend_based":
                spend_count += 1
                total_spend += kg
            elif row["method"] == "supplier_specific":
                sup_count += 1
                total_sup += kg
        hitl_count = sum(1 for row in jdg_rows if not bool(row["passed"]))
        return {
            "spend_baseline_calculated": spend_count,
            "supplier_specific_calculated": sup_count,
            "hitl_flagged": hitl_count,
            "total_spend_kg_co2e": total_spend,
            "total_supplier_kg_co2e": total_sup,
        }

    def list_runs(self, project_id: str = "default") -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM runs WHERE project_id = ? ORDER BY started_at DESC", (project_id,)
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["summary"] = json.loads(d.pop("summary_json"))
            out.append(d)
        return out

    def save_extraction(
        self,
        *,
        run_id: str,
        document_id: str,
        ledger_item_id: str | None,
        skill_id: str,
        skill_sha256: str,
        model_id: str,
        payload: dict[str, Any],
        provenance: dict[str, Any],
    ) -> str:
        ext_id = f"ext-{uuid4().hex[:12]}"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO extractions (
                    extraction_id, run_id, document_id, ledger_item_id, skill_id,
                    skill_sha256, model_id, payload_json, provenance_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ext_id,
                    run_id,
                    document_id,
                    ledger_item_id,
                    skill_id,
                    skill_sha256,
                    model_id,
                    _dumps(payload),
                    _dumps(provenance),
                    _now(),
                ),
            )
        return ext_id

    def save_judgement(
        self,
        *,
        run_id: str,
        extraction_id: str,
        passed: bool,
        triage_state: str,
        theta: str,
        provenance_complete: bool,
        reasons: list[str],
    ) -> str:
        jid = f"jdg-{uuid4().hex[:12]}"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO judgements (
                    judgement_id, run_id, extraction_id, passed, triage_state,
                    theta, provenance_complete, reasons_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    jid,
                    run_id,
                    extraction_id,
                    int(passed),
                    triage_state,
                    theta,
                    int(provenance_complete),
                    _dumps(reasons),
                    _now(),
                ),
            )
        return jid

    def save_calculation(
        self,
        *,
        run_id: str,
        ledger_item_id: str,
        method: str,
        scope_category: str,
        total_kg_co2e: str,
        total_t_co2e: str,
        unit_conversion: dict[str, Any],
        trace: dict[str, Any],
        provenance: dict[str, Any],
    ) -> str:
        cid = f"calc-{uuid4().hex[:12]}"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO calculations (
                    calc_id, run_id, ledger_item_id, method, scope_category,
                    total_kg_co2e, total_t_co2e, unit_conversion_json,
                    trace_json, provenance_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cid,
                    run_id,
                    ledger_item_id,
                    method,
                    scope_category,
                    total_kg_co2e,
                    total_t_co2e,
                    _dumps(unit_conversion),
                    _dumps(trace),
                    _dumps(provenance),
                    _now(),
                ),
            )
        return cid

    def list_run_extractions(self, run_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT e.*, j.passed, j.triage_state, j.theta,
                       j.provenance_complete, j.reasons_json
                FROM extractions e
                LEFT JOIN (
                    SELECT j1.*
                    FROM judgements j1
                    INNER JOIN (
                        SELECT extraction_id, MAX(rowid) AS max_rowid
                        FROM judgements
                        WHERE run_id = ?
                        GROUP BY extraction_id
                    ) latest ON latest.extraction_id = j1.extraction_id AND latest.max_rowid = j1.rowid
                ) j ON j.extraction_id = e.extraction_id
                WHERE e.run_id = ?
                ORDER BY e.created_at ASC
                """,
                (run_id, run_id),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["payload"] = json.loads(d.pop("payload_json"))
            d["provenance"] = json.loads(d.pop("provenance_json"))
            d["reasons"] = json.loads(d.pop("reasons_json") or "[]")
            out.append(d)
        return out

    def list_run_calculations(self, run_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM calculations WHERE run_id = ? ORDER BY created_at ASC", (run_id,)
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["unit_conversion"] = json.loads(d.pop("unit_conversion_json"))
            d["trace"] = json.loads(d.pop("trace_json"))
            d["provenance"] = json.loads(d.pop("provenance_json"))
            out.append(d)
        return out

    # -- HITL & Ground Truth --
    def save_hitl_review(
        self,
        *,
        run_id: str,
        ledger_item_id: str | None,
        extraction_id: str | None,
        reviewer: str,
        action: str,
        override: dict[str, Any],
        rationale: str,
    ) -> str:
        rid = f"hitl-{uuid4().hex[:12]}"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO hitl_reviews (
                    review_id, run_id, ledger_item_id, extraction_id,
                    reviewer, action, override_json, rationale, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    run_id,
                    ledger_item_id,
                    extraction_id,
                    reviewer,
                    action,
                    _dumps(override),
                    rationale,
                    _now(),
                ),
            )
        return rid

    def list_hitl_reviews(self, run_id: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if run_id:
                rows = conn.execute(
                    "SELECT * FROM hitl_reviews WHERE run_id = ? ORDER BY created_at DESC",
                    (run_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM hitl_reviews ORDER BY created_at DESC"
                ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["override"] = json.loads(d.pop("override_json"))
            out.append(d)
        return out

    def upsert_ground_truth(
        self,
        *,
        document_id: str,
        annotator: str,
        category: str,
        expected: dict[str, Any],
        notes: str = "",
    ) -> str:
        gt_id = f"gt-{uuid4().hex[:10]}"
        now = _now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO ground_truth (gt_id, document_id, annotator, category, expected_json, notes, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(document_id) DO UPDATE SET
                    annotator = excluded.annotator,
                    category = excluded.category,
                    expected_json = excluded.expected_json,
                    notes = excluded.notes,
                    updated_at = excluded.updated_at
                """,
                (gt_id, document_id, annotator, category, _dumps(expected), notes, now),
            )
            row = conn.execute(
                "SELECT gt_id FROM ground_truth WHERE document_id = ?", (document_id,)
            ).fetchone()
        return str(row["gt_id"])

    def list_ground_truth(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM ground_truth ORDER BY updated_at DESC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["expected"] = json.loads(d.pop("expected_json"))
            out.append(d)
        return out
