"""Zapis statystyk faktur do recordera (dane fikcyjne)."""
from datetime import UTC, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import (
    get_metadata,
    statistics_during_period,
)
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.pgnig_sensor.statistics import (
    KIND_AMOUNT,
    KIND_GAS,
    async_import_invoice_statistics,
    statistic_id,
)
from tests.conftest import CRD_1, PPG_1
from tests.test_statistics import _inv


# Recorder musi wystartować przed hass; autouse z conftest.py odwraca tę kolejność.
@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    yield


ENTRY = SimpleNamespace(unique_id="uzytkownik@example.com", title="uzytkownik@example.com")
AMOUNT_ID = "pgnig_sensor:ebok_03907e98_invoiced_amount"
GAS_ID = "pgnig_sensor:ebok_03907e98_invoiced_gas"
JAN = _inv("FV/1", "2025-01-01", "2025-01-31", "2025-02-02", gross=100.0, wear_m3=30.0)
FEB = _inv("FV/2", "2025-02-01", "2025-02-28", "2025-03-02", gross=150.0, wear_m3=40.0)
MAR = _inv("FV/3", "2025-03-01", "2025-03-31", "2025-04-02", gross=200.0, wear_m3=50.0)
AGREEMENTS = [{"PpNumber": PPG_1, "CollectionPointIdCRD": CRD_1}]


def _data(*invoices):
    return {"invoices": list(invoices), "agreements": AGREEMENTS}


async def _rows(hass, statistic):
    await async_wait_recording_done(hass)
    found = await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        datetime.fromtimestamp(0, UTC),
        None,
        {statistic},
        "hour",
        None,
        {"sum", "state"},
    )
    return found.get(statistic, [])


def _sums(rows):
    return [row["sum"] for row in rows]


async def _import(hass, data):
    await async_import_invoice_statistics(hass, ENTRY, data)
    await async_wait_recording_done(hass)


async def _metadata(hass):
    return await get_instance(hass).async_add_executor_job(
        lambda: get_metadata(hass, statistic_ids={AMOUNT_ID, GAS_ID})
    )


def test_statistic_id_hides_the_login():
    assert statistic_id(ENTRY, KIND_AMOUNT) == AMOUNT_ID
    assert statistic_id(ENTRY, KIND_GAS) == GAS_ID
    other = SimpleNamespace(unique_id="ktos.inny@example.com")
    assert statistic_id(other, KIND_AMOUNT) != AMOUNT_ID


async def test_import_writes_two_statistics(hass):
    await hass.config.async_set_time_zone("Europe/Warsaw")
    await _import(hass, _data(JAN, FEB, MAR))
    amount = await _rows(hass, AMOUNT_ID)
    assert _sums(amount) == [100.0, 250.0, 450.0]
    assert [r["state"] for r in amount] == [100.0, 150.0, 200.0]
    assert _sums(await _rows(hass, GAS_ID)) == [30.0, 70.0, 120.0]
    meta = await _metadata(hass)
    assert meta[AMOUNT_ID][1]["name"] == "PGNiG eBOK invoiced amount"
    assert meta[GAS_ID][1]["name"] == "PGNiG eBOK invoiced gas"
    assert meta[GAS_ID][1]["unit_of_measurement"] == "m³"
    assert meta[AMOUNT_ID][1]["unit_of_measurement"] == hass.config.currency


async def test_month_starts_at_local_midnight(hass):
    await hass.config.async_set_time_zone("Europe/Warsaw")
    await _import(hass, _data(FEB))
    rows = await _rows(hass, AMOUNT_ID)
    assert rows[0]["start"] == datetime(2025, 2, 1, tzinfo=ZoneInfo("Europe/Warsaw")).timestamp()


async def test_month_starts_on_the_hour_in_a_half_hour_zone(hass):
    await hass.config.async_set_time_zone("Asia/Kolkata")
    await _import(hass, _data(FEB))
    for row in await _rows(hass, AMOUNT_ID):
        start = datetime.fromtimestamp(row["start"], UTC)
        assert start.minute == 0
        assert (dt_util.as_local(start).month, dt_util.as_local(start).day) == (2, 1)


async def test_import_twice_does_not_double(hass):
    await hass.config.async_set_time_zone("Europe/Warsaw")
    await _import(hass, _data(JAN, FEB, MAR))
    await _import(hass, _data(JAN, FEB, MAR))
    assert _sums(await _rows(hass, AMOUNT_ID)) == [100.0, 250.0, 450.0]


async def test_rows_before_the_oldest_invoice_stay(hass):
    await hass.config.async_set_time_zone("Europe/Warsaw")
    await _import(hass, _data(JAN, FEB, MAR))
    await _import(hass, _data(FEB, MAR))
    assert _sums(await _rows(hass, AMOUNT_ID)) == [100.0, 250.0, 450.0]


async def test_month_gone_from_invoices_gets_zero_change(hass):
    await hass.config.async_set_time_zone("Europe/Warsaw")
    await _import(hass, _data(JAN, FEB, MAR))
    await _import(hass, _data(JAN, MAR))
    amount = await _rows(hass, AMOUNT_ID)
    assert [r["state"] for r in amount] == [100.0, 0.0, 200.0]
    assert _sums(amount) == [100.0, 100.0, 300.0]


async def test_empty_invoice_list_keeps_history(hass):
    await hass.config.async_set_time_zone("Europe/Warsaw")
    await _import(hass, _data(JAN, FEB, MAR))
    await _import(hass, _data())
    assert _sums(await _rows(hass, AMOUNT_ID)) == [100.0, 250.0, 450.0]
