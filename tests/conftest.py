"""Shared fixtures for the Stremio tests."""

from __future__ import annotations

from collections.abc import Generator
from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from stremio_api import Addon, LibraryItem, Meta, Stream, User

from custom_components.stremio.const import CONF_AUTH_KEY, CONF_EMAIL, DOMAIN

EMAIL = "someone@example.com"
AUTH_KEY = "example-auth-key"
USER_ID = "0123456789abcdef"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from custom_components."""


def library_item(item_id: str, name: str, content_type: str, **state) -> LibraryItem:
    """Return a library item in the shape the API sends."""
    return LibraryItem(
        **{
            "_id": item_id,
            "_ctime": "2026-01-01T10:00:00.000Z",
            "name": name,
            "type": content_type,
            "removed": False,
            "temp": False,
            "state": state,
        }
    )


@pytest.fixture
def series() -> LibraryItem:
    """Return a series that is halfway through an episode."""
    return library_item(
        "tt0903747",
        "Breaking Bad",
        "series",
        lastWatched=(dt_util.utcnow() - timedelta(minutes=5)).isoformat(),
        timeOffset=1_500_000,
        duration=3_000_000,
        overallTimeWatched=7_200_000,
        video_id="tt0903747:1:1",
    )


@pytest.fixture
def movie() -> LibraryItem:
    """Return a movie that was watched to the end."""
    return library_item(
        "tt0111161",
        "The Shawshank Redemption",
        "movie",
        lastWatched="2026-01-02T10:00:00.000Z",
        overallTimeWatched=7_200_000,
        timesWatched=1,
    )


@pytest.fixture
def client(series: LibraryItem, movie: LibraryItem) -> Generator[AsyncMock]:
    """Replace the API client in the integration and in the config flow."""
    client = AsyncMock()
    client.login.return_value = "new-auth-key"
    client.get_user.return_value = User(**{"_id": USER_ID, "email": EMAIL})
    client.get_library_fingerprint.return_value = "first"
    client.get_library.return_value = [series, movie]
    client.get_notifications.return_value = []
    client.get_addons.return_value = [
        Addon(
            transportUrl="https://addon.example.com/secret-key/manifest.json",
            manifest={
                "id": "com.example.addon",
                "name": "Example addon",
                "version": "1.2.3",
                "types": ["movie", "series"],
                "resources": ["stream"],
            },
        )
    ]
    client.get_meta.return_value = Meta(
        id="tt0903747",
        type="series",
        name="Breaking Bad",
        imdbRating="9.5",
        cast=["Bryan Cranston"],
        videos=[
            {"id": "tt0903747:1:1", "name": "Pilot", "season": 1, "episode": 1},
            {"id": "tt0903747:1:2", "name": "Cat's in the Bag...", "season": 1, "episode": 2},
        ],
    )
    client.get_streams.return_value = [
        Stream(name="1080p", url="https://example.com/video.mp4", addon_name="Example addon")
    ]
    with (
        patch("custom_components.stremio.StremioAPIClient", return_value=client),
        patch("custom_components.stremio.config_flow.StremioAPIClient", return_value=client),
    ):
        yield client


@pytest.fixture
def config_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return an entry as the current version creates it."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=f"Stremio ({EMAIL})",
        unique_id=USER_ID,
        minor_version=2,
        data={CONF_EMAIL: EMAIL, CONF_AUTH_KEY: AUTH_KEY},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def entry_of_0_1_0(hass: HomeAssistant) -> MockConfigEntry:
    """Return an entry as release 0.1.0 created it."""
    entry = MockConfigEntry(
        domain=DOMAIN, title=f"Stremio ({EMAIL})", data={CONF_AUTH_KEY: AUTH_KEY}
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def loaded_entry(
    hass: HomeAssistant, client: AsyncMock, config_entry: MockConfigEntry
) -> MockConfigEntry:
    """Return the entry after setup."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry
