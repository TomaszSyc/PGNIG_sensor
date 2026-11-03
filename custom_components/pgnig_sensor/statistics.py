"""Sumy miesięczne z faktur gazowych do statystyk długoterminowych.

Miesiąc faktury to miesiąc, na który przypada większość jej okresu rozliczeniowego
(przedział z obydwoma końcami). Korekty, noty i faktury bez czytelnego okresu nie mają
własnego okresu zużycia, więc trafiają do miesiąca poprzedzającego ich wystawienie.
"""
import calendar
import hashlib
import logging
import math
from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime, timedelta
from typing import Any

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    statistics_during_period,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import DEFAULT_NAME, DOMAIN
from .parsers import _to_float, gas_collection_points

_LOGGER = logging.getLogger(__name__)

KIND_AMOUNT = "invoiced_amount"
KIND_GAS = "invoiced_gas"

ADDITIONAL_PRODUCT_FLAGS = (
    "IsInsurancePolicy",
    "IsLawyerAgreement",
    "IsPersonalSecurityAgreement",
    "IsHomeAssistant",
    "IsVirtualSafe",
    "IsAdditionalAgreement",
)

ADJUSTMENT_FLAGS = ("Correction", "IsCreditNote", "IsInterestNote")


def calendar_date(value: Any) -> date | None:
    """Dzień kalendarzowy z tekstu ISO, bez przeliczania stref czasowych."""
    # API podaje północ UTC; przeliczenie na strefę ujemną przesunęłoby dzień wstecz.
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def dominant_month(start: date, end: date) -> date:
    """Pierwszy dzień miesiąca z największą liczbą dni okresu [start, end]."""
    best_month = start.replace(day=1)
    best_days = 0
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        last_day = calendar.monthrange(year, month)[1]
        first = max(start, date(year, month, 1))
        last = min(end, date(year, month, last_day))
        days = (last - first).days + 1
        # Przy remisie wygrywa późniejszy miesiąc, bo okres rozliczeniowy bywa przesunięty o dzień.
        if days >= best_days:
            best_month, best_days = date(year, month, 1), days
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return best_month


def invoice_month(invoice: Mapping[str, Any]) -> date | None:
    """Miesiąc, do którego należy faktura, albo None bez daty wystawienia i okresu."""
    start = calendar_date(invoice.get("StartDate"))
    end = calendar_date(invoice.get("EndDate"))
    is_adjustment = any(invoice.get(flag) for flag in ADJUSTMENT_FLAGS)
    if not is_adjustment and start and end and start <= end:
        return dominant_month(start, end)
    issued = calendar_date(invoice.get("Date"))
    if issued is None:
        return None
    first = issued.replace(day=1)
    return (first.replace(year=first.year - 1, month=12) if first.month == 1
            else first.replace(month=first.month - 1))


def _finite(value: Any) -> float | None:
    number = _to_float(value)
    return number if number is not None and math.isfinite(number) else None


def monthly_changes(
    invoices: Iterable[Mapping[str, Any]],
    agreements: Iterable[Mapping[str, Any]] | None,
) -> tuple[dict[date, float], dict[date, float]]:
    """Zmiany miesięczne: (kwoty brutto, zużycie w m³), klucz = pierwszy dzień miesiąca."""
    points = gas_collection_points(agreements)
    amounts: dict[date, float] = {}
    gas: dict[date, float] = {}
    for invoice in invoices or []:
        if any(invoice.get(flag) for flag in ADDITIONAL_PRODUCT_FLAGS):
            continue
        # Bez znanych punktów poboru polegamy wyłącznie na flagach.
        if points and str(invoice.get("IdPP")) not in points:
            continue
        month = invoice_month(invoice)
        if month is None:
            continue
        amount = _finite(invoice.get("GrossAmount"))
        if amount is not None:
            amounts[month] = amounts.get(month, 0.0) + amount
        volume = _finite(invoice.get("WearM3"))
        if volume is None:
            volume = _finite(invoice.get("Wear"))
        if volume:
            gas[month] = gas.get(month, 0.0) + volume
    return amounts, gas


def cumulative_rows(
    changes: Mapping[datetime, float], stored: Mapping[datetime, float]
) -> list[tuple[datetime, float, float]]:
    """``(start, state, sum)`` dla każdego miesiąca od najstarszej zmiany.

    Zapisany miesiąc, o którym faktury już nie wspominają, dostaje zmianę 0,
    żeby jego stara suma nie przetrwała tego, co było przed nim. Nic sprzed
    najstarszej zmiany nie jest ruszane: faktury, które portal usunął, zostają.
    """
    if not changes:
        return []
    first = min(changes)
    total = next(
        (stored[start] for start in sorted(stored, reverse=True) if start < first),
        0.0,
    )
    rows: list[tuple[datetime, float, float]] = []
    for start in sorted(set(changes) | {s for s in stored if s >= first}):
        state = changes.get(start, 0.0)
        total += state
        rows.append((start, state, total))
    return rows


def statistic_id(entry: ConfigEntry, kind: str) -> str:
    # Z konta, a nie z entry_id: usunięcie i dodanie integracji ma kontynuować tę
    # samą historię. Login wchodzi tylko jako skrót, żeby nie trafił do recordera
    # ani do YAML-a, który ludzie wklejają do zgłoszeń.
    digest = hashlib.sha256((entry.unique_id or "").encode()).hexdigest()[:8]
    return f"{DOMAIN}:ebok_{digest}_{kind}"


def _month_start(month: date) -> datetime:
    # Tylko pełne godziny: recorder odrzuca start spoza pełnej godziny, a strefa
    # +05:30 by taki dała. Zaokrąglone w górę, więc wiersz nadal wypada w pierwszym
    # dniu miesiąca czasu lokalnego.
    start = dt_util.as_utc(dt_util.start_of_local_day(month))
    whole = start.replace(minute=0, second=0, microsecond=0)
    return whole if whole == start else whole + timedelta(hours=1)


async def async_import_invoice_statistics(
    hass: HomeAssistant, entry: ConfigEntry, data: Mapping[str, Any]
) -> None:
    """Przelicza obie statystyki z faktur z tego odświeżenia."""
    invoices = [row for row in data.get("invoices") or [] if isinstance(row, dict)]
    agreements = [row for row in data.get("agreements") or [] if isinstance(row, dict)]
    amounts, gas = monthly_changes(invoices, agreements)
    if not amounts and not gas:
        return
    if "recorder" not in hass.config.components:
        _LOGGER.debug("Statystyki faktur pominięte: recorder nie jest załadowany")
        return

    series = (
        (KIND_AMOUNT, amounts, hass.config.currency, None),
        (KIND_GAS, gas, "m³", "volume"),
    )
    for kind, by_month, unit, unit_class in series:
        changes = {_month_start(month): value for month, value in by_month.items()}
        if not changes:
            continue
        identifier = statistic_id(entry, kind)
        found = await get_instance(hass).async_add_executor_job(
            statistics_during_period,
            hass,
            datetime.fromtimestamp(0, UTC),
            None,
            {identifier},
            "hour",
            None,
            {"sum"},
        )
        stored = {
            dt_util.utc_from_timestamp(row["start"]): row["sum"]
            for row in found.get(identifier, [])
            if row.get("sum") is not None
        }
        metadata = StatisticMetaData(
            mean_type=StatisticMeanType.NONE,
            has_sum=True,
            # Nie z entry.title: tytuł wpisu to login.
            name=f"{DEFAULT_NAME} {kind.replace('_', ' ')}",
            source=DOMAIN,
            statistic_id=identifier,
            unit_class=unit_class,
            unit_of_measurement=unit,
        )
        async_add_external_statistics(
            hass,
            metadata,
            [
                StatisticData(start=start, state=state, sum=total)
                for start, state, total in cumulative_rows(changes, stored)
            ],
        )
