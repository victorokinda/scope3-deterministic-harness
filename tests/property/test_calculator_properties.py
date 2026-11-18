from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st
from src.calculator.units import convert_activity


@given(st.integers(min_value=0, max_value=10**9))
def test_mass_conversion_round_trip_is_exact(grams: int) -> None:
    value = Decimal(grams)
    assert convert_activity(convert_activity(value, "g", "kg"), "kg", "g") == value
