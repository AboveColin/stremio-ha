"""Binary sensor platform for Stremio."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import StremioConfigEntry
from .coordinator import StremioData
from .entity import StremioEntity


@dataclass(frozen=True, kw_only=True)
class StremioBinarySensorDescription(BinarySensorEntityDescription):
    """Describes a Stremio binary sensor."""

    value_fn: Callable[[StremioData], bool]


BINARY_SENSORS: tuple[StremioBinarySensorDescription, ...] = (
    StremioBinarySensorDescription(
        key="premium",
        translation_key="premium",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.user.is_premium,
    ),
    StremioBinarySensorDescription(
        key="trakt_connected",
        translation_key="trakt_connected",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.user.has_trakt,
    ),
    StremioBinarySensorDescription(
        key="watching",
        translation_key="watching",
        # True while an unfinished title is at the top of Continue Watching.
        value_fn=lambda data: data.current is not None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: StremioConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Stremio binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        StremioBinarySensor(coordinator, entry, description)
        for description in BINARY_SENSORS
    )


class StremioBinarySensor(StremioEntity, BinarySensorEntity):
    """A Stremio binary sensor."""

    entity_description: StremioBinarySensorDescription

    def __init__(
        self, coordinator, entry, description: StremioBinarySensorDescription
    ) -> None:
        """Initialise the binary sensor."""
        super().__init__(coordinator, entry)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"

    @property
    def is_on(self) -> bool:
        """Return the binary sensor's state."""
        return self.entity_description.value_fn(self.coordinator.data)
