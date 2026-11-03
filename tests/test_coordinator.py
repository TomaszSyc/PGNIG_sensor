"""Testy koordynatora pobierania danych."""
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.pgnig_sensor.api import APIError, AuthFailed
from custom_components.pgnig_sensor.const import DOMAIN
from custom_components.pgnig_sensor.coordinator import PGNiGDataUpdateCoordinator
from tests.conftest import make_invoice


@pytest.fixture
async def coordinator(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"username": "user@example.com", "password": "x", "authtoken": "t",
              "device_id": "d", "automatic_token": "a"},
    )
    entry.add_to_hass(hass)
    coord = PGNiGDataUpdateCoordinator(hass, entry)
    coord.api.login_step1 = AsyncMock()
    coord.api.get_balance = AsyncMock(return_value={"Value": 12.5})
    coord.api.get_agreements = AsyncMock(return_value={"Agreements": []})
    coord.api.get_invoices = AsyncMock(return_value={"InvoicesList": []})
    coord.api.get_readings = AsyncMock(return_value={"MeterReadings": []})
    coord.api.get_wear_chart = AsyncMock(return_value={"ChartData": {}})
    coord.api.get_client_payments = AsyncMock(return_value={"Payments": []})
    return coord


async def test_auth_failure_requests_reauth_without_password_login(coordinator):
    coordinator.api.get_balance.side_effect = AuthFailed("expired")
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()
    coordinator.api.login_step1.assert_not_called()


async def test_api_error_is_update_failed(coordinator):
    coordinator.api.get_invoices.side_effect = APIError("API Error 500")
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    coordinator.api.login_step1.assert_not_called()


async def test_balance_unknown_when_missing(coordinator):
    coordinator.api.get_balance.return_value = {"Code": 0}
    data = await coordinator._async_update_data()
    assert data["balance"] is None


async def test_fetch_merges_and_sorts_invoices(coordinator):
    coordinator.api.get_invoices.side_effect = [
        {"InvoicesList": [make_invoice("A", date="2026-01-01T00:00:00.000000Z"),
                          make_invoice("B", date="2026-03-01T00:00:00.000000Z")]},
        {"InvoicesList": [make_invoice("B", date="2026-03-01T00:00:00.000000Z"),
                          make_invoice("C", date="2026-02-01T00:00:00.000000Z")]},
    ]
    data = await coordinator._async_update_data()
    assert [inv["Number"] for inv in data["invoices"]] == ["B", "C", "A"]
    assert data["balance"] == 12.5


async def test_payments_are_fetched(coordinator):
    payment = {"DocumentDate": "2026-02-05T00:00:00Z", "Value": 120.5, "PaymentType": "NP", "Transfer": False}
    coordinator.api.get_client_payments.return_value = {"Payments": [payment]}
    data = await coordinator._async_update_data()
    assert data["payments"] == [payment]


async def test_payments_failure_does_not_break_update(coordinator):
    coordinator.api.get_client_payments.side_effect = APIError("API Error 500")
    data = await coordinator._async_update_data()
    assert data["payments"] is None
    assert data["balance"] == 12.5


async def test_payments_auth_failure_requests_reauth(coordinator):
    coordinator.api.get_client_payments.side_effect = AuthFailed("expired")
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


async def test_refreshed_tokens_are_persisted(coordinator):
    async def refresh_during_request():
        coordinator.api.authtoken = "t2"
        coordinator.api.automatic_token = "a2"
        return {"Value": 12.5}

    coordinator.api.get_balance.side_effect = refresh_during_request
    await coordinator._async_update_data()
    assert coordinator.entry.data["authtoken"] == "t2"
    assert coordinator.entry.data["automatic_token"] == "a2"
    assert coordinator.entry.data["device_id"] == "d"


async def test_refreshed_tokens_are_persisted_even_if_update_fails(coordinator):
    async def refresh_then_fail():
        coordinator.api.authtoken = "t2"
        coordinator.api.automatic_token = "a2"
        raise APIError("API Error 500")

    coordinator.api.get_balance.side_effect = refresh_then_fail
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    assert coordinator.entry.data["automatic_token"] == "a2"


async def test_unchanged_tokens_do_not_update_entry(coordinator, hass):
    with patch.object(hass.config_entries, "async_update_entry") as update:
        await coordinator._async_update_data()
    update.assert_not_called()


async def test_post_refresh_gets_each_successful_refresh(coordinator):
    seen = []

    async def spy(data):
        seen.append(data)

    coordinator.post_refresh = spy
    data = await coordinator._async_update_data()
    assert seen == [data]


async def test_post_refresh_skipped_when_refresh_fails(coordinator):
    seen = []

    async def spy(data):
        seen.append(data)

    coordinator.post_refresh = spy
    coordinator.api.get_balance.side_effect = APIError("boom")
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    assert seen == []


async def test_post_refresh_error_does_not_fail_refresh(coordinator, caplog):
    async def boom(data):
        raise RuntimeError("recorder padł")

    coordinator.post_refresh = boom
    data = await coordinator._async_update_data()
    assert data["balance"] == 12.5
    assert any(r.levelname == "WARNING" for r in caplog.records)
    assert "recorder padł" in caplog.text
