"""Transparent retrieval segmentation; segments do not validate source claims."""

import re
from dataclasses import dataclass

from .parsers import LayoutBlock


@dataclass(frozen=True)
class Section:
    kind: str
    block_ids: tuple[str, ...]
    text: str
    epistemic_note: str = "segmentation_only_not_claim_verification"


_PATTERNS: dict[str, tuple[str, ...]] = {
    "product_identity": (r"product|manufacturer|model|sku|variant",),
    "declared_unit": (r"declared unit|functional unit",),
    "conversion_properties": (r"density|grammage|mass per|kg\s*/\s*m",),
    "lcia_pcf_values": (r"gwp|co2e|climate change|carbon footprint|impact results",),
    "method_scenario_boundary": (
        r"methodology|scenario|system boundary|lifecycle|life cycle|a1.?a3",
    ),
    "validity": (r"valid until|validity|publication date|expiry",),
    "metadata": (r"program operator|epd number|report id|standard|version",),
}


def segment_sections(blocks: tuple[LayoutBlock, ...] | list[LayoutBlock]) -> tuple[Section, ...]:
    grouped: dict[str, list[LayoutBlock]] = {key: [] for key in _PATTERNS}
    for block in blocks:
        value = block.text.casefold()
        for kind, patterns in _PATTERNS.items():
            if any(re.search(pattern, value) for pattern in patterns):
                grouped[kind].append(block)
    return tuple(
        Section(
            kind, tuple(block.block_id for block in items), "\n".join(item.text for item in items)
        )
        for kind, items in grouped.items()
        if items
    )
