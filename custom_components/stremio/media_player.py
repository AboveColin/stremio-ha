"""Media player platform for Stremio.

Stremio's cloud API exposes watch *history*, not a controllable player: there
is no endpoint to start, pause or seek playback. This entity therefore
reflects what the account was last watching, so it can drive media cards and
automations, and deliberately advertises no playback features.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerState,
    MediaType,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import StremioConfigEntry
from .const import MANUFACTURER
from .entity import StremioEntity

_LOGGER = logging.getLogger(__name__)

# Stremio only writes progress when playback stops or the app syncs, so a
# recent write is the closest available signal for "playing right now".
_RECENTLY_WATCHED = timedelta(minutes=15)

_CONTENT_TYPES = {
    "movie": MediaType.MOVIE,
    "series": MediaType.TVSHOW,
    "tv": MediaType.CHANNEL,
    "channel": MediaType.CHANNEL,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: StremioConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Stremio media player."""
    async_add_entities([StremioMediaPlayer(entry.runtime_data, entry)])


class StremioMediaPlayer(StremioEntity, MediaPlayerEntity):
    """Reflects what the Stremio account was last watching."""

    _attr_device_class = MediaPlayerDeviceClass.TV
    # Names itself after the device: "Stremio (<account>)".
    _attr_name = None

    def __init__(self, coordinator, entry) -> None:
        """Initialise the media player."""
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_media_player"

    @property
    def _item(self):
        return self.coordinator.data.current

    @property
    def _meta(self):
        return self.coordinator.data.current_meta

    @property
    def state(self) -> MediaPlayerState:
        """Return the state of the player."""
        item = self._item
        if item is None:
            return MediaPlayerState.IDLE
        last_watched = item.state.last_watched
        if last_watched and dt_util.utcnow() - last_watched < _RECENTLY_WATCHED:
            return MediaPlayerState.PLAYING
        return MediaPlayerState.PAUSED

    @property
    def app_name(self) -> str:
        """Name of the app doing the playing."""
        return MANUFACTURER

    @property
    def media_content_id(self) -> str | None:
        """Content ID of the current media."""
        return self._item.id if self._item else None

    @property
    def media_content_type(self) -> MediaType | str | None:
        """Content type of the current media."""
        if self._item is None:
            return None
        return _CONTENT_TYPES.get(self._item.type)

    @property
    def media_title(self) -> str | None:
        """Title of the current media.

        For a series this is the episode title, so cards can pair it with
        ``media_series_title`` the way HA expects.
        """
        item = self._item
        if item is None:
            return None
        if item.type == "series" and self._meta and item.season and item.episode:
            if episode := self._meta.episode(item.season, item.episode):
                return episode.display_title or item.name
        return item.name

    @property
    def media_series_title(self) -> str | None:
        """Show name, for series only."""
        item = self._item
        if item and item.type == "series":
            return item.name
        return None

    @property
    def media_season(self) -> str | None:
        """Season number, parsed from the watched video id."""
        item = self._item
        if item and item.season:
            return str(item.season)
        return None

    @property
    def media_episode(self) -> str | None:
        """Episode number, parsed from the watched video id."""
        item = self._item
        if item and item.episode:
            return str(item.episode)
        return None

    @property
    def media_image_url(self) -> str | None:
        """Artwork for the current media."""
        item = self._item
        return item.poster_url if item else None

    @property
    def media_image_remotely_accessible(self) -> bool:
        """Posters come from MetaHub, so HA need not proxy them."""
        return True

    @property
    def media_duration(self) -> int | None:
        """Duration of the current media, in seconds."""
        item = self._item
        return item.duration_seconds or None if item else None

    @property
    def media_position(self) -> int | None:
        """Resume position of the current media, in seconds."""
        item = self._item
        return item.position_seconds if item else None

    @property
    def media_position_updated_at(self):
        """When Stremio last wrote the resume position."""
        item = self._item
        return item.state.last_watched if item else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Metadata that has no dedicated media_player property."""
        item = self._item
        if item is None:
            return {}
        attributes: dict[str, Any] = {"progress": round(item.progress, 1)}
        if meta := self._meta:
            attributes |= {
                "description": meta.description,
                "cast": meta.cast,
                "director": meta.director,
                "writer": meta.writer,
                "genres": meta.genre_list,
                "imdb_rating": meta.rating,
                "runtime": meta.runtime,
                "awards": meta.awards,
                "status": meta.status,
                "background": meta.background,
                "logo": meta.logo,
            }
        return attributes
