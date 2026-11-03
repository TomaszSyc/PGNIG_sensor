"""Testy podłączania statystyk faktur opcją wpisu."""
from unittest.mock import AsyncMock, patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.pgnig_sensor.const import DOMAIN

EMPTY = {"balance": None, "payments": [], "agreements": [], "invoices": [],
         "readings": {}, "wear_charts": {}}
FETCH = "custom_components.pgnig_sensor.coordinator.PGNiGDataUpdateCoordinator._fetch_all_data"


async def _setup(hass, monkeypatch, options):
    calls = []

    async def spy(hass_, entry_, data):
        calls.append((entry_, data))

    monkeypatch.setattr("custom_components.pgnig_sensor.async_import_invoice_statistics", spy)
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="uzytkownik@example.com",
        data={"username": "uzytkownik@example.com", "password": "x", "authtoken": "t",
              "device_id": "d", "automatic_token": "a"},
        options=options,
    )
    entry.add_to_hass(hass)
    with patch(FETCH, AsyncMock(return_value=EMPTY)):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry, calls


async def test_option_on_hands_each_refresh_to_statistics(hass, monkeypatch):
    entry, calls = await _setup(hass, monkeypatch, {"invoice_statistics": True})
    assert calls == [(entry, EMPTY)]


async def test_option_missing_or_off_writes_nothing(hass, monkeypatch):
    _, calls = await _setup(hass, monkeypatch, {})
    assert calls == []
