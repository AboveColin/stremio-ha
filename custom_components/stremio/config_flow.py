"""Config flow for the Stremio integration."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.httpx_client import get_async_client
from stremio_api import StremioAPIClient, StremioAuthError, StremioConnectionError

from .const import CONF_AUTH_KEY, CONF_EMAIL, CONF_PASSWORD, DOMAIN

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EMAIL): str,
        vol.Required(CONF_PASSWORD): str,
    }
)

STEP_REAUTH_DATA_SCHEMA = vol.Schema({vol.Required(CONF_PASSWORD): str})


class StremioConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the Stremio config flow."""

    VERSION = 1
    MINOR_VERSION = 2

    def __init__(self) -> None:
        """Initialise the flow."""
        self._reauth_email: str | None = None

    async def _async_authenticate(self, email: str, password: str) -> tuple[str, str]:
        """Log in and return the auth key plus the account id."""
        client = StremioAPIClient("", client=get_async_client(self.hass))
        auth_key = await client.login(email, password)
        user = await client.get_user()
        return auth_key, user.id

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            email = user_input[CONF_EMAIL]
            try:
                auth_key, user_id = await self._async_authenticate(
                    email, user_input[CONF_PASSWORD]
                )
            except StremioAuthError:
                errors["base"] = "invalid_auth"
            except StremioConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001 - a config flow must never crash HA
                _LOGGER.exception("Unexpected error authenticating with Stremio")
                errors["base"] = "unknown"
            else:
                # Keyed on the account, so the same account cannot be added
                # twice even though the auth key differs on every login.
                await self.async_set_unique_id(user_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"Stremio ({email})",
                    data={CONF_EMAIL: email, CONF_AUTH_KEY: auth_key},
                )

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_DATA_SCHEMA, errors=errors
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle an expired Stremio session."""
        self._reauth_email = entry_data.get(CONF_EMAIL)
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the password again and mint a fresh auth key."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        email = self._reauth_email or entry.data.get(CONF_EMAIL)

        if user_input is not None:
            if not email:
                # 0.1.0 did not store the email address. The first start of a
                # newer version adds it, unless the session had expired by then.
                return self.async_abort(reason="reauth_unsupported")
            try:
                auth_key, _ = await self._async_authenticate(
                    email, user_input[CONF_PASSWORD]
                )
            except StremioAuthError:
                errors["base"] = "invalid_auth"
            except StremioConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error re-authenticating with Stremio")
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={CONF_EMAIL: email, CONF_AUTH_KEY: auth_key},
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=STEP_REAUTH_DATA_SCHEMA,
            description_placeholders={"email": email or "?"},
            errors=errors,
        )
