"""Tests for adding an account and logging in again."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry
from stremio_api import StremioAuthError, StremioConnectionError

from custom_components.stremio.const import (
    CONF_AUTH_KEY,
    CONF_EMAIL,
    CONF_PASSWORD,
    DOMAIN,
)

from .conftest import EMAIL, USER_ID

LOGIN = {CONF_EMAIL: EMAIL, CONF_PASSWORD: "example-password"}


async def _submit_login(hass: HomeAssistant):
    form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert form["type"] is FlowResultType.FORM
    return await hass.config_entries.flow.async_configure(form["flow_id"], LOGIN)


async def test_a_new_account_stores_the_key_and_not_the_password(
    hass: HomeAssistant, client: AsyncMock
) -> None:
    result = await _submit_login(hass)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_EMAIL: EMAIL, CONF_AUTH_KEY: "new-auth-key"}
    assert result["result"].unique_id == USER_ID


@pytest.mark.parametrize(
    ("failure", "error"),
    [
        (StremioAuthError("no"), "invalid_auth"),
        (StremioConnectionError("no"), "cannot_connect"),
        (RuntimeError("no"), "unknown"),
    ],
)
async def test_a_failed_login_can_be_tried_again(
    hass: HomeAssistant, client: AsyncMock, failure: Exception, error: str
) -> None:
    client.login.side_effect = failure
    result = await _submit_login(hass)
    assert result["errors"] == {"base": error}

    client.login.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], LOGIN)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_the_same_account_is_added_once(
    hass: HomeAssistant, client: AsyncMock, config_entry: MockConfigEntry
) -> None:
    result = await _submit_login(hass)
    assert result["reason"] == "already_configured"


async def test_logging_in_again_replaces_the_key(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    form = await loaded_entry.start_reauth_flow(hass)
    assert form["description_placeholders"]["email"] == EMAIL

    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {CONF_PASSWORD: "example-password"}
    )
    await hass.async_block_till_done()

    assert result["reason"] == "reauth_successful"
    assert loaded_entry.data[CONF_AUTH_KEY] == "new-auth-key"


async def test_an_old_entry_with_an_expired_session_cannot_log_in_again(
    hass: HomeAssistant, client: AsyncMock, entry_of_0_1_0: MockConfigEntry
) -> None:
    form = await entry_of_0_1_0.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {CONF_PASSWORD: "example-password"}
    )
    assert result["reason"] == "reauth_unsupported"
