"""Controlled values shared by contract models."""

from enum import StrEnum


class DocumentCategory(StrEnum):
    CONSTRUCTION_EPD = "construction_epd"
    IT_EQUIPMENT_PCF = "it_equipment_pcf"
    UNKNOWN = "unknown"


class CanonicalUnit(StrEnum):
    KG = "kg"
    G = "g"
    METRIC_TON = "metric_ton"
    M2 = "m^2"
    M3 = "m^3"
    PIECE = "piece"
    LINEAR_METER = "linear_meter"
    KWH = "kWh"
    KG_CO2E = "kg_CO2e"
    METRIC_TON_CO2E = "metric_ton_CO2e"
    UNKNOWN = "unknown"


class GWPIndicator(StrEnum):
    GWP_TOTAL = "GWP-total"
    GWP_FOSSIL = "GWP-fossil"
    GWP_BIOGENIC = "GWP-biogenic"
    GWP_LULUC = "GWP-luluc"
    UNKNOWN = "unknown"
    UNMAPPED = "unmapped"


class LifecycleModule(StrEnum):
    A1 = "A1"
    A2 = "A2"
    A3 = "A3"
    A1_A3 = "A1-A3"
    A4 = "A4"
    A5 = "A5"
    B1 = "B1"
    B2 = "B2"
    B3 = "B3"
    B4 = "B4"
    B5 = "B5"
    B6 = "B6"
    B7 = "B7"
    C1 = "C1"
    C2 = "C2"
    C3 = "C3"
    C4 = "C4"
    D = "D"
    UNKNOWN = "unknown"
    UNMAPPED = "unmapped"


class EpistemicStatus(StrEnum):
    REPORTED = "reported"
    INFERRED_MAPPING = "inferred_mapping"
    REVIEWER_CONFIRMED = "reviewer_confirmed"
    UNKNOWN = "unknown"


class ScopeCategory(StrEnum):
    CATEGORY_1 = "scope3_category_1_purchased_goods_services"
    CATEGORY_2 = "scope3_category_2_capital_goods"
    UNKNOWN = "unknown"


class TriageState(StrEnum):
    NEW = "NEW"
    AUTO_PASSED = "AUTO_PASSED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    BLOCKED = "BLOCKED"
    IN_REVIEW = "IN_REVIEW"
    REVIEWED_APPROVED = "REVIEWED_APPROVED"
    REVIEWED_ABSTAINED = "REVIEWED_ABSTAINED"
    CALCULATED = "CALCULATED"


class CalculationMethod(StrEnum):
    SUPPLIER_SPECIFIC = "supplier_specific"
    HYBRID = "hybrid"
    AVERAGE_DATA = "average_data"
    SPEND_BASED = "spend_based"
    UNKNOWN = "unknown"


class ExceptionCode(StrEnum):
    PARSE_UNSUPPORTED_FORMAT = "PARSE_UNSUPPORTED_FORMAT"
    PARSE_ENCRYPTED_DOCUMENT = "PARSE_ENCRYPTED_DOCUMENT"
    PARSE_FAILED = "PARSE_FAILED"
    OCR_REQUIRED = "OCR_REQUIRED"
    OCR_LOW_CONFIDENCE = "OCR_LOW_CONFIDENCE"
    TABLE_STRUCTURE_UNRELIABLE = "TABLE_STRUCTURE_UNRELIABLE"
    TABLE_CONTINUATION_AMBIGUOUS = "TABLE_CONTINUATION_AMBIGUOUS"
    COORDINATE_INVALID = "COORDINATE_INVALID"
    SOURCE_CHANGED = "SOURCE_CHANGED"
    LEDGER_ROW_INVALID = "LEDGER_ROW_INVALID"
    LEDGER_DUPLICATE_ID = "LEDGER_DUPLICATE_ID"
    ERR_BOUNDARY_INCOMPLETE = "ERR_BOUNDARY_INCOMPLETE"
    ERR_AGGREGATE_CONFLICT = "ERR_AGGREGATE_CONFLICT"
    ERR_VALIDATION = "ERR_VALIDATION"
    ERR_CALCULATION_BLOCKED = "ERR_CALCULATION_BLOCKED"
    ERR_UNIT_UNKNOWN = "ERR_UNIT_UNKNOWN"
    ERR_UNIT_INCOMPATIBLE = "ERR_UNIT_INCOMPATIBLE"
    ERR_BRIDGE_MISSING = "ERR_BRIDGE_MISSING"
    ERR_BRIDGE_AMBIGUOUS = "ERR_BRIDGE_AMBIGUOUS"
    ERR_METHOD_INPUT = "ERR_METHOD_INPUT"
    ERR_CATEGORY_DUPLICATE = "ERR_CATEGORY_DUPLICATE"
    ERR_HYBRID_OVERLAP = "ERR_HYBRID_OVERLAP"
