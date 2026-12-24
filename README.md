# Stremio for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
![Version](https://img.shields.io/badge/version-1.0.0-blue.svg)

Brings your [Stremio](https://www.stremio.com/) account into Home Assistant: what you are
watching, how far you got, what is next, and what your library looks like.

> [!IMPORTANT]
> This is an **unofficial** integration and is not affiliated with or endorsed by Stremio.

## What it can and cannot do

Stremio's cloud API exposes your **library and watch history**. It has no endpoint to
start, pause or seek playback, so this integration is a read-only mirror of your account.
The media player entity exists so media cards and automations have something to bind to;
it deliberately advertises no playback features.

## Entities

One device is created per account. All entities share a single 5-minute poll, and the
poll first checks a cheap change fingerprint before pulling the library again.

### Sensors

| Entity | State | Notable attributes |
| --- | --- | --- |
| Now watching | Title at the top of Continue Watching | progress, position/duration, season, episode, poster, description, cast, director, writer, genres, IMDb rating, runtime, awards, status, background, logo, trailer, episode title & overview |
| Watch progress | Percentage through that title | — |
| Continue watching | Number of unfinished titles | `items`: the shelf in Stremio's own order |
| Next episode | Title of the episode after the current one | show, season, episode, overview, air date, thumbnail |
| Upcoming episodes | Count of unaired episodes of the current show | `episodes` (next 10) — *disabled by default* |
| IMDb rating | Rating of the current title | — |
| Library size | Total items | breakdown by type, saved count, completed count |
| Movies | Movies in the library | — |
| Series | Series in the library | — |
| Channels | Live TV / channel entries | *disabled by default* |
| Completed | Titles watched to the end | — |
| Watch time | Lifetime hours watched | — |
| Latest addition | Most recently added title | id, type, poster, added at |
| New episodes | Pending Stremio notifications | `items` with video id, title, release date |
| Addons | Installed addon count (diagnostic) | per-addon name/version/resources/types, plus stream, catalog and subtitle provider counts |

### Binary sensors

| Entity | Meaning |
| --- | --- |
| Watching | An unfinished title is at the top of Continue Watching |
| Premium | Account has an active Stremio premium subscription (diagnostic) |
| Trakt connected | Account is linked to Trakt (diagnostic) |

### Media player

Reflects the last watched item: title, series title, season, episode, poster, duration
and resume position. It reports `playing` when Stremio wrote progress in the last 15
minutes, `paused` otherwise, and `idle` when nothing is in progress.

## Services

### `stremio.get_streams`

Asks your installed addons for playable streams for a title.

```yaml
action: stremio.get_streams
data:
  type: series
  id: tt0903747:4:12
response_variable: result
```

Returns `{"streams": [...]}` and also fires a `stremio_streams_received` event with the
same payload, so both script and automation styles work.

## Installation

### HACS

1. Open **HACS** → three-dot menu → **Custom repositories**.
2. Add `https://github.com/AboveColin/stremio-ha` as an **Integration** repository.
3. Install **Stremio** and restart Home Assistant.

### Manual

Copy `custom_components/stremio` into your Home Assistant `custom_components` directory
and restart.

## Setup

**Settings → Devices & Services → Add Integration → Stremio**, then enter your Stremio
email and password. Home Assistant stores the resulting auth key, not your password. If
Stremio later invalidates the session, a reauth prompt asks for the password again.

## Upgrading from 0.1.x

1.0.0 is a rewrite, and some entities changed:

- The separate **Cast**, **Director**, **Genres** and **Description** text sensors are
  gone. Their values are attributes of **Now watching**. Long text no longer risks
  hitting Home Assistant's 255-character state limit.
- The **media browser (media source)** was removed. It listed your library but could not
  actually resolve anything playable.
- The **user** sensor was removed. Premium and Trakt status are binary sensors.
- Season and episode numbers are now correct. Stremio's API always reports `0` for both,
  so they are parsed out of the watched video id.
- **Movies**, **Series**, **Library size**, **Total watch time**, **Latest addition**, the
  addon count, the IMDb rating and the current title keep their entity IDs and history.
  Entities that are new in 1.0.0 get their entity ID from their new name.
- `media_player` reports `paused` for an unfinished title that you are not watching now, and
  `idle` when there is none. 0.1.x reported `idle` and `off`.
- The first start stores the email address of your account, so that you can log in again when
  the session expires. If the session has expired before you upgrade, remove the entry and
  add it again.

Home Assistant 2025.3 or newer is required.

## Troubleshooting

Download diagnostics from the integration page. They include coordinator state, library
counts and installed addons, and redact your auth key, email and addon transport URLs
(debrid addons embed API keys in those).

## Credits

- Data provided by the [Stremio](https://www.stremio.com/) API, metadata by Cinemeta and
  artwork by MetaHub.
- Built on the [stremio-api](https://pypi.org/project/stremio-api/) Python package.

## Supporting the project

This project is free and stays free. If it is useful to you, you can support its
development through [GitHub Sponsors](https://github.com/sponsors/AboveColin).
Sponsorship is voluntary and unlocks nothing: every feature, fix and security
update ships in the public release.

---
Created and maintained by [@AboveColin](https://github.com/AboveColin)
