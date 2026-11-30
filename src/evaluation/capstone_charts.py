"""Publication-grade SVG -> high-DPI PNG Capstone figure generators (zero extra dependencies)."""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any

_TIER_COLORS: dict[str, str] = {
    "frontier": "#1d4ed8",  # Blue 700
    "mid": "#059669",  # Emerald 600
    "midtier": "#059669",
    "budget": "#d97706",  # Amber 600
}
_FALLBACK_PALETTE = ("#1d4ed8", "#059669", "#d97706", "#7c3aed", "#dc2626", "#0891b2")

_FAILURE_COLORS: dict[str, str] = {
    "OMITTED_OR_RASTER_TABLE": "#7c3aed",
    "NO_TOOL_CALLS": "#dc2626",
    "EMPTY_OR_REASONING_STARVATION": "#ea580c",
    "AMBIGUOUS_VARIANT": "#2563eb",
    "MISSING_UNIT_BRIDGE": "#0891b2",
    "CITATION_GROUNDING": "#d97706",
    "MAX_TOKENS_TRUNCATION": "#db2777",
    "OTHER": "#64748b",
}


def _svg_to_png(svg_text: str, out_png: Path, *, dpi: int = 200) -> Path:
    import pymupdf

    out_png.parent.mkdir(parents=True, exist_ok=True)
    doc: Any = pymupdf.open(stream=svg_text.encode("utf-8"), filetype="svg")  # type: ignore[no-untyped-call]
    try:
        pix: Any = doc[0].get_pixmap(dpi=dpi, alpha=False)
        out_png.write_bytes(pix.tobytes("png"))
    finally:
        doc.close()
    return out_png


def _tier_color(tier: str, idx: int) -> str:
    return _TIER_COLORS.get(tier.casefold(), _FALLBACK_PALETTE[idx % len(_FALLBACK_PALETTE)])


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        if val is None or val == "NA":
            return default
        return float(val)
    except Exception:
        return default


def render_cost_accuracy_pareto(tier_rows: list[dict[str, Any]], out_png: Path) -> Path:
    """Scatter plot: Total Run Cost (USD) vs. Overall Extraction F1 (%) with STP callouts."""
    w, h = 760, 420
    ml, mr, mt, mb = 78, 48, 62, 68
    pw, ph = w - ml - mr, h - mt - mb

    costs = [_safe_float(t.get("total_cost_usd")) for t in tier_rows]
    max_cost = max(max(costs, default=0.1) * 1.18, 0.05)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
        '<text x="36" y="30" font-family="DejaVu Sans, sans-serif" font-size="16" font-weight="bold" fill="#0f172a">Cost-Accuracy Pareto Frontier Across Model Tiers</text>',
        '<text x="36" y="48" font-family="DejaVu Sans, sans-serif" font-size="11" fill="#475569">Extraction micro-F1 (%) vs. total billed LLM cost (USD); bubble labels show tier, F1, STP rate, and cost</text>',
    ]

    # Grid & Y ticks (0%..100%)
    for pct in (0, 20, 40, 60, 80, 100):
        y = mt + ph - (pct / 100.0) * ph
        parts.append(
            f'<line x1="{ml}" y1="{y:.1f}" x2="{w - mr}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{ml - 10}" y="{y + 4:.1f}" text-anchor="end" font-family="DejaVu Sans, sans-serif" font-size="10.5" fill="#475569">{pct}%</text>'
        )

    # X ticks (5 steps)
    for i in range(6):
        val = (max_cost * i) / 5.0
        x = ml + (i / 5.0) * pw
        parts.append(
            f'<line x1="{x:.1f}" y1="{mt}" x2="{x:.1f}" y2="{mt + ph}" stroke="#f1f5f9" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{x:.1f}" y="{mt + ph + 18}" text-anchor="middle" font-family="DejaVu Sans, sans-serif" font-size="10.5" fill="#475569">${val:.2f}</text>'
        )

    # Axes
    parts.append(
        f'<line x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt + ph}" stroke="#334155" stroke-width="1.4"/>'
    )
    parts.append(
        f'<line x1="{ml}" y1="{mt + ph}" x2="{w - mr}" y2="{mt + ph}" stroke="#334155" stroke-width="1.4"/>'
    )
    parts.append(
        f'<text x="{ml + pw / 2:.1f}" y="{h - 18}" text-anchor="middle" font-family="DejaVu Sans, sans-serif" font-size="11.5" font-weight="bold" fill="#1e293b">Total Run LLM Cost (USD)</text>'
    )
    parts.append(
        f'<text x="22" y="{mt + ph / 2:.1f}" text-anchor="middle" transform="rotate(-90 22 {mt + ph / 2:.1f})" font-family="DejaVu Sans, sans-serif" font-size="11.5" font-weight="bold" fill="#1e293b">Overall Extraction F1 (%)</text>'
    )

    # Connect sorted points with subtle dashed trend line
    pts: list[tuple[float, float, dict[str, Any], int]] = []
    for idx, tr in enumerate(tier_rows):
        cost = _safe_float(tr.get("total_cost_usd"))
        f1 = _safe_float(tr.get("overall_f1")) * 100.0
        x = ml + (cost / max_cost) * pw
        y = mt + ph - (min(max(f1, 0.0), 100.0) / 100.0) * ph
        pts.append((x, y, tr, idx))

    if len(pts) >= 2:
        ordered = sorted(pts, key=lambda p: p[0])
        poly = " ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in ordered)
        parts.append(
            f'<polyline fill="none" stroke="#94a3b8" stroke-width="1.5" stroke-dasharray="5,4" points="{poly}"/>'
        )

    for x, y, tr, idx in pts:
        tier = str(tr.get("tier", f"tier-{idx + 1}"))
        color = _tier_color(tier, idx)
        f1_pct = _safe_float(tr.get("overall_f1")) * 100.0
        stp_pct = _safe_float(tr.get("stp_rate_pct"))
        cost = _safe_float(tr.get("total_cost_usd"))
        short_model = str(tr.get("model_id", "")).split("/")[-1].replace(":floor", "")
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="9.5" fill="{color}" fill-opacity="0.88" stroke="#ffffff" stroke-width="2"/>'
        )
        # Keep label inside plot bounds
        anchor = "end" if x > ml + pw * 0.65 else "start"
        dx = -14 if anchor == "end" else 14
        ly = max(mt + 18, min(mt + ph - 22, y - 4))
        parts.append(
            f'<text x="{x + dx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-family="DejaVu Sans, sans-serif" font-size="11" font-weight="bold" fill="#0f172a">{escape(tier.upper())} ({escape(short_model[:28])})</text>'
        )
        parts.append(
            f'<text x="{x + dx:.1f}" y="{ly + 14:.1f}" text-anchor="{anchor}" font-family="DejaVu Sans, sans-serif" font-size="10" fill="#475569">F1: {f1_pct:.1f}% | STP: {stp_pct:.0f}% | ${cost:.4f}</text>'
        )

    parts.append("</svg>")
    return _svg_to_png("\n".join(parts), out_png)


def render_category_f1_heatmap(tier_rows: list[dict[str, Any]], out_png: Path) -> Path:
    """Heatmap: Product Category x Model Tier Extraction F1."""
    categories: list[str] = []
    for tr in tier_rows:
        for cat in tr.get("by_category", {}):
            if cat not in categories:
                categories.append(cat)
    # Put all_categories at the bottom if present
    if "all_categories" in categories:
        categories = [c for c in categories if c != "all_categories"] + ["all_categories"]

    n_rows = max(len(categories), 1)
    n_cols = max(len(tier_rows), 1)
    cell_w = max(135, min(200, 480 // n_cols))
    cell_h = 34
    ml, mr, mt, mb = 235, 36, 78, 36
    w = ml + n_cols * cell_w + mr
    h = mt + n_rows * cell_h + mb

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
        '<text x="24" y="28" font-family="DejaVu Sans, sans-serif" font-size="15.5" font-weight="bold" fill="#0f172a">Disaggregated Extraction F1 by Product Category &amp; Model Tier</text>',
        '<text x="24" y="46" font-family="DejaVu Sans, sans-serif" font-size="10.5" fill="#475569">Cells report field-level F1 and provenance pass count; all_categories shows micro-averaged corpus performance</text>',
    ]

    for c_idx, tr in enumerate(tier_rows):
        cx = ml + c_idx * cell_w + cell_w / 2
        tier = str(tr.get("tier", f"tier-{c_idx + 1}")).upper()
        parts.append(
            f'<text x="{cx:.1f}" y="{mt - 12}" text-anchor="middle" font-family="DejaVu Sans, sans-serif" font-size="11.5" font-weight="bold" fill="#1e293b">{escape(tier)}</text>'
        )

    for r_idx, cat in enumerate(categories):
        y = mt + r_idx * cell_h
        is_all = cat == "all_categories"
        weight = "bold" if is_all else "normal"
        label = "ALL CATEGORIES (Micro)" if is_all else cat.replace("_", " ")
        parts.append(
            f'<text x="{ml - 10}" y="{y + cell_h / 2 + 4:.1f}" text-anchor="end" font-family="DejaVu Sans, sans-serif" font-size="10.5" font-weight="{weight}" fill="#1e293b">{escape(label)}</text>'
        )
        for c_idx, tr in enumerate(tier_rows):
            x = ml + c_idx * cell_w
            info = (tr.get("by_category") or {}).get(cat, {})
            f1_raw = info.get("f1", "NA")
            prov = info.get("provenance_pass_rate", "NA")
            if f1_raw == "NA" or f1_raw is None:
                bg = "#f1f5f9"
                fg = "#64748b"
                txt = f"NA ({prov})"
            else:
                val = max(0.0, min(1.0, float(f1_raw)))
                # Smooth red -> amber -> emerald ramp
                if val >= 0.85:
                    bg, fg = "#059669", "#ffffff"
                elif val >= 0.70:
                    bg, fg = "#34d399", "#064e3b"
                elif val >= 0.50:
                    bg, fg = "#fcd34d", "#78350f"
                elif val >= 0.30:
                    bg, fg = "#fb923c", "#7c2d12"
                else:
                    bg, fg = "#f87171", "#7f1d1d"
                txt = f"{val:.3f}  ({prov})"
            stroke = "#0f172a" if is_all else "#ffffff"
            sw = "1.6" if is_all else "2"
            parts.append(
                f'<rect x="{x + 1}" y="{y + 1}" width="{cell_w - 2}" height="{cell_h - 2}" rx="4" fill="{bg}" stroke="{stroke}" stroke-width="{sw}"/>'
            )
            parts.append(
                f'<text x="{x + cell_w / 2:.1f}" y="{y + cell_h / 2 + 4:.1f}" text-anchor="middle" font-family="DejaVu Sans, sans-serif" font-size="10.5" font-weight="{weight}" fill="{fg}">{escape(txt)}</text>'
            )

    parts.append("</svg>")
    return _svg_to_png("\n".join(parts), out_png)


def render_matched_scope_ghg_chart(tier_rows: list[dict[str, Any]], out_png: Path) -> Path:
    """Grouped bar chart: Matched-Subset Spend vs. Supplier-Specific vs. Hybrid Portfolio (t CO2e)."""
    w, h = 760, 420
    ml, mr, mt, mb = 78, 36, 76, 68
    pw, ph = w - ml - mr, h - mt - mb

    max_val = 1.0
    for tr in tier_rows:
        ghg = tr.get("ghg_materiality") or {}
        for k in ("matched_spend_t_co2e", "matched_supplier_t_co2e", "hybrid_portfolio_t_co2e"):
            max_val = max(max_val, _safe_float(ghg.get(k)))
    max_val *= 1.18

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
        '<text x="36" y="28" font-family="DejaVu Sans, sans-serif" font-size="15.5" font-weight="bold" fill="#0f172a">Scope 3 GHG Materiality: Matched-Scope Spend vs. Supplier-Specific</text>',
        '<text x="36" y="46" font-family="DejaVu Sans, sans-serif" font-size="10.5" fill="#475569">Apples-to-apples comparison over verified items only, plus full Hybrid Portfolio total (Supplier + Spend fallback for HITL)</text>',
    ]

    # Legend
    legend = [
        ("#94a3b8", "Matched USEEIO Spend (tCO2e)"),
        ("#1d4ed8", "Matched Supplier-Specific (tCO2e)"),
        ("#059669", "Hybrid Portfolio Total (tCO2e)"),
    ]
    lx = ml
    for col, lbl in legend:
        parts.append(f'<rect x="{lx}" y="54" width="12" height="12" rx="2" fill="{col}"/>')
        parts.append(
            f'<text x="{lx + 16}" y="64" font-family="DejaVu Sans, sans-serif" font-size="10" fill="#334155">{escape(lbl)}</text>'
        )
        lx += 215

    # Y grid
    for i in range(6):
        v = (max_val * i) / 5.0
        y = mt + ph - (i / 5.0) * ph
        parts.append(
            f'<line x1="{ml}" y1="{y:.1f}" x2="{w - mr}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{ml - 10}" y="{y + 4:.1f}" text-anchor="end" font-family="DejaVu Sans, sans-serif" font-size="10" fill="#475569">{v:.0f}</text>'
        )

    parts.append(
        f'<line x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt + ph}" stroke="#334155" stroke-width="1.4"/>'
    )
    parts.append(
        f'<line x1="{ml}" y1="{mt + ph}" x2="{w - mr}" y2="{mt + ph}" stroke="#334155" stroke-width="1.4"/>'
    )
    parts.append(
        f'<text x="20" y="{mt + ph / 2:.1f}" text-anchor="middle" transform="rotate(-90 20 {mt + ph / 2:.1f})" font-family="DejaVu Sans, sans-serif" font-size="11" font-weight="bold" fill="#1e293b">Emissions (t CO2e)</text>'
    )

    n = max(len(tier_rows), 1)
    group_w = pw / n
    bar_w = min(44.0, (group_w * 0.72) / 3.0)
    gap = 6.0

    for idx, tr in enumerate(tier_rows):
        ghg = tr.get("ghg_materiality") or {}
        vals = [
            (_safe_float(ghg.get("matched_spend_t_co2e")), "#94a3b8"),
            (_safe_float(ghg.get("matched_supplier_t_co2e")), "#1d4ed8"),
            (_safe_float(ghg.get("hybrid_portfolio_t_co2e")), "#059669"),
        ]
        gx = ml + idx * group_w + (group_w - (3 * bar_w + 2 * gap)) / 2
        for b_i, (val, col) in enumerate(vals):
            bx = gx + b_i * (bar_w + gap)
            bh = (val / max_val) * ph if max_val > 0 else 0.0
            by = mt + ph - bh
            parts.append(
                f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{max(bh, 1.0):.1f}" rx="3" fill="{col}"/>'
            )
            parts.append(
                f'<text x="{bx + bar_w / 2:.1f}" y="{by - 5:.1f}" text-anchor="middle" font-family="DejaVu Sans, sans-serif" font-size="9.5" fill="#1e293b">{val:.1f}</text>'
            )

        tier_lbl = str(tr.get("tier", f"tier-{idx + 1}")).upper()
        matched_n = int(ghg.get("matched_items", 0))
        total_n = int(tr.get("items_total", 0))
        delta_pct = ghg.get("matched_delta_pct")
        delta_str = f"{float(delta_pct):+.1f}%" if delta_pct is not None and delta_pct != "NA" else "NA"
        cx = ml + idx * group_w + group_w / 2
        parts.append(
            f'<text x="{cx:.1f}" y="{mt + ph + 18}" text-anchor="middle" font-family="DejaVu Sans, sans-serif" font-size="11" font-weight="bold" fill="#0f172a">{escape(tier_lbl)} ({matched_n}/{total_n} matched)</text>'
        )
        parts.append(
            f'<text x="{cx:.1f}" y="{mt + ph + 33}" text-anchor="middle" font-family="DejaVu Sans, sans-serif" font-size="10" fill="#475569">Matched delta: {escape(delta_str)}</text>'
        )

    parts.append("</svg>")
    return _svg_to_png("\n".join(parts), out_png)


def render_hitl_failure_taxonomy_chart(tier_rows: list[dict[str, Any]], out_png: Path) -> Path:
    """Stacked horizontal bar chart of HITL failure causes per tier."""
    all_causes: list[str] = []
    for tr in tier_rows:
        for cause, cnt in (tr.get("hitl_taxonomy") or {}).items():
            if cnt > 0 and cause not in all_causes:
                all_causes.append(cause)
    if not all_causes:
        all_causes = ["NONE"]

    n_tiers = max(len(tier_rows), 1)
    bar_h = 34
    row_gap = 20
    ml, mr, mt, mb = 118, 48, 86, 46
    w = 760
    h = mt + n_tiers * (bar_h + row_gap) + mb
    pw = w - ml - mr

    max_hitl = max(
        (sum((tr.get("hitl_taxonomy") or {}).values()) for tr in tier_rows),
        default=1,
    )
    max_hitl = max(max_hitl, 1)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
        '<text x="28" y="28" font-family="DejaVu Sans, sans-serif" font-size="15.5" font-weight="bold" fill="#0f172a">HITL Escalation Taxonomy by Model Tier</text>',
        '<text x="28" y="46" font-family="DejaVu Sans, sans-serif" font-size="10.5" fill="#475569">Root-cause breakdown of provenance-gated escalations (mutually exclusive primary bucket per flagged item)</text>',
    ]

    # Compact two-row legend
    lx, ly = 28, 56
    for idx, cause in enumerate(all_causes):
        col = _FAILURE_COLORS.get(cause, _FALLBACK_PALETTE[idx % len(_FALLBACK_PALETTE)])
        lbl = cause.replace("_", " ").title()
        if lx + 175 > w - 20:
            lx = 28
            ly += 16
        parts.append(f'<rect x="{lx}" y="{ly}" width="10" height="10" rx="2" fill="{col}"/>')
        parts.append(
            f'<text x="{lx + 14}" y="{ly + 9}" font-family="DejaVu Sans, sans-serif" font-size="9.5" fill="#334155">{escape(lbl)}</text>'
        )
        lx += max(118, len(lbl) * 6 + 26)

    for idx, tr in enumerate(tier_rows):
        y = mt + idx * (bar_h + row_gap)
        tier = str(tr.get("tier", f"tier-{idx + 1}")).upper()
        tax = tr.get("hitl_taxonomy") or {}
        total_f = sum(int(v) for v in tax.values())
        parts.append(
            f'<text x="{ml - 10}" y="{y + bar_h / 2 + 4:.1f}" text-anchor="end" font-family="DejaVu Sans, sans-serif" font-size="11.5" font-weight="bold" fill="#1e293b">{escape(tier)}</text>'
        )
        # Background track
        parts.append(
            f'<rect x="{ml}" y="{y}" width="{pw}" height="{bar_h}" rx="4" fill="#f8fafc" stroke="#e2e8f0" stroke-width="1"/>'
        )
        cur_x = float(ml)
        for c_i, cause in enumerate(all_causes):
            cnt = int(tax.get(cause, 0))
            if cnt <= 0:
                continue
            seg_w = (cnt / max_hitl) * (pw - 42)
            col = _FAILURE_COLORS.get(cause, _FALLBACK_PALETTE[c_i % len(_FALLBACK_PALETTE)])
            parts.append(
                f'<rect x="{cur_x:.1f}" y="{y + 2}" width="{max(seg_w, 4.0):.1f}" height="{bar_h - 4}" rx="3" fill="{col}"/>'
            )
            if seg_w >= 20:
                parts.append(
                    f'<text x="{cur_x + seg_w / 2:.1f}" y="{y + bar_h / 2 + 4:.1f}" text-anchor="middle" font-family="DejaVu Sans, sans-serif" font-size="10.5" font-weight="bold" fill="#ffffff">{cnt}</text>'
                )
            cur_x += seg_w
        parts.append(
            f'<text x="{cur_x + 8:.1f}" y="{y + bar_h / 2 + 4:.1f}" font-family="DejaVu Sans, sans-serif" font-size="10.5" font-weight="bold" fill="#334155">{total_f} HITL</text>'
        )

    parts.append("</svg>")
    return _svg_to_png("\n".join(parts), out_png)


def render_pcfbench_scoring_chart(tier_rows: list[dict[str, Any]], out_png: Path) -> Path:
    """Grouped bar chart of official PCFBench epd.py Within 2x / 5x & Full-Corpus rates per tier."""
    w, h = 760, 435
    ml, mr, mt, mb = 74, 34, 86, 76
    pw, ph = w - ml - mr, h - mt - mb

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
        '<text x="34" y="28" font-family="DejaVu Sans, sans-serif" font-size="15.5" font-weight="bold" fill="#0f172a">Official PCFBench Task 7 Scoring (epd.py) Across Model Tiers</text>',
        '<text x="34" y="46" font-family="DejaVu Sans, sans-serif" font-size="10.5" fill="#475569">Symmetric log2 Within 2x / Within 5x rates (unsnapped kgCO2e/kg); compares evaluated-only vs. full-corpus penalized rates</text>',
    ]

    legend = [
        ("#1d4ed8", "Within 2x (All Extracted)"),
        ("#0891b2", "Within 2x (Full-Corpus)"),
        ("#7c3aed", "Within 5x (All Extracted)"),
        ("#059669", "Within 2x (Verified Only)"),
    ]
    lx = 34
    for col, lbl in legend:
        parts.append(f'<rect x="{lx}" y="58" width="11" height="11" rx="2" fill="{col}"/>')
        parts.append(
            f'<text x="{lx + 15}" y="67" font-family="DejaVu Sans, sans-serif" font-size="9.8" fill="#334155">{escape(lbl)}</text>'
        )
        lx += 176

    # Y grid 0..100%
    for pct in (0, 20, 40, 60, 80, 100):
        y = mt + ph - (pct / 100.0) * ph
        parts.append(
            f'<line x1="{ml}" y1="{y:.1f}" x2="{w - mr}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{ml - 10}" y="{y + 4:.1f}" text-anchor="end" font-family="DejaVu Sans, sans-serif" font-size="10" fill="#475569">{pct}%</text>'
        )

    parts.append(
        f'<line x1="{ml}" y1="{mt}" x2="{ml}" y2="{mt + ph}" stroke="#334155" stroke-width="1.4"/>'
    )
    parts.append(
        f'<line x1="{ml}" y1="{mt + ph}" x2="{w - mr}" y2="{mt + ph}" stroke="#334155" stroke-width="1.4"/>'
    )
    parts.append(
        f'<text x="20" y="{mt + ph / 2:.1f}" text-anchor="middle" transform="rotate(-90 20 {mt + ph / 2:.1f})" font-family="DejaVu Sans, sans-serif" font-size="11" font-weight="bold" fill="#1e293b">Score (%)</text>'
    )

    n = max(len(tier_rows), 1)
    group_w = pw / n
    bar_w = min(36.0, (group_w * 0.76) / 4.0)
    gap = 5.0

    for idx, tr in enumerate(tier_rows):
        pcf = tr.get("pcfbench_scoring") or {}
        all_s = pcf.get("all_extracted") or {}
        ver_s = pcf.get("verified_only") or {}

        vals = [
            (_safe_float(all_s.get("within_2x")) * 100.0, "#1d4ed8", all_s.get("within_2x") is not None),
            (
                _safe_float(all_s.get("within_2x_full_corpus")) * 100.0,
                "#0891b2",
                all_s.get("within_2x_full_corpus") is not None,
            ),
            (_safe_float(all_s.get("within_5x")) * 100.0, "#7c3aed", all_s.get("within_5x") is not None),
            (_safe_float(ver_s.get("within_2x")) * 100.0, "#059669", ver_s.get("within_2x") is not None),
        ]
        gx = ml + idx * group_w + (group_w - (4 * bar_w + 3 * gap)) / 2
        for b_i, (val, col, has_val) in enumerate(vals):
            bx = gx + b_i * (bar_w + gap)
            clamped = min(max(val, 0.0), 100.0) if has_val else 0.0
            bh = (clamped / 100.0) * ph
            by = mt + ph - bh
            parts.append(
                f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{max(bh, 1.0):.1f}" rx="3" fill="{col}" fill-opacity="{0.92 if has_val else 0.2}"/>'
            )
            lbl_txt = f"{clamped:.0f}%" if has_val else "NA"
            parts.append(
                f'<text x="{bx + bar_w / 2:.1f}" y="{by - 5:.1f}" text-anchor="middle" font-family="DejaVu Sans, sans-serif" font-size="9.2" fill="#1e293b">{lbl_txt}</text>'
            )

        tier_lbl = str(tr.get("tier", f"tier-{idx + 1}")).upper()
        n_scored = int(all_s.get("scored_items", 0))
        n_tot = int(all_s.get("total_items", 0))
        cov_pct = _safe_float(all_s.get("coverage_pct"))
        med_raw = all_s.get("median_abs_re")
        med_str = f"{float(med_raw) * 100.0:.2f}%" if med_raw is not None else "NA"
        ver_n = int(ver_s.get("scored_items", 0))
        cx = ml + idx * group_w + group_w / 2
        parts.append(
            f'<text x="{cx:.1f}" y="{mt + ph + 18}" text-anchor="middle" font-family="DejaVu Sans, sans-serif" font-size="11" font-weight="bold" fill="#0f172a">{escape(tier_lbl)}</text>'
        )
        parts.append(
            f'<text x="{cx:.1f}" y="{mt + ph + 33}" text-anchor="middle" font-family="DejaVu Sans, sans-serif" font-size="9.6" fill="#475569">Cov: {n_scored}/{n_tot} ({cov_pct:.0f}%) | Ver: {ver_n}/{n_tot}</text>'
        )
        parts.append(
            f'<text x="{cx:.1f}" y="{mt + ph + 47}" text-anchor="middle" font-family="DejaVu Sans, sans-serif" font-size="9.6" fill="#475569">Med |RE|: {escape(med_str)}</text>'
        )

    parts.append("</svg>")
    return _svg_to_png("\n".join(parts), out_png)


def generate_all_capstone_figures(
    tier_rows: list[dict[str, Any]], output_dir: Path
) -> dict[str, str]:
    """Render all 5 publication-grade PNG figures under output_dir/figures/."""
    fig_dir = output_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    generated: dict[str, str] = {}
    chart_specs = [
        ("cost_accuracy_pareto", "tier_cost_accuracy_pareto.png", render_cost_accuracy_pareto),
        ("pcfbench_scoring", "pcfbench_scoring_comparison.png", render_pcfbench_scoring_chart),
        ("category_f1_heatmap", "category_tier_f1_heatmap.png", render_category_f1_heatmap),
        ("matched_scope_ghg", "matched_scope_ghg_materiality.png", render_matched_scope_ghg_chart),
        ("hitl_failure_taxonomy", "hitl_failure_taxonomy.png", render_hitl_failure_taxonomy_chart),
    ]
    for key, fname, fn in chart_specs:
        path = fn(tier_rows, fig_dir / fname)
        generated[key] = str(path)
    return generated
