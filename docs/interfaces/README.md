# Interface documentation

This reference describes the interfaces implemented by Vu+ Manager, not the
complete OpenWebif or AutoTimer API. It is intended for integration
maintainers and clients of the Home Assistant WebSocket commands.

- [Home Assistant WebSocket API](home-assistant-websocket.md): commands,
  parameters, public data and result shapes.
- [OpenWebif and AutoTimer](openwebif-autotimer.md): receiver endpoints used
  by the integration, transport and response handling.
- [Safety and evidence](safety-and-evidence.md): authorization, opt-ins,
  uncertainty, time semantics and the limits of receiver verification.

## Architecture

```text
Dashboard card or other HA client
    | authenticated HA WebSocket messages
    v
Vu+ Manager WebSocket handlers and coordinator
    | HTTP(S), optional Basic authentication
    v
OpenWebif JSON API and AutoTimer XML API on the receiver
```

The integration currently configures one receiver. The browser does not need
the receiver address or credentials. Recording paths stay on the backend;
the browser uses opaque folder and action tokens instead. EPG and service
references are exposed where needed for browsing and timer creation, so they
should still be treated as potentially private receiver data.

The WebSocket command schemas and receiver client are defined in
[websocket_api.py](../../custom_components/vuplus_manager/websocket_api.py),
[websocket_autotimer.py](../../custom_components/vuplus_manager/websocket_autotimer.py),
[websocket_recordings.py](../../custom_components/vuplus_manager/websocket_recordings.py)
and [client.py](../../custom_components/vuplus_manager/client.py). The
implementation is authoritative if this document and code differ.

The sanitized [receiver acceptance record](../device-acceptance.md) separates
actual receiver observations from local tests and outstanding acceptance.
The [Bruno collection](../../bruno/README.md) contains optional receiver
probes; its write requests must not be run as a collection.
