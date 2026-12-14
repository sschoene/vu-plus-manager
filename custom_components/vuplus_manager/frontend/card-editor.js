import { de } from "./translations/de.js";
import { english } from "./translations/en.js";
import { buttonIconStyles } from "./card-layout.js";

export class VuPlusManagerCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = null;
    this._hass = null;
    this._entries = null;
    this._loading = false;
    this._error = false;
  }

  setConfig(config) {
    this._config = { ...config };
    this._selectOnlyEntry();
    this._render();
  }

  set hass(hass) {
    const languageChanged = this._hass?.language !== hass.language;
    this._hass = hass;
    if (languageChanged) this._render();
    if (this._entries === null && !this._loading && !this._error) this._loadEntries();
  }

  _t(key) {
    return this._hass?.language?.toLowerCase().startsWith("de") ? de[key] : english[key];
  }

  async _loadEntries() {
    this._loading = true;
    this._error = false;
    this._render();
    try {
      const entries = await this._hass.callWS({ type: "config_entries/get", domain: "vuplus_manager" });
      if (!Array.isArray(entries)) throw new Error("Invalid config entries response");
      this._entries = entries.filter((entry) => typeof entry.entry_id === "string" && entry.entry_id.trim());
      this._selectOnlyEntry();
    } catch (error) {
      console.error("Could not load Vu+ Manager integrations for the card editor", error);
      this._error = true;
    } finally {
      this._loading = false;
      this._render();
    }
  }

  _selectOnlyEntry() {
    if (this._config && !this._config.entry_id && this._entries?.length === 1) {
      this._changeEntry(this._entries[0].entry_id);
    }
  }

  _changeEntry(entryId) {
    if (!entryId || entryId === this._config?.entry_id) return;
    this._config = { ...this._config, entry_id: entryId };
    this.dispatchEvent(new CustomEvent("config-changed", {
      detail: { config: this._config }, bubbles: true, composed: true,
    }));
  }

  _render() {
    if (!this._hass || !this._config) return;
    const style = document.createElement("style");
    style.textContent = "label { display: flex; flex-direction: column; gap: 8px; } select, button { font: inherit; padding: 8px; color: var(--primary-text-color, #212121); background: var(--card-background-color, #fff); border: 1px solid var(--divider-color, #ddd); border-radius: 4px; }";
    style.textContent += buttonIconStyles();
    const label = document.createElement("label");
    label.textContent = this._t("editorEntry");
    const select = document.createElement("select");
    select.disabled = this._loading || !this._entries?.length;
    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = this._t("editorChoose");
    select.append(placeholder);
    if (this._config.entry_id && !this._entries?.some((entry) => entry.entry_id === this._config.entry_id)) {
      const missing = document.createElement("option");
      missing.value = this._config.entry_id;
      missing.textContent = this._t("editorMissing");
      select.append(missing);
    }
    for (const entry of this._entries || []) {
      const option = document.createElement("option");
      option.value = entry.entry_id;
      option.textContent = typeof entry.title === "string" && entry.title.trim() ? entry.title : "Vu+ Manager";
      select.append(option);
    }
    select.value = this._config.entry_id || "";
    select.addEventListener("change", () => this._changeEntry(select.value));
    label.append(select);
    const status = document.createElement("p");
    status.setAttribute("role", "status");
    status.textContent = this._loading ? this._t("editorLoading")
      : this._error ? this._t("editorError")
        : this._entries?.length === 0 ? this._t("editorEmpty") : "";
    const children = [style, label, status];
    if (this._error) {
      const retry = document.createElement("button");
      retry.type = "button";
      retry.textContent = this._t("editorRetry");
      retry.setAttribute("data-icon", "refresh");
      retry.addEventListener("click", () => this._loadEntries());
      children.push(retry);
    }
    this.shadowRoot.replaceChildren(...children);
  }
}
