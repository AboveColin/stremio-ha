"""Keep the entities and the login of an entry that 0.1.0 created."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from stremio_api import User

from .const import CONF_EMAIL

# The end of the unique id in 0.1.0, and the sensor that replaces it.
RENAMED_SENSORS = {
    "library_movies": "movies",
    "library_series": "series",
    "current_watching": "now_watching",
    "current_rating": "imdb_rating",
    "addons_count": "addons",
}

# These are attributes of the Now watching sensor now, or the device itself.
REMOVED_SENSORS = (
    "user",
    "current_cast",
    "current_director",
    "current_genres",
    "current_description",
)


@callback
def async_migrate_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Move the 0.1.0 sensors to their new unique ids and remove the old ones."""
    registry = er.async_get(hass)
    for old_key, new_key in RENAMED_SENSORS.items():
        entity_id = registry.async_get_entity_id(
            "sensor", entry.domain, f"{entry.entry_id}_{old_key}"
        )
        if entity_id:
            registry.async_update_entity(
                entity_id, new_unique_id=f"{entry.entry_id}_{new_key}"
            )
    for old_key in REMOVED_SENSORS:
        entity_id = registry.async_get_entity_id(
            "sensor", entry.domain, f"{entry.entry_id}_{old_key}"
        )
        if entity_id:
            registry.async_remove(entity_id)


@callback
def async_complete_entry(hass: HomeAssistant, entry: ConfigEntry, user: User) -> None:
    """Store the account id and email address, which 0.1.0 did not keep.

    Without the email address the user cannot log in again when the session
    expires. Without the account id the same account can be added twice.
    """
    other_entry = hass.config_entries.async_entry_for_domain_unique_id(
        entry.domain, user.id
    )
    if entry.unique_id is None and other_entry is None:
        hass.config_entries.async_update_entry(entry, unique_id=user.id)
    if CONF_EMAIL not in entry.data:
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_EMAIL: user.email}
        )
