"""Base entity for the Stremio integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import StremioCoordinator


class StremioEntity(CoordinatorEntity[StremioCoordinator]):
    """Base class for entities backed by the Stremio coordinator."""

    # Lets HA prefix entity names with the device name instead of every
    # entity repeating "Stremio".
    _attr_has_entity_name = True

    def __init__(self, coordinator: StremioCoordinator, entry: ConfigEntry) -> None:
        """Initialise the entity and attach it to the account device."""
        super().__init__(coordinator)
        self._entry = entry
        user = coordinator.data.user
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, user.id)},
            # Deliberately not the email address: the device name prefixes
            # every entity id, and the account already names the config entry.
            # A second account simply becomes "Stremio 2".
            name=MANUFACTURER,
            manufacturer=MANUFACTURER,
            model="Premium account" if user.is_premium else "Free account",
            configuration_url="https://web.stremio.com/",
        )
