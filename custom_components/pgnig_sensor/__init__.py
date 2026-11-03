import logging
from functools import partial

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from .const import DOMAIN, CONF_INVOICE_STATISTICS
from .coordinator import PGNiGDataUpdateCoordinator
from .statistics import async_import_invoice_statistics

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["sensor", "button"]

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Konfiguracja integracji z wpisu konfiguracji."""
    _LOGGER.debug("Inicjalizacja integracji PGNiG dla użytkownika: %s", entry.data.get("username"))
    
    coordinator = PGNiGDataUpdateCoordinator(hass, entry)

    # Zmiana opcji przeładowuje wpis, więc wystarczy odczyt raz na setup
    if entry.options.get(CONF_INVOICE_STATISTICS):
        coordinator.post_refresh = partial(async_import_invoice_statistics, hass, entry)

    # Wykonaj pierwsze pobranie danych. Jeśli się nie powiedzie, integracja poczeka i spróbuje ponownie
    await coordinator.async_config_entry_first_refresh()
    
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Usunięcie integracji."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
        
    return unload_ok
