"""Sensor platform for Stremio."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import StremioConfigEntry
from .const import MAX_STATE_LENGTH
from .coordinator import StremioData
from .entity import StremioEntity

_LOGGER = logging.getLogger(__name__)

# Stremio types that are neither movies nor series (live TV, channels).
_OTHER_TYPES = ("tv", "channel", "other")


@dataclass(frozen=True, kw_only=True)
class StremioSensorDescription(SensorEntityDescription):
    """Describes a Stremio sensor."""

    value_fn: Callable[[StremioData], Any]
    attributes_fn: Callable[[StremioData], dict[str, Any]] | None = None


def _truncate(text: str | None) -> str | None:
    """Keep a state string inside HA's 255-character limit."""
    if text and len(text) > MAX_STATE_LENGTH:
        return f"{text[: MAX_STATE_LENGTH - 1]}…"
    return text


def _item_attributes(data: StremioData) -> dict[str, Any]:
    """Everything worth knowing about the item being watched right now."""
    item = data.current
    if item is None:
        return {}

    meta = data.current_meta
    attributes: dict[str, Any] = {
        "id": item.id,
        "type": item.type,
        "progress": round(item.progress, 1),
        "position_seconds": item.position_seconds,
        "duration_seconds": item.duration_seconds,
        "season": item.season,
        "episode": item.episode,
        "poster": item.poster_url,
        "last_watched": item.state.last_watched,
        "times_watched": item.state.times_watched,
        "in_library": not item.removed,
    }

    if meta is not None:
        # Long text belongs here, not in a state that HA would truncate.
        attributes |= {
            "description": meta.description,
            "cast": meta.cast,
            "director": meta.director,
            "writer": meta.writer,
            "genres": meta.genre_list,
            "imdb_rating": meta.rating,
            "runtime": meta.runtime,
            "release_info": meta.release_info,
            "status": meta.status,
            "awards": meta.awards,
            "background": meta.background,
            "logo": meta.logo,
            "trailer_youtube_id": meta.trailer_youtube_id,
        }
        if item.season and item.episode:
            if episode := meta.episode(item.season, item.episode):
                attributes["episode_title"] = episode.display_title
                attributes["episode_overview"] = episode.overview
    return attributes


def _continue_watching_attributes(data: StremioData) -> dict[str, Any]:
    """The Continue Watching shelf, in the order Stremio shows it."""
    return {
        "items": [
            {
                "name": item.name,
                "type": item.type,
                "id": item.id,
                "progress": round(item.progress, 1),
                "season": item.season,
                "episode": item.episode,
                "poster": item.poster_url,
                "last_watched": item.state.last_watched,
            }
            for item in data.continue_watching
        ]
    }


def _library_attributes(data: StremioData) -> dict[str, Any]:
    """Library breakdown per Stremio content type."""
    breakdown: dict[str, int] = {}
    for item in data.library:
        breakdown[item.type] = breakdown.get(item.type, 0) + 1
    return {
        "by_type": breakdown,
        "saved_count": sum(1 for item in data.library if not item.removed),
        "completed_count": sum(1 for item in data.library if item.watched),
    }


def _addon_attributes(data: StremioData) -> dict[str, Any]:
    """Installed addons and what each one provides."""
    return {
        "addons": [
            {
                "name": addon.manifest.name,
                "version": addon.manifest.version,
                "resources": addon.manifest.resource_names,
                "types": addon.manifest.types,
                "official": addon.is_protected,
            }
            for addon in data.addons
        ],
        "stream_providers": sum(
            1 for addon in data.addons if addon.manifest.supports("stream")
        ),
        "catalog_providers": sum(
            1 for addon in data.addons if addon.manifest.supports("catalog")
        ),
        "subtitle_providers": sum(
            1 for addon in data.addons if addon.manifest.supports("subtitles")
        ),
    }


def _latest_addition_attributes(data: StremioData) -> dict[str, Any]:
    item = data.latest_addition
    if item is None:
        return {}
    return {
        "id": item.id,
        "type": item.type,
        "poster": item.poster_url,
        "added_at": item.ctime,
    }


def _next_episode(data: StremioData):
    """The episode that follows the one currently being watched."""
    item = data.current
    meta = data.current_meta
    if item is None or meta is None or not item.season or not item.episode:
        return None
    return meta.next_episode_after(item.season, item.episode)


def _next_episode_attributes(data: StremioData) -> dict[str, Any]:
    episode = _next_episode(data)
    if episode is None:
        return {}
    show = data.current
    return {
        "show": show.name if show else None,
        "season": episode.season,
        "episode": episode.episode,
        "title": episode.name,
        "overview": episode.overview,
        "air_date": episode.air_date,
        "thumbnail": episode.thumbnail,
    }


def _upcoming_attributes(data: StremioData) -> dict[str, Any]:
    """Unaired episodes of the show being watched."""
    meta = data.current_meta
    if meta is None:
        return {}
    upcoming = meta.upcoming_episodes(dt_util.utcnow())
    return {
        "episodes": [
            {
                "season": episode.season,
                "episode": episode.episode,
                "title": episode.name,
                "air_date": episode.air_date,
            }
            for episode in upcoming[:10]
        ]
    }


def _notification_attributes(data: StremioData) -> dict[str, Any]:
    return {
        "items": [
            {
                "id": notification.meta_id or notification.id,
                "video_id": notification.video_id,
                "title": notification.title,
                "released": notification.released,
            }
            for notification in data.notifications
        ]
    }


SENSORS: tuple[StremioSensorDescription, ...] = (
    StremioSensorDescription(
        key="now_watching",
        translation_key="now_watching",
        value_fn=lambda data: _truncate(data.current.name) if data.current else None,
        attributes_fn=_item_attributes,
    ),
    StremioSensorDescription(
        key="watch_progress",
        translation_key="watch_progress",
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value_fn=lambda data: round(data.current.progress, 1) if data.current else None,
    ),
    StremioSensorDescription(
        key="continue_watching",
        translation_key="continue_watching",
        native_unit_of_measurement="titles",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: sum(
            1 for item in data.library if item.is_in_continue_watching
        ),
        attributes_fn=_continue_watching_attributes,
    ),
    StremioSensorDescription(
        key="next_episode",
        translation_key="next_episode",
        value_fn=lambda data: (
            episode.display_title if (episode := _next_episode(data)) else None
        ),
        attributes_fn=_next_episode_attributes,
    ),
    StremioSensorDescription(
        key="upcoming_episodes",
        translation_key="upcoming_episodes",
        native_unit_of_measurement="episodes",
        entity_registry_enabled_default=False,
        value_fn=lambda data: (
            len(data.current_meta.upcoming_episodes(dt_util.utcnow()))
            if data.current_meta
            else 0
        ),
        attributes_fn=_upcoming_attributes,
    ),
    StremioSensorDescription(
        key="imdb_rating",
        translation_key="imdb_rating",
        suggested_display_precision=1,
        value_fn=lambda data: data.current_meta.rating if data.current_meta else None,
    ),
    StremioSensorDescription(
        key="library_size",
        translation_key="library_size",
        native_unit_of_measurement="titles",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: len(data.library),
        attributes_fn=_library_attributes,
    ),
    StremioSensorDescription(
        key="movies",
        translation_key="movies",
        native_unit_of_measurement="titles",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.count_type("movie"),
    ),
    StremioSensorDescription(
        key="series",
        translation_key="series",
        native_unit_of_measurement="titles",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.count_type("series"),
    ),
    StremioSensorDescription(
        key="channels",
        translation_key="channels",
        native_unit_of_measurement="titles",
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        value_fn=lambda data: sum(data.count_type(t) for t in _OTHER_TYPES),
    ),
    StremioSensorDescription(
        key="completed",
        translation_key="completed",
        native_unit_of_measurement="titles",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: sum(1 for item in data.library if item.watched),
    ),
    StremioSensorDescription(
        key="watch_time",
        translation_key="watch_time",
        native_unit_of_measurement=UnitOfTime.HOURS,
        # Lifetime total from Stremio, so it only ever grows.
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
        value_fn=lambda data: round(data.total_watch_seconds / 3600, 2),
    ),
    StremioSensorDescription(
        key="latest_addition",
        translation_key="latest_addition",
        value_fn=lambda data: (
            _truncate(item.name) if (item := data.latest_addition) else None
        ),
        attributes_fn=_latest_addition_attributes,
    ),
    StremioSensorDescription(
        key="new_episodes",
        translation_key="new_episodes",
        native_unit_of_measurement="episodes",
        value_fn=lambda data: len(data.notifications),
        attributes_fn=_notification_attributes,
    ),
    StremioSensorDescription(
        key="addons",
        translation_key="addons",
        native_unit_of_measurement="addons",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: len(data.addons),
        attributes_fn=_addon_attributes,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: StremioConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Stremio sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        StremioSensor(coordinator, entry, description) for description in SENSORS
    )


class StremioSensor(StremioEntity, SensorEntity):
    """A Stremio sensor described by a StremioSensorDescription."""

    entity_description: StremioSensorDescription

    def __init__(self, coordinator, entry, description: StremioSensorDescription) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator, entry)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"

    @property
    def native_value(self) -> Any:
        """Return the sensor's state."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the sensor's attributes, if it has any."""
        if self.entity_description.attributes_fn is None:
            return None
        return self.entity_description.attributes_fn(self.coordinator.data)
