"""The Stremio integration."""

from __future__ import annotations

import logging

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.httpx_client import get_async_client
from stremio_api import StremioAPIClient, StremioAPIError, StremioAuthError

from .const import (
    ATTR_CONTENT_ID,
    ATTR_CONTENT_TYPE,
    CONF_AUTH_KEY,
    DOMAIN,
    EVENT_STREAMS_RECEIVED,
    SERVICE_GET_STREAMS,
)
from .coordinator import StremioCoordinator
from .migration import async_complete_entry, async_migrate_entities

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.MEDIA_PLAYER,
    Platform.SENSOR,
]

type StremioConfigEntry = ConfigEntry[StremioCoordinator]

GET_STREAMS_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_CONTENT_TYPE): cv.string,
        vol.Required(ATTR_CONTENT_ID): cv.string,
    }
)


async def async_migrate_entry(hass: HomeAssistant, entry: StremioConfigEntry) -> bool:
    """Bring an entry of an older version up to date."""
    if entry.version == 1 and entry.minor_version < 2:
        async_migrate_entities(hass, entry)
        hass.config_entries.async_update_entry(entry, minor_version=2)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: StremioConfigEntry) -> bool:
    """Set up Stremio from a config entry."""
    client = StremioAPIClient(
        entry.data[CONF_AUTH_KEY], client=get_async_client(hass)
    )

    coordinator = StremioCoordinator(hass, entry, client)
    try:
        await coordinator.async_config_entry_first_refresh()
    except ConfigEntryAuthFailed:
        raise
    except StremioAuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except StremioAPIError as err:
        raise ConfigEntryNotReady(f"Cannot reach Stremio: {err}") from err

    entry.runtime_data = coordinator
    async_complete_entry(hass, entry, coordinator.data.user)

    _async_register_services(hass)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: StremioConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


def _async_register_services(hass: HomeAssistant) -> None:
    """Register the integration's services once, not once per entry."""
    if hass.services.has_service(DOMAIN, SERVICE_GET_STREAMS):
        return

    async def handle_get_streams(call: ServiceCall) -> dict:
        """Query every stream-capable addon for a title."""
        content_type = call.data[ATTR_CONTENT_TYPE]
        content_id = call.data[ATTR_CONTENT_ID]

        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if not entries:
            return {"streams": []}
        coordinator: StremioCoordinator = entries[0].runtime_data

        try:
            streams = await coordinator.client.get_streams(
                content_type, content_id, coordinator.data.addons
            )
        except StremioAPIError as err:
            _LOGGER.warning("Stream lookup failed for %s: %s", content_id, err)
            streams = []

        payload = [
            {
                "addon": stream.addon_name,
                "name": stream.name,
                "title": stream.title,
                "description": stream.description,
                "url": stream.url,
                "external_url": stream.external_url,
                "info_hash": stream.info_hash,
                "is_torrent": stream.is_torrent,
            }
            for stream in streams
        ]

        _LOGGER.debug("Found %s streams for %s", len(payload), content_id)
        # Fired for automations; the return value serves script/template callers.
        hass.bus.async_fire(
            EVENT_STREAMS_RECEIVED,
            {"type": content_type, "id": content_id, "streams": payload},
        )
        return {"streams": payload}

    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_STREAMS,
        handle_get_streams,
        schema=GET_STREAMS_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
