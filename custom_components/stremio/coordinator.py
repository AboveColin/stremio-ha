"""Data coordinator for the Stremio integration."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from stremio_api import (
    Addon,
    LibraryItem,
    Meta,
    Notification,
    StremioAPIClient,
    StremioAPIError,
    StremioAuthError,
    User,
)

from .const import CONTINUE_WATCHING_LIMIT, DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)

# Sort fallback for items with no timestamps at all; must be aware, because
# every real Stremio timestamp is.
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


@dataclass
class StremioData:
    """Everything the entities need from one refresh."""

    user: User
    library: list[LibraryItem] = field(default_factory=list)
    continue_watching: list[LibraryItem] = field(default_factory=list)
    addons: list[Addon] = field(default_factory=list)
    notifications: list[Notification] = field(default_factory=list)
    current_meta: Meta | None = None

    @property
    def current(self) -> LibraryItem | None:
        """The most recently watched unfinished item, if any."""
        return self.continue_watching[0] if self.continue_watching else None

    def count_type(self, content_type: str) -> int:
        """Number of library items of a given Stremio type."""
        return sum(1 for item in self.library if item.type == content_type)

    @property
    def total_watch_seconds(self) -> int:
        """Total time watched across the library, in seconds."""
        return sum(item.state.overall_time_watched for item in self.library) // 1000

    @property
    def latest_addition(self) -> LibraryItem | None:
        """The library item added most recently."""
        dated = [item for item in self.library if item.ctime]
        if not dated:
            return None
        return max(dated, key=lambda item: item.ctime)


class StremioCoordinator(DataUpdateCoordinator[StremioData]):
    """Fetch Stremio account, library and addon state."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: StremioAPIClient,
    ) -> None:
        """Initialise the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=DEFAULT_SCAN_INTERVAL,
        )
        self.client = client
        self._user: User | None = None
        # Cheap change detection, so an idle account costs one small request.
        self._library_fingerprint: str | None = None
        self._meta_cache: dict[str, Meta | None] = {}

    async def _async_update_data(self) -> StremioData:
        """Fetch the current Stremio state."""
        try:
            if self._user is None:
                self._user = await self.client.get_user()

            fingerprint = await self.client.get_library_fingerprint()
            library_changed = fingerprint != self._library_fingerprint

            if library_changed or self.data is None:
                library = await self.client.get_library()
                self._library_fingerprint = fingerprint
            else:
                # Nothing moved since last poll, so keep the parsed library.
                library = self.data.library

            addons = await self.client.get_addons()
            notifications = await self.client.get_notifications()

            data = StremioData(
                user=self._user,
                library=library,
                continue_watching=[],
                addons=addons,
                notifications=notifications,
            )

            watching = [item for item in library if item.is_in_continue_watching]
            watching.sort(
                key=lambda item: item.state.last_watched or item.mtime or _EPOCH,
                reverse=True,
            )
            data.continue_watching = watching[:CONTINUE_WATCHING_LIMIT]

            if current := data.current:
                data.current_meta = await self._async_meta(current)

            return data
        except StremioAuthError as err:
            # Triggers HA's reauth flow instead of retrying a dead session.
            raise ConfigEntryAuthFailed(str(err)) from err
        except StremioAPIError as err:
            raise UpdateFailed(f"Error talking to Stremio: {err}") from err

    async def _async_meta(self, item: LibraryItem) -> Meta | None:
        """Fetch Cinemeta metadata for an item, caching by id.

        Metadata for a given title is effectively static, and a failed lookup
        must not fail the whole refresh — the library data is still good.
        """
        key = f"{item.type}:{item.id}"
        if key in self._meta_cache:
            return self._meta_cache[key]
        try:
            meta = await self.client.get_meta(item.type, item.id)
        except StremioAPIError as err:
            _LOGGER.debug("Metadata lookup failed for %s: %s", item.name, err)
            return None
        self._meta_cache[key] = meta
        return meta

    def diagnostics(self) -> dict[str, Any]:
        """Non-sensitive counters describing the last refresh."""
        return {
            "library_fingerprint": self._library_fingerprint,
            "meta_cache_size": len(self._meta_cache),
        }
