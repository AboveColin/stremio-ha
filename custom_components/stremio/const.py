"""Constants for the Stremio integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "stremio"

CONF_AUTH_KEY = "auth_key"
CONF_EMAIL = "email"
CONF_PASSWORD = "password"

MANUFACTURER = "Stremio"

# The Stremio cloud only changes when the user watches something. The
# coordinator checks datastoreMeta first and only pulls the full library when
# something actually moved, so polling this often stays cheap.
DEFAULT_SCAN_INTERVAL = timedelta(minutes=5)

# How many Continue Watching entries to expose as attributes.
CONTINUE_WATCHING_LIMIT = 10

# HA truncates any state over 255 characters, so long text lives in attributes.
MAX_STATE_LENGTH = 255

SERVICE_GET_STREAMS = "get_streams"

EVENT_STREAMS_RECEIVED = f"{DOMAIN}_streams_received"

ATTR_CONTENT_TYPE = "type"
ATTR_CONTENT_ID = "id"
