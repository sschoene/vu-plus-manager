# Vu+ Manager

A custom Home Assistant integration for accessing EPG and recording information
from a Vu+ receiver through its local OpenWebif interface.

> **Early development:** This integration is not ready for production use.
> Start with a test Home Assistant instance and a backup. The dashboard card
> supports opt-in EPG timer creation; other receiver controls are not available.

## Current features

- Connect one receiver over HTTP or HTTPS, with optional Basic authentication.
- Poll the receiver's timer and default recording lists every five minutes.
- Search the EPG on demand and compare events with existing timers.
- Query recording metadata from the default recording directory, with search,
  service filtering, sorting, and pagination.
- Report connection freshness and unavailable capabilities.
- Display EPG search results and recording metadata in a dashboard card.
- Create EPG timers after an administrator explicitly enables the verified
  capability for this receiver. This is disabled by default.

The card uses Home Assistant's authenticated WebSocket API; the integration
does not currently provide entities.
Receiver data remains on the receiver; no external cloud service is required.

### Not yet available

- Recording folder navigation and recording search/filter controls in the card.
- Saved EPG searches, bouquet navigation, and time-based EPG views.
- Manual timer creation, editing, enabling, disabling, or deleting timers.
- Stopping or deleting recordings, and AutoTimer rule management.

Live TV, playback, streaming, and receiver channel switching are outside the
project scope. Unverified receiver operations remain disabled.

## Requirements and compatibility

- Home Assistant with network access to the receiver's OpenWebif interface.
- One Vu+ receiver running OpenWebif; configure HTTP or HTTPS and, if enabled,
  OpenWebif credentials.
- [HACS](https://hacs.xyz/) for HACS installation, or filesystem access to
  the Home Assistant configuration directory for manual installation.

The intended receiver environment is VTi 15.0.04, OpenVuPlus 3.0, and
OpenWebif 1.2.0. Compatibility with all image versions and individual API
operations has not been verified. Automated tests have run against Home
Assistant 2025.4.4 with Python 3.13. The user reports successful read-only
checks on Home Assistant 2026.11.3, which has not yet been verified by the
automated test suite.

## Installation

### HACS custom repository

The user reports a successful update through this HACS custom repository on
a test instance. A fresh installation and the official HACS validator have
not yet been verified.

1. In Home Assistant, open **HACS** and select the three-dot menu.
2. Select **Custom repositories**.
3. Add `https://github.com/sschoene/vu-plus-manager` with category
   **Integration**.
4. Find **Vu+ Manager** in HACS and download it.
5. Restart Home Assistant.

See the [HACS custom repository instructions](https://hacs.xyz/docs/faq/custom_repositories/)
if the menu differs in your version.

### Manual installation

1. Download this repository.
2. Copy the complete `custom_components/vuplus_manager` directory into
   your Home Assistant configuration directory so that it contains
   `custom_components/vuplus_manager/manifest.json`.
3. Restart Home Assistant.

## Configuration

1. In Home Assistant, open **Settings → Devices & services**.
2. Select **Add integration** and search for **Vu+ Manager**.
3. Enter the receiver hostname or IP address, without a URL scheme or path.
4. Select `http` or `https`, and enter the OpenWebif port. The form defaults
   to port `80`; enter the actual configured port, including for HTTPS.
5. If OpenWebif authentication is enabled, enter its username and password.
6. Submit the form. The integration checks the timer and recording lists
   before saving the connection.

Only one receiver can be configured. If stored credentials are rejected later,
Home Assistant can prompt for updated credentials.

### Enable EPG timer creation

The feature is off by default. Only enable it in the Vu+ Manager integration's
**Configure** options after independently verifying this receiver's EPG timer
API with an isolated test and confirming cleanup. The available evidence is
for one user-tested VTi/OpenWebif combination; it does not establish support
for other receivers. Only Home Assistant administrators can create timers.
The receiver applies its configured margins and reports conflicts; conflict
behavior on the tested device remains unverified.

The integration checks the current EPG and timer list before each request and
verifies the resulting timer afterward. External receiver clients can still
race these checks. If a response or resulting state is uncertain, check the
receiver manually; do not retry blindly. An uncertain event is blocked for
the current integration session, but this in-memory block does not survive a
reload or restart. Receiver timer deletion is not implemented.

### Dashboard card

The card is bundled with the integration. Register its resource once:

1. Open **Settings → Dashboards → Resources** (the menu may be in the
   top-right corner) and select **Add resource**.
2. Set the URL to `/vuplus_manager/vuplus-manager-card.js` and select
   **JavaScript module**. Reload the browser after saving.
3. Add a manual card to a dashboard:

   ```yaml
   type: custom:vuplus-manager-card
   entry_id: CONFIG_ENTRY_ID
   ```

The same configuration is available in [examples/dashboard-card.yaml](examples/dashboard-card.yaml).
Replace `CONFIG_ENTRY_ID` with the Vu+ Manager config entry ID. For example,
an authenticated Home Assistant WebSocket client can request
`{"id": 1, "type": "config_entries/get", "domain": "vuplus_manager"}` and
use the returned `entry_id`. This is not the receiver's IP address.

The card displays status, EPG search, timer matches and paginated recordings.
When enabled for a verified receiver, administrators can confirm creation
from an eligible EPG result. Automatic display refresh and other timer or
recording actions are not yet available. Use **Refresh** to reload the displayed
status and data. For YAML-managed dashboard resources, see the
[Home Assistant resource instructions](https://contributors.home-assistant.io/frontend/custom-ui/resources/).
The card uses English by default and switches to German when the Home Assistant
interface language is German.

### Security

HTTP sends Basic authentication credentials unencrypted over the network. Use
HTTPS with a certificate trusted by Home Assistant when available. Credentials
are stored in the Home Assistant config entry and are not returned by the
integration's WebSocket commands. Recording filesystem paths are not returned
by the recording list command.

## Using the current API

These commands are intended for developers or custom clients. Send
them through an authenticated Home Assistant WebSocket connection, including
the normal request `id`. Replace `CONFIG_ENTRY_ID` with the integration's
config entry ID; it is not the receiver's IP address.

### Status

```json
{"id": 1, "type": "vuplus_manager/status", "entry_id": "CONFIG_ENTRY_ID"}
```

The result includes `available`, `stale`, `last_success`, and capability
information. A stale result indicates that the most recent refresh failed.

### EPG search

```json
{"id": 2, "type": "vuplus_manager/epg/search", "entry_id": "CONFIG_ENTRY_ID", "query": "Formula 1"}
```

Results include Unix start and end timestamps and `timer_status`: `active`,
`disabled`, `none`, or `unknown`. A stale timer snapshot or insufficient
matching information results in `unknown`. The search runs on demand and does
not create timers.

### Create EPG timer

The admin-only `vuplus_manager/timer/create` command requires `entry_id`,
the original search `query`, `sref`, `event_id`, `begin_timestamp`,
`end_timestamp`, and `confirm: true`. It rechecks the event and timer list
and returns success only after the resulting active timer is observed. A
receiver rejection or an uncertain result is returned as an error. This
action has not yet been tested end-to-end from the Home Assistant card on a
real receiver.

### Recording list

```json
{"id": 3, "type": "vuplus_manager/recordings/list", "entry_id": "CONFIG_ENTRY_ID", "query": "", "sort": "date_desc", "offset": 0, "limit": 50}
```

`query` and `service` are optional; `service` matches the receiver's service
name exactly. Sort values are `date_desc` (default), `date_asc`, and `title`.
The default page size is 50 and the maximum is 100. The response includes
`recordings`, `total`, `offset`, `stale`, and `last_success`. Only the
receiver's default recording directory is queried.

## Troubleshooting

- **Cannot connect:** Check that OpenWebif is running and reachable from Home
  Assistant, and that the host, protocol, and port are correct. For HTTPS,
  check certificate trust.
- **Authentication failed:** Check the OpenWebif credentials and complete
  reauthentication if prompted.
- **No results:** Check that the receiver has EPG data or recordings in its
  default recording directory. An empty successful search is different from
  an API error.
- **Data is stale:** The most recent polling attempt failed. Check receiver
  availability and the Home Assistant logs under **Settings → System → Logs**.

For unresolved problems, open an [issue](https://github.com/sschoene/vu-plus-manager/issues)
with the Home Assistant, integration, receiver image, and OpenWebif versions
and relevant error details. Remove passwords, tokens, private addresses,
recording paths, and other personal data before sharing logs.

## Development

Run the test suite from the project directory:

```bash
.venv/bin/python -m pytest -q
node --test tests/frontend/*.test.cjs
```

The existing test environment uses Python 3.13, `pytest`, `pytest-asyncio`,
`pytest-aiohttp`, and `pytest-homeassistant-custom-component`. No dependency
lockfile or automated setup is provided yet.
The current validation evidence and remaining gaps are recorded in
[docs/runtime-validation-report.md](docs/runtime-validation-report.md).
Prepared receiver API checks and safety instructions are available in
[bruno/README.md](bruno/README.md).

## License

[MIT](LICENSE)
