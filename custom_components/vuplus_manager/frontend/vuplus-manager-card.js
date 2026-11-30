import { de } from "./translations/de.js";

const english = {
  missingEntry: "Provide the config entry ID as entry_id.",
  loadingStatus: "Loading connection status…",
  refresh: "Refresh",
  epgSearch: "EPG search",
  searchPlaceholder: "Search for a program",
  search: "Search",
  noSearch: "No search performed yet.",
  recordings: "Recordings",
  loadingRecordings: "Loading recordings…",
  previous: "Previous",
  next: "Next",
  timersAndRules: "Timers and search rules",
  unavailable: "Timer management and automatic search rules are not available yet.",
  offline: "Receiver unavailable; data may be stale.",
  connected: "Receiver connected.",
  lastUpdated: "Last updated",
  statusError: "Could not load connection status.",
  enterQuery: "Enter a search term.",
  searching: "Searching…",
  staleTimers: "Timer data is stale.",
  noEvents: "No programs found.",
  timerActive: "Timer active",
  timerDisabled: "Timer disabled",
  timerNone: "No timer",
  timerUnknown: "Timer status unknown",
  createTimer: "Create timer",
  confirmTimer: "Create a receiver timer for “{title}”?",
  timerUnavailable: "EPG timer creation requires a verified receiver and an administrator.",
  timerCreating: "Creating timer…",
  timerCreated: "Timer created and verified.",
  timerCreateError: "Timer creation failed.",
  timerUncertain: "The result is uncertain. Check the receiver's timer list before trying again.",
  timerUncertainFound: "A matching timer was found after an uncertain response. Check it on the receiver.",
  unknownService: "Unknown channel",
  epgError: "EPG search failed.",
  staleRecordings: "Recording list is stale.",
  recordingsCount: "{count} recordings",
  noRecordings: "No recordings found.",
  noTitle: "Untitled",
  unknownDate: "Date unknown",
  recordingsError: "Could not load recordings.",
};

/** A dashboard card for Vu+ EPG, timers and recording metadata. */
class VuPlusManagerCard extends HTMLElement {
  /** Initialize the card's local display state. */
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = null;
    this._hass = null;
    this._loaded = false;
    this._requestId = 0;
    this._timerBusy = false;
  }

  /** Validate and apply the Home Assistant card configuration. */
  setConfig(config) {
    if (!config || typeof config.entry_id !== "string" || !config.entry_id.trim()) {
      throw new Error(this._t("missingEntry"));
    }
    this._requestId += 1;
    this._config = { entry_id: config.entry_id.trim() };
    this._loaded = false;
    this._renderShell();
    this._loadIfReady();
  }

  /** Connect the card to the authenticated Home Assistant frontend. */
  set hass(hass) {
    const oldLanguage = this._hass?.language;
    this._hass = hass;
    if (this._config && oldLanguage !== hass.language) {
      const query = this._node("query").value;
      const offset = this._offset;
      this._renderShell();
      this._node("query").value = query;
      if (this._loaded) {
        this._requestId += 1;
        this._loadStatus();
        this._loadRecordings(offset);
        if (query.trim()) this._search();
        return;
      }
    }
    this._loadIfReady();
  }

  /** Reload data if Home Assistant reattaches an existing card. */
  connectedCallback() {
    this._loadIfReady();
  }

  /** Invalidate pending requests when the card leaves the dashboard. */
  disconnectedCallback() {
    this._requestId += 1;
    this._loaded = false;
  }

  /** Supply a reasonable default height to masonry dashboards. */
  getCardSize() {
    return 6;
  }

  /** Build the fixed layout; receiver data is inserted only as text. */
  _renderShell() {
    this.shadowRoot.innerHTML = `
      <style>
        .content { padding: 16px; }
        h2 { font-size: 1.1em; margin: 20px 0 8px; }
        form { display: flex; flex-wrap: wrap; gap: 8px; }
        input { flex: 1 1 160px; min-width: 0; padding: 8px; }
        button { padding: 8px 12px; cursor: pointer; }
        .notice { color: var(--secondary-text-color); }
        ul { list-style: none; padding: 0; margin: 0; }
        li { border-top: 1px solid var(--divider-color); padding: 10px 0; overflow-wrap: anywhere; }
        li span { display: block; color: var(--secondary-text-color); }
        .pages { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
      </style>
      <ha-card header="Vu+ Manager">
        <div class="content">
          <p class="notice" id="status" role="status">${this._t("loadingStatus")}</p>
          <button type="button" id="refresh">${this._t("refresh")}</button>
          <h2>${this._t("epgSearch")}</h2>
          <form id="search-form">
            <input id="query" aria-label="${this._t("epgSearch")}" placeholder="${this._t("searchPlaceholder")}" maxlength="200" required>
            <button type="submit">${this._t("search")}</button>
          </form>
          <p class="notice" id="epg-message" role="status">${this._t("noSearch")}</p>
          <p class="notice" id="timer-message" role="status"></p>
          <ul id="events"></ul>
          <h2>${this._t("recordings")}</h2>
          <p class="notice" id="recordings-message" role="status">${this._t("loadingRecordings")}</p>
          <ul id="recordings"></ul>
          <div class="pages">
            <button type="button" id="previous" disabled>${this._t("previous")}</button>
            <button type="button" id="next" disabled>${this._t("next")}</button>
          </div>
          <h2>${this._t("timersAndRules")}</h2>
          <p class="notice">${this._t("unavailable")}</p>
        </div>
      </ha-card>`;
    this._offset = 0;
    this._node("refresh").addEventListener("click", () => this._refresh());
    this._node("search-form").addEventListener("submit", (event) => {
      event.preventDefault();
      this._search();
    });
    this._node("previous").addEventListener("click", () => this._loadRecordings(Math.max(0, this._offset - 50)));
    this._node("next").addEventListener("click", () => this._loadRecordings(this._offset + 50));
  }

  /** Look up a node in the card's fixed template. */
  _node(id) {
    return this.shadowRoot.getElementById(id);
  }

  /** Select German translations for German locales and English otherwise. */
  _t(key) {
    const language = (this._hass?.language || "en").toLowerCase().split(/[-_]/)[0];
    return language === "de" ? de[key] : english[key];
  }

  /** Start initial requests once the card has both configuration and hass. */
  _loadIfReady() {
    if (!this.isConnected || !this._config || !this._hass || this._loaded) return;
    this._loaded = true;
    this._refresh();
  }

  /** Refresh status and the first recording page. */
  _refresh() {
    this._requestId += 1;
    this._loadStatus();
    this._loadRecordings(0);
    if (this._node("query").value.trim()) this._search();
  }

  /** Read the receiver status from Home Assistant. */
  async _loadStatus() {
    const requestId = this._requestId;
    this._node("status").textContent = this._t("loadingStatus");
    try {
      const result = await this._hass.callWS({
        type: "vuplus_manager/status",
        entry_id: this._config.entry_id,
      });
      if (requestId !== this._requestId) return;
      this._node("status").textContent = result.stale
        ? this._t("offline")
        : this._t("connected");
      if (result.last_success) {
        this._node("status").textContent += ` ${this._t("lastUpdated")}: ${this._formatDate(Date.parse(result.last_success) / 1000)}.`;
      }
    } catch (error) {
      if (requestId !== this._requestId) return;
      this._node("status").textContent = this._t("statusError");
      console.error("Could not load receiver status", error);
    }
  }

  /** Search the EPG and show eligible timer actions. */
  async _search() {
    const query = this._node("query").value.trim();
    if (!query) {
      this._node("epg-message").textContent = this._t("enterQuery");
      return;
    }
    const requestId = this._requestId;
    const sequence = this._searchSequence = (this._searchSequence || 0) + 1;
    this._node("epg-message").textContent = this._t("searching");
    this._node("events").replaceChildren();
    try {
      const result = await this._hass.callWS({
        type: "vuplus_manager/epg/search",
        entry_id: this._config.entry_id,
        query,
      });
      if (requestId !== this._requestId || sequence !== this._searchSequence) return;
      this._node("epg-message").textContent = [
        result.timers_stale ? this._t("staleTimers") : "",
        !result.timer_create_available ? this._t("timerUnavailable") : "",
        result.events.length ? "" : this._t("noEvents"),
      ].filter(Boolean).join(" ");
      const timerLabels = { active: this._t("timerActive"), disabled: this._t("timerDisabled"), none: this._t("timerNone"), unknown: this._t("timerUnknown") };
      for (const event of result.events) {
        const item = this._appendItem("events", event.title, [
          event.sname || this._t("unknownService"),
          `${this._formatDate(event.begin_timestamp)} – ${this._formatDate(event.end_timestamp)}`,
          timerLabels[event.timer_status] || this._t("timerUnknown"),
          event.shortdesc || "",
        ]);
        if (result.timer_create_available && !result.timers_stale && event.timer_status === "none") {
          const button = document.createElement("button");
          button.type = "button";
          button.textContent = this._t("createTimer");
          button.disabled = this._timerBusy;
          button.addEventListener("click", () => this._createTimer(event, query));
          item.append(button);
        }
      }
    } catch (error) {
      if (requestId !== this._requestId || sequence !== this._searchSequence) return;
      this._node("epg-message").textContent = this._t("epgError");
      console.error("EPG search failed", error);
    }
  }

  /** Confirm and create one timer through the authenticated HA API. */
  async _createTimer(event, query) {
    if (this._timerBusy || !window.confirm(this._t("confirmTimer").replace("{title}", event.title))) return;
    this._timerBusy = true;
    const requestId = this._requestId;
    this._node("timer-message").textContent = this._t("timerCreating");
    for (const button of this.shadowRoot.querySelectorAll("#events button")) button.disabled = true;
    let message;
    try {
      await this._hass.callWS({
        type: "vuplus_manager/timer/create",
        entry_id: this._config.entry_id,
        query,
        sref: event.sref,
        event_id: event.id,
        begin_timestamp: event.begin_timestamp,
        end_timestamp: event.end_timestamp,
        confirm: true,
      });
      message = this._t("timerCreated");
    } catch (error) {
      message = error.code === "timer_uncertain_found"
        ? this._t("timerUncertainFound")
        : error.code === "timer_uncertain"
          ? this._t("timerUncertain")
          : `${this._t("timerCreateError")} ${error.message || ""}`.trim();
      console.error("Could not create receiver timer", error);
    } finally {
      this._timerBusy = false;
    }
    if (requestId !== this._requestId) return;
    await this._search();
    if (requestId === this._requestId) this._node("timer-message").textContent = message;
  }

  /** Load a single page of recording metadata. */
  async _loadRecordings(offset) {
    const requestId = this._requestId;
    const sequence = this._recordingSequence = (this._recordingSequence || 0) + 1;
    this._node("recordings-message").textContent = this._t("loadingRecordings");
    this._node("recordings").replaceChildren();
    this._node("previous").disabled = true;
    this._node("next").disabled = true;
    try {
      const result = await this._hass.callWS({
        type: "vuplus_manager/recordings/list",
        entry_id: this._config.entry_id,
        offset,
        limit: 50,
      });
      if (requestId !== this._requestId || sequence !== this._recordingSequence) return;
      this._offset = offset;
      this._node("recordings-message").textContent = result.stale
        ? this._t("staleRecordings")
        : result.total ? this._t("recordingsCount").replace("{count}", String(result.total)) : this._t("noRecordings");
      for (const recording of result.recordings) {
        this._appendItem("recordings", recording.title || this._t("noTitle"), [
          recording.service || this._t("unknownService"),
          recording.recording_time === null ? this._t("unknownDate") : this._formatDate(recording.recording_time),
          recording.length || "",
          recording.description || "",
        ]);
      }
      this._node("previous").disabled = offset === 0;
      this._node("next").disabled = offset + result.recordings.length >= result.total;
    } catch (error) {
      if (requestId !== this._requestId || sequence !== this._recordingSequence) return;
      this._node("recordings-message").textContent = this._t("recordingsError");
      console.error("Could not load recordings", error);
    }
  }

  /** Render a title and metadata without interpreting receiver text as HTML. */
  _appendItem(listId, title, details) {
    const item = document.createElement("li");
    const heading = document.createElement("strong");
    heading.textContent = title;
    item.append(heading);
    for (const detail of details.filter(Boolean)) {
      const line = document.createElement("span");
      line.textContent = detail;
      item.append(line);
    }
    this._node(listId).append(item);
    return item;
  }

  /** Display Unix seconds in the configured Home Assistant time zone. */
  _formatDate(timestamp) {
    return new Intl.DateTimeFormat((this._hass.language || "en").replaceAll("_", "-"), {
      dateStyle: "short",
      timeStyle: "short",
      timeZone: this._hass.config.time_zone,
    }).format(new Date(timestamp * 1000));
  }
}

customElements.define("vuplus-manager-card", VuPlusManagerCard);
