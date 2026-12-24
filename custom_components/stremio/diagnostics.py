"""Diagnostics support for the Stremio integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import StremioConfigEntry
from .const import CONF_AUTH_KEY

TO_REDACT = {CONF_AUTH_KEY, "email", "fullname", "avatar", "fb_id", "trakt", "taste"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: StremioConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    data = coordinator.data

    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            **coordinator.diagnostics(),
        },
        "account": async_redact_data(
            {
                "is_premium": data.user.is_premium,
                "has_trakt": data.user.has_trakt,
                "lang": data.user.lang,
                "date_registered": data.user.date_registered,
            },
            TO_REDACT,
        ),
        "library": {
            "total": len(data.library),
            "saved": sum(1 for item in data.library if not item.removed),
            "completed": sum(1 for item in data.library if item.watched),
            "continue_watching": len(data.continue_watching),
            "by_type": _by_type(data),
            "total_watch_hours": round(data.total_watch_seconds / 3600, 1),
        },
        "addons": [
            {
                "name": addon.manifest.name,
                "id": addon.manifest.id,
                "version": addon.manifest.version,
                "resources": addon.manifest.resource_names,
                "types": addon.manifest.types,
                "official": addon.is_protected,
                # Transport URLs can embed API keys for debrid addons.
                "host": addon.base_url.split("/")[2] if "//" in addon.base_url else None,
            }
            for addon in data.addons
        ],
        "notifications": len(data.notifications),
        # Titles are the user's viewing history, so only shapes are reported.
        "current_meta_available": data.current_meta is not None,
    }


def _by_type(data) -> dict[str, int]:
    breakdown: dict[str, int] = {}
    for item in data.library:
        breakdown[item.type] = breakdown.get(item.type, 0) + 1
    return breakdown
