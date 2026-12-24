"""Tests for setup, polling, the upgrade from 0.1.0, the action and diagnostics."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
)
from stremio_api import StremioAuthError, StremioConnectionError

from custom_components.stremio.const import (
    CONF_EMAIL,
    DOMAIN,
    EVENT_STREAMS_RECEIVED,
    SERVICE_GET_STREAMS,
)
from custom_components.stremio.diagnostics import async_get_config_entry_diagnostics

from .conftest import AUTH_KEY, EMAIL, USER_ID


async def test_an_entry_loads_and_unloads(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, caplog: pytest.LogCaptureFixture
) -> None:
    assert loaded_entry.state is ConfigEntryState.LOADED
    assert "Detected that custom integration" not in caplog.text

    assert await hass.config_entries.async_unload(loaded_entry.entry_id)
    assert loaded_entry.state is ConfigEntryState.NOT_LOADED


async def test_an_api_that_is_down_is_tried_again(
    hass: HomeAssistant, client: AsyncMock, config_entry: MockConfigEntry
) -> None:
    client.get_user.side_effect = StremioConnectionError("down")
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_an_expired_session_asks_for_the_password(
    hass: HomeAssistant, client: AsyncMock, config_entry: MockConfigEntry
) -> None:
    client.get_user.side_effect = StremioAuthError("Session does not exist")
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    (flow,) = hass.config_entries.flow.async_progress()
    assert flow["context"]["source"] == "reauth"


async def test_the_library_is_fetched_again_only_after_a_change(
    hass: HomeAssistant, client: AsyncMock, loaded_entry: MockConfigEntry
) -> None:
    coordinator = loaded_entry.runtime_data
    await coordinator.async_refresh()
    assert client.get_library.await_count == 1

    client.get_library_fingerprint.return_value = "second"
    await coordinator.async_refresh()
    assert client.get_library.await_count == 2


async def test_no_metadata_does_not_break_the_update(
    hass: HomeAssistant, client: AsyncMock, config_entry: MockConfigEntry
) -> None:
    client.get_meta.side_effect = StremioConnectionError("Cinemeta is down")
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.stremio_now_watching").state == "Breaking Bad"
    assert hass.states.get("sensor.stremio_imdb_rating").state == "unknown"


async def test_an_upgrade_from_0_1_0_keeps_entities_and_completes_the_entry(
    hass: HomeAssistant, client: AsyncMock, entry_of_0_1_0: MockConfigEntry
) -> None:
    registry = er.async_get(hass)

    def entity_of_0_1_0(platform: str, key: str, object_id: str) -> str:
        return registry.async_get_or_create(
            platform,
            DOMAIN,
            f"{entry_of_0_1_0.entry_id}_{key}",
            suggested_object_id=object_id,
            config_entry=entry_of_0_1_0,
        ).entity_id

    kept = {
        entity_of_0_1_0("sensor", "library_size", "stremio_library_size"): "2",
        entity_of_0_1_0("sensor", "library_movies", "stremio_movies"): "1",
        entity_of_0_1_0("sensor", "library_series", "stremio_series"): "1",
        entity_of_0_1_0(
            "sensor", "current_watching", "stremio_current_watching"
        ): "Breaking Bad",
        entity_of_0_1_0("sensor", "current_rating", "stremio_current_imdb_rating"): "9.5",
        entity_of_0_1_0("sensor", "addons_count", "stremio_addons_installed"): "1",
        entity_of_0_1_0("sensor", "watch_time", "stremio_total_watch_time"): "4.0",
        entity_of_0_1_0("media_player", "media_player", "stremio_account"): "playing",
    }
    removed = [
        entity_of_0_1_0("sensor", key, f"stremio_{key}")
        for key in (
            "user",
            "current_cast",
            "current_director",
            "current_genres",
            "current_description",
        )
    ]

    assert await hass.config_entries.async_setup(entry_of_0_1_0.entry_id)
    await hass.async_block_till_done()

    assert {entity_id: hass.states.get(entity_id).state for entity_id in kept} == kept
    assert [registry.async_get(entity_id) for entity_id in removed] == [None] * 5
    assert entry_of_0_1_0.minor_version == 2
    assert entry_of_0_1_0.unique_id == USER_ID
    assert entry_of_0_1_0.data[CONF_EMAIL] == EMAIL


async def test_an_old_entry_of_an_account_that_was_added_twice_still_loads(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    entry_of_0_1_0: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert await hass.config_entries.async_setup(entry_of_0_1_0.entry_id)
    await hass.async_block_till_done()

    assert entry_of_0_1_0.state is ConfigEntryState.LOADED
    assert entry_of_0_1_0.unique_id is None
    assert "already in use" not in caplog.text


async def test_get_streams_returns_the_streams_and_fires_an_event(
    hass: HomeAssistant, client: AsyncMock, loaded_entry: MockConfigEntry
) -> None:
    events = async_capture_events(hass, EVENT_STREAMS_RECEIVED)
    title = {"type": "movie", "id": "tt0111161"}

    response = await hass.services.async_call(
        DOMAIN, SERVICE_GET_STREAMS, title, blocking=True, return_response=True
    )

    (stream,) = response["streams"]
    assert stream["url"] == "https://example.com/video.mp4"
    assert stream["addon"] == "Example addon"
    assert events[0].data == {**title, "streams": response["streams"]}


async def test_diagnostics_hold_no_secrets_and_no_titles(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    diagnostics = await async_get_config_entry_diagnostics(hass, loaded_entry)
    text = json.dumps(diagnostics, default=str)

    assert diagnostics["library"]["total"] == 2
    for private in (AUTH_KEY, EMAIL, "secret-key", "Breaking Bad"):
        assert private not in text
