"""Testy doboru faktur i sum miesięcznych do statystyk (dane fikcyjne)."""
import logging
from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest

from custom_components.pgnig_sensor.statistics import (
    async_import_invoice_statistics,
    calendar_date,
    cumulative_rows,
    dominant_month,
    invoice_month,
    monthly_changes,
)
from tests.conftest import make_invoice


def _inv(number, start, end, date_, gross=100.0, wear_m3=10.0, **kw):
    # Pełne daty z czasem i Z, tak jak w odpowiedzi eBOK.
    def t(d):
        return None if d is None else f"{d}T00:00:00.000000Z"

    return make_invoice(number, date=t(date_), start=t(start), end=t(end),
                        gross=gross, wear_m3=wear_m3, **kw)


def test_calendar_date_takes_the_calendar_day():
    assert calendar_date("2025-03-01T00:00:00.000000Z") == date(2025, 3, 1)
    assert calendar_date("2025-03-01") == date(2025, 3, 1)
    assert calendar_date(None) is None
    assert calendar_date("bzdura") is None
    assert calendar_date(20250301) is None


def test_period_shifted_by_a_day_goes_to_its_main_month():
    assert dominant_month(date(2025, 3, 2), date(2025, 4, 1)) == date(2025, 3, 1)


def test_quarter_tie_goes_to_the_later_month():
    # Styczeń 31 dni, luty 28, marzec 31.
    assert dominant_month(date(2025, 1, 1), date(2025, 3, 31)) == date(2025, 3, 1)
    assert dominant_month(date(2025, 4, 16), date(2025, 5, 15)) == date(2025, 5, 1)


def test_period_across_new_year():
    assert dominant_month(date(2025, 12, 20), date(2026, 1, 31)) == date(2026, 1, 1)


async def test_utc_dates_keep_their_day_in_a_negative_zone(hass):
    await hass.config.async_set_time_zone("America/New_York")
    # Po przeliczeniu na UTC-5 kwiecień miałby 16 dni i wygrałby.
    inv = _inv("FV/1", "2025-04-16", "2025-05-16", "2025-05-20")
    assert invoice_month(inv) == date(2025, 5, 1)


@pytest.mark.parametrize("start,end", [(None, None), ("2025-03-31", "2025-03-01")])
def test_no_readable_period_is_month_before_issue(start, end):
    assert invoice_month(_inv("FV/2", start, end, "2025-11-20")) == date(2025, 10, 1)
    assert invoice_month(_inv("FV/3", start, end, "2026-01-05")) == date(2025, 12, 1)


@pytest.mark.parametrize("flag", ["Correction", "IsCreditNote", "IsInterestNote"])
def test_adjustment_with_period_is_month_before_issue(flag):
    inv = _inv("KOR/1", "2025-03-01", "2025-03-31", "2025-11-20", **{flag: True})
    assert invoice_month(inv) == date(2025, 10, 1)


def test_no_date_and_no_period_is_skipped():
    assert invoice_month(_inv("FV/4", None, None, None)) is None
    assert invoice_month(_inv("KOR/2", "2025-03-01", "2025-03-31", None, Correction=True)) is None


@pytest.mark.parametrize("flag", ["IsInsurancePolicy", "IsLawyerAgreement",
    "IsPersonalSecurityAgreement", "IsHomeAssistant", "IsVirtualSafe", "IsAdditionalAgreement"])
def test_additional_product_is_skipped(agreements, flag):
    inv = _inv("POL/1", "2025-03-01", "2025-03-31", "2025-04-02", **{flag: True})
    assert monthly_changes([inv], agreements) == ({}, {})


def test_correction_and_credit_note_reduce_their_months(agreements):
    march = _inv("FV/5", "2025-03-01", "2025-03-31", "2025-04-02", gross=300.0, wear_m3=100.0)
    corr = _inv("KOR/3", None, None, "2025-04-10", gross=-50.0, wear_m3=-10.0, Correction=True)
    credit = _inv("NU/1", None, None, "2025-05-05", gross=-20.0, wear_m3=0.0, Wear=0.0, IsCreditNote=True)
    amounts, gas = monthly_changes([march, corr, credit], agreements)
    assert amounts == {date(2025, 3, 1): 250.0, date(2025, 4, 1): -20.0}
    assert gas == {date(2025, 3, 1): 90.0}


def test_interest_note_counts_without_gas(agreements):
    note = _inv("NO/1", None, None, "2025-06-15", gross=12.34, wear_m3=0.0, Wear=0.0, IsInterestNote=True)
    assert monthly_changes([note], agreements) == ({date(2025, 5, 1): 12.34}, {})


def test_invoice_of_a_point_outside_gas_agreements_is_skipped(agreements):
    other = _inv("FV/6", "2025-03-01", "2025-03-31", "2025-04-02", id_pp="9999999")
    assert monthly_changes([other], agreements) == ({}, {})
    # Bez znanych punktów decydują same flagi.
    assert monthly_changes([other], []) == ({date(2025, 3, 1): 100.0}, {date(2025, 3, 1): 10.0})


def test_numeric_id_pp_still_matches(agreements):
    inv = _inv("FV/7", "2025-03-01", "2025-03-31", "2025-04-02", id_pp=1000001)
    assert monthly_changes([inv], agreements)[0] == {date(2025, 3, 1): 100.0}


def test_two_invoices_in_a_month_add_up(agreements):
    a = _inv("FV/8", "2025-03-01", "2025-03-15", "2025-03-16", gross=40.0, wear_m3=5.0)
    b = _inv("FV/9", "2025-03-16", "2025-03-31", "2025-04-02", gross=60.0, wear_m3=7.0)
    assert monthly_changes([a, b], agreements) == ({date(2025, 3, 1): 100.0}, {date(2025, 3, 1): 12.0})


def test_wear_m3_missing_falls_back_to_wear(agreements):
    inv = _inv("FV/10", "2025-03-01", "2025-03-31", "2025-04-02", wear_m3=None, Wear=42.0)
    assert monthly_changes([inv], agreements)[1] == {date(2025, 3, 1): 42.0}


def test_zero_gas_keeps_the_amount(agreements):
    inv = _inv("FV/11", "2025-03-01", "2025-03-31", "2025-04-02", gross=80.0, wear_m3=0.0, Wear=0.0)
    assert monthly_changes([inv], agreements) == ({date(2025, 3, 1): 80.0}, {})


@pytest.mark.parametrize("bad", ["abc", "NaN", float("inf"), None])
def test_unreadable_or_non_finite_values_are_left_out(agreements, bad):
    inv = _inv("FV/12", "2025-03-01", "2025-03-31", "2025-04-02", gross=bad, wear_m3=bad, Wear=bad)
    assert monthly_changes([inv], agreements) == ({}, {})


def _month(year, month):
    return datetime(year, month, 1, tzinfo=UTC)


def test_cumulative_rows_start_from_last_stored_sum_before_window():
    stored = {_month(2025, 1): 300.0}
    changes = {_month(2025, 2): 80.0, _month(2025, 3): 150.0}
    assert cumulative_rows(changes, stored) == [
        (_month(2025, 2), 80.0, 380.0),
        (_month(2025, 3), 150.0, 530.0),
    ]


def test_cumulative_rows_start_from_zero_without_history():
    assert cumulative_rows({_month(2025, 2): 80.0}, {}) == [(_month(2025, 2), 80.0, 80.0)]


def test_cumulative_rows_rewrite_missing_month_with_zero():
    stored = {_month(2025, 2): 80.0, _month(2025, 3): 230.0, _month(2025, 4): 430.0}
    changes = {_month(2025, 2): 80.0, _month(2025, 4): 200.0}
    assert cumulative_rows(changes, stored) == [
        (_month(2025, 2), 80.0, 80.0),
        (_month(2025, 3), 0.0, 80.0),
        (_month(2025, 4), 200.0, 280.0),
    ]


def test_cumulative_rows_never_touch_rows_before_window():
    stored = {_month(2025, 1): 50.0, _month(2025, 2): 100.0}
    rows = cumulative_rows({_month(2025, 3): 10.0}, stored)
    assert [row[0] for row in rows] == [_month(2025, 3)]
    assert rows[0][2] == 110.0


def test_cumulative_rows_empty_without_changes():
    assert cumulative_rows({}, {_month(2025, 1): 100.0}) == []


async def test_nothing_written_without_a_recorder(hass, caplog):
    caplog.set_level(logging.DEBUG)
    entry = SimpleNamespace(unique_id="uzytkownik@example.com")
    inv = _inv("FV/1", "2025-01-01", "2025-01-31", "2025-02-02")
    await async_import_invoice_statistics(hass, entry, {"invoices": [inv], "agreements": []})
    assert "recorder" in caplog.text
