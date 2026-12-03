# Dashboard card resource registration

Research and implementation for consolidated plan A4, recorded 2026-12-03.

## Current behavior

Vu+ Manager is installed as an integration. Its
[setup](../custom_components/vuplus_manager/__init__.py) serves the main card
module and its imported modules at integration static paths. In storage mode,
entry setup also registers the main module as a dashboard resource, reusing an
existing matching module. YAML-managed resources must be registered manually.
See the [installation instructions](../README.md#dashboard-card).

## Alternatives

| Approach | Benefits | Limits and risks |
|---|---|---|
| Dashboard Resources UI | Documented HA flow; one entry loads the card for dashboards without editing YAML. | Requires a manual step, a browser reload and suitable permissions. Resource changes may require cache handling. |
| Lovelace YAML resources | Documented HA flow for users managing resources in YAML. | User must edit configuration; the Resources UI does not manage resources when `resource_mode: yaml`. Reload resources or restart HA, then reload the browser. |
| `frontend.extra_module_url` | Documented HA YAML option for loading additional modules. | Still manual, not the normal dashboard-resource path. Avoid registering the same module twice. An [open HA documentation issue](https://github.com/home-assistant/contributors.home-assistant.io/issues/55) reports possible module loading-order races; this is a reported risk, not a locally reproduced result. |
| Integration calls `frontend.add_extra_js_url` | The Python helper exists in the local HA 2025.4.4 test environment and describes itself as usable by custom integrations; potentially removes manual entry. | Target HA 2026.11.3 lifecycle and dashboard behavior are unverified. The same reported loading-order issue applies. Duplicate URLs, versioned cache keys, startup order, reload, removal and existing manually registered resources require explicit design and real-HA tests. |
| Automatically add a Lovelace storage resource | Avoids a manual step in storage mode and uses the dashboard resource mechanism. | The integration uses an internal collection whose stability is unresolved in the linked HA issue. YAML resources remain manual. Target-HA installation and browser cache behavior require real-instance validation. |
| Distribute the card as a separate HACS dashboard plugin | The [Marketplace dashboard guide](https://contributors.home-assistant.io/marketplace/guides/dashboard/) describes automatic resource registration and versioned URLs for dashboard plugins. | This project is currently a HACS integration, not a dashboard-plugin repository. A separate distribution changes packaging, update and installation UX; it does not follow automatically from the current `hacs.json`. YAML-managed resources still require a user entry. Compatibility of the multi-file card packaging with supported HA versions must be checked. |

Official HA [resource documentation](https://contributors.home-assistant.io/frontend/custom-ui/resources/)
also notes that resources are loaded across dashboards and browser caches can
retain old files. Its guidance about `/local/` files being accessible without
authentication is a reason never to put secrets in frontend assets. It does
not by itself establish the authentication behavior of this integration's
static paths.

## Decision and validation

The user chose automatic storage-mode registration and a manual YAML fallback.
The integration creates one module resource, retains an existing matching
resource, and records the identity of a resource it creates so removal does
not delete a user-owned entry. Local HA 2025.4.4 tests cover setup, reload,
unload, removal, an existing entry and the YAML fallback. The collection is
not a documented stable integration API. A clean install, browser cache and
reload behavior on the target HA instance remain unverified.
