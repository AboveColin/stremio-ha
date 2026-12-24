"""Tests for what the entities show."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from stremio_api import LibraryItem


async def test_sensors(hass: HomeAssistant, loaded_entry: MockConfigEntry) -> None:
    expected = {
        "now_watching": "Breaking Bad",
        "watch_progress": "50.0",
        "continue_watching": "1",
        "next_episode": "Cat's in the Bag...",
        "imdb_rating": "9.5",
        "library_size": "2",
        "movies": "1",
        "series": "1",
        "completed": "1",
        "watch_time": "4.0",
        "new_episodes": "0",
        "addons": "1",
    }
    states = {key: hass.states.get(f"sensor.stremio_{key}").state for key in expected}
    assert states == expected

    now_watching = hass.states.get("sensor.stremio_now_watching").attributes
    assert (now_watching["season"], now_watching["episode"]) == (1, 1)
    assert now_watching["cast"] == ["Bryan Cranston"]


async def test_binary_sensors(hass: HomeAssistant, loaded_entry: MockConfigEntry) -> None:
    states = {
        key: hass.states.get(f"binary_sensor.stremio_{key}").state
        for key in ("watching", "premium", "trakt_connected")
    }
    assert states == {"watching": "on", "premium": "off", "trakt_connected": "off"}


async def test_media_player_shows_the_episode(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    player = hass.states.get("media_player.stremio")
    assert player.state == "playing"
    assert player.attributes["media_series_title"] == "Breaking Bad"
    assert player.attributes["media_title"] == "Pilot"
    assert player.attributes["media_position"] == 1500


async def test_media_player_is_paused_and_then_idle(
    hass: HomeAssistant,
    client: AsyncMock,
    loaded_entry: MockConfigEntry,
    series: LibraryItem,
) -> None:
    async def refresh(library: list[LibraryItem]) -> str:
        client.get_library.return_value = library
        client.get_library_fingerprint.return_value = str(len(library))
        await loaded_entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        return hass.states.get("media_player.stremio").state

    series.state.last_watched = dt_util.utcnow() - timedelta(hours=1)
    assert await refresh([series]) == "paused"
    assert await refresh([]) == "idle"
    assert hass.states.get("sensor.stremio_now_watching").state == "unknown"
    assert hass.states.get("binary_sensor.stremio_watching").state == "off"
