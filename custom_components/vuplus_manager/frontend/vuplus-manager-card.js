import { de } from "./translations/de.js";
import { english } from "./translations/en.js";
import { VuPlusManagerCardEditor } from "./card-editor.js";
import { AutoTimerPanel } from "./autotimer-panel.js";
import { CardLayout } from "./card-layout.js";
import { ProgramTimeline } from "./program-timeline.js";
import { MovieInfo } from "./movie-info.js";
import { hasDeleteDetails } from "./epg-search-card.js";
import { RecordingPlayback } from "./recording-playback.js";

/** A dashboard card for Vu+ EPG, timers and recording metadata. */
class VuPlusManagerCard extends HTMLElement {
  static getConfigElement() {
    return document.createElement("vuplus-manager-card-editor");
  }

  static async getStubConfig(hass) {
    try {
      const entries = await hass.callWS({ type: "config_entries/get", domain: "vuplus_manager" });
      if (!Array.isArray(entries)) throw new Error("Invalid config entries response");
      const valid = entries.filter((entry) => typeof entry.entry_id === "string" && entry.entry_id.trim());
      return valid.length === 1 ? { entry_id: valid[0].entry_id } : {};
    } catch (error) {
      console.error("Could not load Vu+ Manager integrations for the card picker", error);
      return {};
    }
  }

  /** Initialize the card's local display state. */
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = null;
    this._hass = null;
    this._loaded = false;
    this._requestId = 0;
    this._timerBusy = false;
    this._uncertainEpgTimers = new Set();
    this._browseLoaded = false;
    this._autoTimer = new AutoTimerPanel(this);
    this._layout = new CardLayout(this);
    this._timeline = new ProgramTimeline(this);
    this._recordingPlayback = new RecordingPlayback(this);
    this._selectedBrowseBouquet = "";
    this._selectedBrowseService = "";
    this._radioEnabled = false;
    this._tmdbEnabled = false;
    this._eventMovieInfos = [];
    this._recordingFiltersOpen = false;
    this._collections = {};
  }

  /** Validate and apply the Home Assistant card configuration. */
  setConfig(config) {
    if (!config || typeof config.entry_id !== "string" || !config.entry_id.trim()) {
      throw new Error(this._t("missingEntry"));
    }
    if (this._config?.entry_id !== config.entry_id.trim()) {
      this._selectedBrowseBouquet = "";
      this._selectedBrowseService = "";
      this._uncertainEpgTimers.clear();
    }
    this._requestId += 1;
    this._config = { entry_id: config.entry_id.trim() };
    this._tmdbEnabled = false;
    this._loaded = false;
    this._renderShell();
    this._loadIfReady();
  }

  /** Connect the card to the authenticated Home Assistant frontend. */
  set hass(hass) {
    const oldLanguage = this._hass?.language;
    const oldTimeZone = this._hass?.config?.time_zone;
    this._hass = hass;
    this._timeline.updateNow();
    if (this._config && (oldLanguage !== hass.language || oldTimeZone !== hass.config.time_zone)) {
      const query = this._node("query").value;
      const browseFilter = this._node("browse-filter").value;
      const browseKind = this._node("browse-kind").value;
      const browseWindow = this._node("browse-window").value;
      const browseHours = this._node("browse-hours").value;
      this._selectedBrowseBouquet = this._node("browse-bouquet").value || this._selectedBrowseBouquet;
      if (!this._node("browse-service").disabled) this._selectedBrowseService = this._node("browse-service").value;
      this._selectedManualBouquet = this._node("manual-bouquet").value || this._selectedManualBouquet;
      const offset = this._offset;
      const timerOffset = this._timerOffset;
      const recordingState = ["recording-query", "recording-sort", "recording-folder"].map((id) => [id, this._node(id).value]);
      const folderOptions = [...this._node("recording-folder").children].slice(1);
      this._renderShell();
      this._node("query").value = query;
      this._node("browse-filter").value = browseFilter;
      this._node("browse-kind").value = browseKind === "radio" && this._radioEnabled ? "radio" : "tv";
      if ([...this._node("browse-window").children].some((option) => option.value === browseWindow)) {
        this._node("browse-window").value = browseWindow;
      }
      this._populateBrowseTimes();
      if ([...this._node("browse-hours").children].some((option) => option.value === browseHours)) {
        this._node("browse-hours").value = browseHours;
      }
      this._node("recording-folder").append(...folderOptions);
      for (const [id, value] of recordingState) this._node(id).value = value;
      if (this._loaded) {
        this._requestId += 1;
        this._loadStatus();
        this._loadReceiverPower();
        this._loadRecordings(offset);
        this._loadTimers(timerOffset);
        this._loadBouquets();
        this._loadRecordingFolders();
        this._autoTimer.load();
        if (query.trim()) this._search();
        return;
      }
    }
    if (this._config && !this._node("browse-window").children.length) this._populateBrowseDates();
    this._loadIfReady();
  }

  /** Reload data if Home Assistant reattaches an existing card. */
  connectedCallback() {
    this._connectCollectionResize();
    if (!this._recordingRefreshTimer) {
      this._recordingRefreshTimer = window.setInterval(() => {
        this._timeline.updateNow();
        this._refreshBrowseRecordings();
      }, 60000);
    }
    this._loadIfReady();
  }

  /** Invalidate pending requests when the card leaves the dashboard. */
  disconnectedCallback() {
    this._cancelMovieLookups();
    this._collectionObserver?.disconnect();
    this._collectionObserver = null;
    if (this._collectionResizeHandler) window.removeEventListener?.("resize", this._collectionResizeHandler);
    this._collectionResizeHandler = null;
    if (this._recordingRefreshTimer) {
      window.clearInterval(this._recordingRefreshTimer);
      this._recordingRefreshTimer = null;
    }
    this._requestId += 1;
    this._loaded = false;
  }

  /** Supply a reasonable default height to masonry dashboards. */
  getCardSize() {
    return 6;
  }

  /** Fill the containing section, including wide sections, and grow with content. */
  getGridOptions() {
    return { columns: "full", rows: "auto" };
  }

  /** Build the fixed layout; receiver data is inserted only as text. */
  _renderShell() {
    this._cancelMovieLookups();
    this._collections = {};
    this.shadowRoot.innerHTML = `
      ${this._layout.styles()}
      <ha-card>
        <div class="content">
          <header class="toolbar">
            <div><h1>Vu+ Manager</h1><p class="notice" id="status" role="status">${this._t("loadingStatus")}</p></div>
            <button type="button" id="refresh">${this._layout.icon("refresh")}${this._t("refresh")}</button>
          </header>
          <p class="notice" id="action-notice" role="status"></p>
          ${this._layout.navigation()}
          <section class="receiver-panel" id="receiver-panel" hidden>
            <div><strong>${this._t("receiverTitle")}</strong><p class="notice" id="receiver-power-state" role="status"></p></div>
            <button type="button" id="receiver-power" disabled></button>
          </section>
          <section id="panel-epg" role="tabpanel" aria-labelledby="tab-epg" tabindex="0">
          ${this._layout.epgNavigation()}
          <p class="notice" id="timer-message" role="status"></p>
          <section id="epg-panel-search" role="tabpanel" aria-labelledby="epg-tab-search" tabindex="0">
          <form id="search-form">
            <div class="search-input">${this._layout.icon("search")}<input id="query" type="search" aria-label="${this._t("epgSearch")}" placeholder="${this._t("searchPlaceholder")}" maxlength="200" required></div>
            <button type="submit">${this._t("search")}</button>
          </form>
          <p class="notice" id="epg-message" role="status">${this._t("noSearch")}</p>
          <ul id="events"></ul>
          </section>
          <section id="epg-panel-program" role="tabpanel" aria-labelledby="epg-tab-program" tabindex="0" hidden>
          <form id="browse-form">
            <label id="browse-kind-control" ${this._radioEnabled ? "" : "hidden"}>${this._t("browseKind")}<select id="browse-kind" aria-label="${this._t("browseKind")}">
              <option value="tv">${this._t("browseTv")}</option>
              <option value="radio">${this._t("browseRadio")}</option>
            </select></label>
            <label>${this._t("browseBouquet")}<select id="browse-bouquet" aria-label="${this._t("browseBouquet")}" disabled></select></label>
            <label>${this._t("browseWindow")}<select id="browse-window" aria-label="${this._t("browseWindow")}"></select></label>
            <label>${this._t("browseHours")}<select id="browse-hours" aria-label="${this._t("browseHours")}"></select></label>
            <label>${this._t("browseService")}<select id="browse-service" aria-label="${this._t("browseService")}" disabled></select></label>
            <label>${this._t("browseFilter")}<input id="browse-filter" type="search" aria-label="${this._t("browseFilter")}" placeholder="${this._t("browseFilter")}" maxlength="200" disabled></label>
            <button type="submit" id="browse-submit" disabled>${this._t("browseLoad")}</button>
          </form>
          <p class="notice" id="browse-message" role="status">${this._t("browseChoose")}</p>
          <div class="notice program-legend"><span>● ${this._t("programCurrent")}</span> · <span>○ ${this._t("programLater")}</span> · <span>● REC ${this._t("programRecording")}</span> · <span>◷ REC ${this._t("programRecordingScheduled")}</span> · ${this._t("programHint")}</div>
          <p class="notice" id="browse-recording-message" role="status"></p>
          <div class="timeline-scroll" role="region" aria-label="${this._t("timelineLabel")}" tabindex="0">
            <div class="timeline-header"><span class="timeline-label">${this._t("browseService")}</span><div id="browse-axis" class="timeline-axis"></div></div>
            <ul id="browse-events"></ul>
          </div>
          <dialog id="program-dialog" aria-labelledby="program-dialog-title">
            <div class="dialog-heading program-dialog-heading"><div><div class="program-dialog-eyebrow">${this._t("programDialogTitle")}</div><h2 id="program-dialog-title"></h2></div><button type="button" id="program-dialog-close" aria-label="${this._t("close")}">${this._layout.icon("close")}</button></div>
            <div id="program-dialog-notice" class="notice" role="status"></div>
            <div id="program-dialog-body"></div>
          </dialog>
          </section>
          </section>
          <section id="panel-recordings" role="tabpanel" aria-labelledby="tab-recordings" tabindex="0" hidden>
          <div class="section-heading recording-heading">
            <h2>${this._t("recordings")}</h2>
            <p class="notice" id="recordings-message" role="status">${this._t("loadingRecordings")}</p>
            <button type="button" id="recording-filters-toggle" aria-controls="recordings-form" aria-expanded="${this._recordingFiltersOpen}">${this._layout.icon("filter")}${this._t("recordingFilters")}<span id="recording-filters-active" class="recording-filter-indicator" aria-hidden="true" hidden>&#9679;</span></button>
          </div>
          <form id="recordings-form" ${this._recordingFiltersOpen ? "" : "hidden"}>
            <div class="recording-search">${this._layout.icon("search")}<input id="recording-query" type="search" aria-label="${this._t("recordingQuery")}" placeholder="${this._t("recordingQuery")}" maxlength="200"></div>
            <select id="recording-folder" aria-label="${this._t("recordingFolder")}"></select>
            <select id="recording-sort" aria-label="${this._t("recordingSort")}">
              <option value="date_desc">${this._t("recordingNewest")}</option>
              <option value="date_asc">${this._t("recordingOldest")}</option>
              <option value="title">${this._t("recordingTitle")}</option>
            </select>
            <button type="submit">${this._t("search")}</button>
          </form>
          <p class="notice" id="recording-folders-message" role="status"></p>
          <p class="notice" id="recording-action-message" role="status"></p>
          <div class="recordings-layout">
            <ul id="recordings"></ul>
            <aside id="recording-detail" class="recording-detail" aria-label="${this._t("recordingDetails")}" aria-live="polite" hidden></aside>
          </div>
          <div class="pages">
            <button type="button" id="previous" disabled>${this._t("previous")}</button>
            <button type="button" id="next" disabled>${this._t("next")}</button>
          </div>
          <details class="help"><summary>${this._t("featureLimits")}</summary><p class="notice">${this._t("recordingHelp")}</p></details>
          </section>
          <section id="panel-timers" role="tabpanel" aria-labelledby="tab-timers" tabindex="0" hidden>
          <div class="section-heading">
            <h2>${this._t("timers")}</h2>
            <button type="button" id="manual-open" class="primary" aria-haspopup="dialog" hidden>${this._layout.icon("add")}${this._t("manualTimer")}</button>
          </div>
          <dialog id="manual-dialog" aria-labelledby="manual-title">
          <div class="dialog-heading"><h2 id="manual-title">${this._t("manualTimer")}</h2><button type="button" id="manual-close">${this._t("close")}</button></div>
          <form id="manual-form" hidden>
            <p class="notice">${this._t("manualHelp")}</p>
            <label>${this._t("manualBouquet")} <select id="manual-bouquet" disabled required></select></label>
            <label>${this._t("manualService")} <select id="manual-service" disabled required></select></label>
            <p class="notice" id="manual-services-message" role="status"></p>
            <p class="notice" id="manual-timezone"></p>
            <input id="manual-name" aria-label="${this._t("manualName")}" placeholder="${this._t("manualName")}" maxlength="200" required>
            <label>${this._t("manualBegin")} <input id="manual-begin" type="datetime-local" required></label>
            <label>${this._t("manualEnd")} <input id="manual-end" type="datetime-local" required></label>
            <details class="repeat-options" id="manual-repeat">
            <summary>${this._t("manualRepeat")}</summary><fieldset>
              <legend>${this._t("manualRepeat")}</legend>
              <p class="notice">${this._t("manualRepeatHelp")}</p>
              <div class="weekdays">${["weekdayMonday", "weekdayTuesday", "weekdayWednesday", "weekdayThursday", "weekdayFriday", "weekdaySaturday", "weekdaySunday"].map((day, i) => `<label><input id="manual-day-${i}" type="checkbox"> ${this._t(day)}</label>`).join("")}</div>
            </fieldset></details>
            <p class="notice" id="manual-action-message" role="status"></p>
            <button type="submit" class="primary" id="manual-submit">${this._t("manualTimer")}</button>
          </form>
          </dialog>
          <p class="notice" id="timer-action-message" role="status"></p>
          <p class="notice collection-status" id="timers-message" role="status">${this._t("loadingTimers")}</p>
          <div class="recordings-layout">
            <ul id="timers"></ul>
            <aside id="timers-detail" class="collection-side" aria-label="${this._t("timerDetails")}" aria-live="polite" hidden></aside>
          </div>
          <div class="pages">
            <button type="button" id="timers-previous" disabled>${this._t("previous")}</button>
            <button type="button" id="timers-next" disabled>${this._t("next")}</button>
          </div>
          <details class="help"><summary>${this._t("featureLimits")}</summary><p class="notice">${this._t("unavailable")}</p></details>
          </section>
          <section id="panel-autotimer" role="tabpanel" aria-labelledby="tab-autotimer" tabindex="0" hidden>
          ${this._autoTimer.template()}
          </section>
          <div id="tmdb-footer"></div>
        </div>
      </ha-card>`;
    this._layout.bind();
    this._timeline.bind();
    this._setTmdbEnabled(this._tmdbEnabled);
    this._node("action-notice").textContent = this._actionNotice || "";
    this._offset = 0;
    this._timerOffset = 0;
    this._browseLoaded = false;
    this._browsePrograms = [];
    this._node("recording-sort").value = "date_desc";
    this._node("recording-folder").value = "";
    const defaultFolder = document.createElement("option");
    defaultFolder.value = "";
    defaultFolder.textContent = this._t("recordingDefault");
    this._node("recording-folder").replaceChildren(defaultFolder);
    this._setRecordingFiltersOpen(this._recordingFiltersOpen);
    this._node("recording-filters-toggle").addEventListener("click", () => {
      this._setRecordingFiltersOpen(!this._recordingFiltersOpen);
    });
    this._node("recordings-form").addEventListener("submit", (event) => {
      event.preventDefault();
      this._loadRecordings(0);
    });
    this._node("recording-folder").addEventListener("change", () => {
      this._loadRecordings(0);
      this._loadRecordingFolders();
    });
    this._node("recording-sort").addEventListener("change", () => this._loadRecordings(0));
    this._autoTimer.bind();
    this._node("browse-kind").value = "tv";
    if (this._hass) this._populateBrowseDates();
    this._node("browse-kind").addEventListener("change", () => this._loadBouquets());
    this._node("browse-bouquet").addEventListener("change", () => {
      this._selectedBrowseBouquet = this._node("browse-bouquet").value;
      this._selectedBrowseService = "";
      this._clearBrowse();
      this._browse();
    });
    this._node("browse-window").addEventListener("change", () => {
      this._populateBrowseTimes();
      this._clearBrowse();
    });
    this._node("browse-hours").addEventListener("change", () => this._clearBrowse());
    this._node("browse-service").addEventListener("change", () => {
      this._selectedBrowseService = this._node("browse-service").value;
      this._renderBrowseEvents();
    });
    this._node("browse-filter").addEventListener("input", () => this._renderBrowseEvents());
    this._node("browse-filter").addEventListener("keydown", (event) => {
      if (event.key === "Enter") event.preventDefault();
    });
    this._node("manual-bouquet").addEventListener("change", () => {
      this._selectedManualBouquet = this._node("manual-bouquet").value;
      this._loadManualServices();
    });
    this._node("browse-form").addEventListener("submit", (event) => {
      event.preventDefault();
      this._browse();
    });
    this._node("manual-form").addEventListener("submit", (event) => {
      event.preventDefault();
      this._createManualTimer();
    });
    this._node("refresh").addEventListener("click", () => this._refresh(true));
    this._node("receiver-power").addEventListener("click", () => this._changeReceiverPower());
    this._node("search-form").addEventListener("submit", (event) => {
      event.preventDefault();
      this._search();
    });
    this._node("previous").addEventListener("click", () => this._loadRecordings(Math.max(0, this._offset - 50)));
    this._node("next").addEventListener("click", () => this._loadRecordings(this._offset + 50));
    this._node("timers-previous").addEventListener("click", () => this._loadTimers(Math.max(0, this._timerOffset - 50)));
    this._node("timers-next").addEventListener("click", () => this._loadTimers(this._timerOffset + 50));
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

  /** Format the receiver's Monday-first seven-bit recurrence mask. */
  _formatRepeat(repeat) {
    if (!Number.isInteger(repeat) || repeat < 0 || repeat > 127) return this._t("repeatUnknown");
    if (repeat === 0) return this._t("repeatNone");
    const weekdays = [
      "weekdayMonday", "weekdayTuesday", "weekdayWednesday", "weekdayThursday",
      "weekdayFriday", "weekdaySaturday", "weekdaySunday",
    ];
    const days = weekdays.filter((_, index) => repeat & (1 << index)).map((day) => this._t(day));
    return this._t("repeatDays").replace("{days}", days.join(", "));
  }

  /** Start initial requests once the card has both configuration and hass. */
  _loadIfReady() {
    if (!this.isConnected || !this._config || !this._hass || this._loaded) return;
    this._loaded = true;
    this._refresh();
  }

  /** Refresh status and the first recording and timer pages. */
  async _refresh(refreshReceiver = false) {
    this._requestId += 1;
    const requestId = this._requestId;
    if (refreshReceiver) {
      this._setActionNotice(this._t("refreshingReceiver"));
      try {
        const result = await this._hass.callWS({
          type: "vuplus_manager/refresh",
          entry_id: this._config.entry_id,
        });
        if (requestId !== this._requestId) return;
        this._setActionNotice(result.stale ? this._t("refreshFailed") : "");
      } catch (error) {
        if (requestId !== this._requestId) return;
        this._setActionNotice(this._t("refreshFailed"));
        console.error("Could not refresh receiver data", error);
      }
    }
    if (requestId !== this._requestId) return;
    this._loadStatus();
    this._loadReceiverPower();
    this._loadRecordings(0);
    this._loadTimers(0);
    this._loadBouquets();
    this._loadRecordingFolders();
    this._autoTimer.load();
    if (this._node("query").value.trim()) this._search();
  }

  /** Refresh the optional receiver-control panel with a live standby reading. */
  async _loadReceiverPower() {
    const requestId = this._requestId;
    const sequence = this._receiverPowerSequence = (this._receiverPowerSequence || 0) + 1;
    try {
      const state = await this._hass.callWS({
        type: "vuplus_manager/receiver/status", entry_id: this._config.entry_id,
      });
      if (requestId !== this._requestId || sequence !== this._receiverPowerSequence) return;
      if (typeof state.standby !== "boolean") throw new Error("Invalid receiver power state");
      this._node("receiver-panel").hidden = state.power_control_available !== true;
      this._node("receiver-power-state").textContent = this._t(state.standby ? "receiverStandby" : "receiverAwake");
      this._node("receiver-power").textContent = this._t(state.standby ? "receiverWake" : "receiverStandbyAction");
      this._node("receiver-power").disabled = this._receiverBusy || state.power_control_available !== true;
    } catch (error) {
      if (requestId !== this._requestId || sequence !== this._receiverPowerSequence) return;
      this._node("receiver-panel").hidden = true;
      console.error("Could not load receiver power state", error);
    }
  }

  /** Confirm a freshly read power state before requesting its opposite. */
  async _changeReceiverPower() {
    if (this._receiverBusy) return;
    this._receiverBusy = true;
    this._receiverPowerSequence = (this._receiverPowerSequence || 0) + 1;
    const requestId = this._requestId;
    const button = this._node("receiver-power");
    const notice = this._node("receiver-power-state");
    button.disabled = true;
    try {
      const state = await this._hass.callWS({
        type: "vuplus_manager/receiver/status", entry_id: this._config.entry_id,
      });
      if (requestId !== this._requestId) return;
      if (state.power_control_available !== true || typeof state.standby !== "boolean") {
        throw new Error("Receiver control is unavailable");
      }
      if (!window.confirm(this._t(state.standby ? "receiverWakeOnlyConfirm" : "receiverStandbyConfirm"))) {
        this._receiverBusy = false;
        await this._loadReceiverPower();
        return;
      }
      notice.textContent = this._t("receiverPowerChanging");
      const result = await this._hass.callWS({
        type: "vuplus_manager/receiver/power", entry_id: this._config.entry_id,
        expected_standby: state.standby, confirm: true,
      });
      if (result.standby !== !state.standby) throw new Error("Invalid receiver power result");
    } catch (error) {
      if (requestId !== this._requestId) return;
      notice.textContent = this._t(error?.code === "receiver_state_changed"
        ? "receiverPowerChanged" : "receiverPowerError");
      console.error("Could not verify receiver power change", error);
      return;
    } finally {
      this._receiverBusy = false;
    }
    if (requestId === this._requestId) await this._loadReceiverPower();
  }

  /** Read the receiver status from Home Assistant. */
  async _loadStatus() {
    const requestId = this._requestId;
    this._node("status").textContent = this._t("loadingStatus");
    this._node("status").setAttribute("data-loading", "true");
    try {
      const result = await this._hass.callWS({
        type: "vuplus_manager/status",
        entry_id: this._config.entry_id,
      });
      if (requestId !== this._requestId) return;
      this._applyRadioEnabled(result.radio_enabled === true);
      this._setTmdbEnabled(result.tmdb_enabled === true);
      this._node("status").setAttribute("data-loading", "false");
      this._node("status").setAttribute("data-stale", String(Boolean(result.stale)));
      this._node("status").textContent = result.stale
        ? this._t("offline")
        : this._t("connected");
      if (result.last_success) {
        this._node("status").textContent += ` ${this._t("lastUpdated")}: ${this._formatDate(Date.parse(result.last_success) / 1000)}.`;
      }
    } catch (error) {
      if (requestId !== this._requestId) return;
      this._applyRadioEnabled(false);
      this._node("status").setAttribute("data-loading", "false");
      this._node("status").textContent = this._t("statusError");
      this._node("status").setAttribute("data-stale", "true");
      console.error("Could not load receiver status", error);
    }
  }

  /** Keep the card-wide attribution in sync with the TMDB option. */
  _setTmdbEnabled(enabled) {
    this._tmdbEnabled = enabled;
    this._node("tmdb-footer").replaceChildren(...(enabled ? [MovieInfo.credit((key) => this._t(key))] : []));
  }

  /** Apply the server-authoritative read-only radio-browsing option. */
  _applyRadioEnabled(enabled) {
    const wasEnabled = this._radioEnabled;
    this._radioEnabled = enabled === true;
    this._node("browse-kind-control").hidden = !this._radioEnabled;
    if (wasEnabled && !this._radioEnabled && this._node("browse-kind").value === "radio") {
      this._node("browse-kind").value = "tv";
      this._node("browse-bouquet").value = "";
      this._node("browse-service").value = "";
      this._selectedBrowseBouquet = "";
      this._selectedBrowseService = "";
      this._clearBrowse();
      this._loadBouquets();
    }
  }

  /** Search the EPG and show eligible timer actions. */
  async _search() {
    for (const info of this._eventMovieInfos) info.cancel();
    this._eventMovieInfos = [];
    const query = this._node("query").value.trim();
    const sequence = this._searchSequence = (this._searchSequence || 0) + 1;
    this._node("events").replaceChildren();
    if (!query) {
      this._node("epg-message").textContent = this._t("enterQuery");
      return;
    }
    const requestId = this._requestId;
    this._node("epg-message").textContent = this._t("searching");
    try {
      const result = await this._hass.callWS({
        type: "vuplus_manager/epg/search",
        entry_id: this._config.entry_id,
        query,
      });
      if (requestId !== this._requestId || sequence !== this._searchSequence) return;
      this._setTmdbEnabled(result.tmdb_enabled === true);
      let timerNotice = "";
      if (result.service_kind_verification_failed) {
        timerNotice = this._t("timerServiceUnverified");
      } else if (!result.timer_create_available) {
        timerNotice = this._t("timerUnavailable");
      }
      this._node("epg-message").textContent = [
        result.timers_stale ? this._t("staleTimers") : "",
        timerNotice,
        result.events.length ? "" : this._t("noEvents"),
      ].filter(Boolean).join(" ");
      for (const event of result.events) {
        this._appendEvent(
          "events",
          event,
          result.timer_create_available && event.timer_create_available === true && !result.timers_stale,
          query,
          result.timers_stale,
        );
      }
    } catch (error) {
      if (requestId !== this._requestId || sequence !== this._searchSequence) return;
      this._node("events").replaceChildren();
      this._node("epg-message").textContent = this._t("epgError");
      console.error("EPG search failed", error);
    }
  }

  /** Render one EPG event with an optional confirmed timer action. */
  _appendEvent(listId, event, available, query, stale = false) {
    const item = this._appendItem(listId, event.title, [
      event.sname || this._t("unknownService"),
      this._formatEventInterval(event.begin_timestamp, event.end_timestamp),
    ]);
    if (event.longdesc || event.shortdesc || (this._tmdbEnabled && event.title)) {
      const details = this._itemDetails(item, "eventDetails");
      const description = [event.shortdesc, event.longdesc !== event.shortdesc ? event.longdesc : ""].filter(Boolean).join("\n\n");
      if (this._tmdbEnabled && event.title) {
        const info = this._movieInfo(event.title);
        this._eventMovieInfos.push(info);
        details.append(info.createView(description));
        const container = details.parentNode;
        container.addEventListener("toggle", () => { if (container.open) info.load(); else info.cancel(); });
      } else if (description) details.append(this._description(description));
    }
    item.append(this._timerControl(event, available, query, stale));
  }

  _movieInfo(title) {
    return new MovieInfo(this._hass, this._config.entry_id, title, (key) => this._t(key));
  }

  _description(text) {
    return MovieInfo.description(text, (key) => this._t(key));
  }

  /** Cancel in-flight lookups before their associated views are discarded. */
  _cancelMovieLookups() {
    this._recordingInfo?.cancel();
    this._recordingInfo = null;
    for (const info of this._eventMovieInfos) info.cancel();
    this._eventMovieInfos = [];
    this._timeline.clearMovieLookups();
  }

  /** Combine timer status and eligible actions in one compact control. */
  _timerControl(event, available, query, stale, service = "") {
    const labels = { active: this._t("timerActive"), disabled: this._t("timerDisabled"), none: this._t("timerNone"), unknown: this._t("timerUnknown") };
    const uncertain = this._uncertainEpgTimers.has(this._epgTimerKey(event));
    const state = !stale && !uncertain && Object.hasOwn(labels, event.timer_status) ? event.timer_status : "unknown";
    const create = available && state === "none" && query.trim() && query.trim().length <= 200;
    const remove = ["active", "disabled"].includes(state) && hasDeleteDetails(event);
    const control = document.createElement(create || remove ? "button" : "span");
    control.className = "timer-control status-badge";
    control.setAttribute("data-state", state);
    if (create || remove) {
      control.type = "button";
      control.textContent = this._t(create ? "createTimer" : "searchCardDelete");
      control.setAttribute("data-action", create ? "create" : "delete");
      control.setAttribute("aria-label", `${control.textContent}: ${event.title}`);
      control.disabled = this._timerBusy;
      control.addEventListener("click", () => create ? this._createTimer(event, query) : this._deleteEpgTimer(event, service));
    } else {
      control.textContent = labels[state];
      if (uncertain) control.title = this._t("timerUncertain");
      else if (["active", "disabled"].includes(state)) control.title = this._t("searchCardDeleteUnavailable");
      else if (state === "none" && !available) control.title = this._t("timerUnavailable");
    }
    return control;
  }

  /** Track an uncertain EPG timer using the receiver's service/event identity. */
  _epgTimerKey(event) {
    return JSON.stringify([(event.sref || "").replace(/:+$/, ""), event.id]);
  }

  /** Clear results when their bouquet or time window changes. */
  _clearBrowse() {
    this._timeline.close();
    this._browseSequence = (this._browseSequence || 0) + 1;
    this._browseLoaded = false;
    this._browsePrograms = [];
    this._node("browse-axis").replaceChildren();
    this._node("browse-events").replaceChildren();
    this._node("browse-service").replaceChildren();
    this._node("browse-service").disabled = true;
    this._node("browse-filter").disabled = true;
    this._node("browse-message").textContent = this._t("browseChoose");
    this._node("browse-recording-message").textContent = "";
  }

  /** Refresh recording badges across the selected EPG window. */
  async _refreshBrowseRecordings() {
    if (!this._browseLoaded || !this._hass || !this._config || this._recordingRefreshPending) return;
    const requestId = this._requestId;
    const sequence = this._browseSequence;
    const bouquet = this._node("browse-bouquet").value;
    const kind = this._node("browse-kind").value;
    const selectedStart = Number(this._browseRequestedStart);
    const start = selectedStart > Date.now() / 1000 + 5 ? selectedStart : "now";
    this._recordingRefreshPending = true;
    try {
      const result = await this._hass.callWS({
        type: "vuplus_manager/epg/current", entry_id: this._config.entry_id,
        kind, bouquet, start_timestamp: start,
      });
      if (requestId !== this._requestId || sequence !== this._browseSequence || !this._browseLoaded) return;
      if (!Array.isArray(result.programs) || typeof result.timers_stale !== "boolean"
          || result.programs.some((row) => !Array.isArray(row.events))) {
        throw new Error("Invalid recording status response");
      }
      const events = result.programs.flatMap((row) => row.events);
      if (events.some((event) => !event || ![true, false, null].includes(event.recording)
          || ![true, false, null].includes(event.scheduled_recording)
          || (!result.timers_stale && (event.recording === null || event.scheduled_recording === null)))) {
        throw new Error("Invalid recording status response");
      }
      const key = (event) => JSON.stringify([event.sref, event.id, event.begin_timestamp]);
      const states = new Map(events.map((event) => [key(event), event]));
      let missing = false;
      for (const row of this._browsePrograms) {
        for (const event of row.events || [row.current, row.next]) {
          if (!event) continue;
          const state = states.get(key(event));
          if (!state && event.end_timestamp > Date.now() / 1000) missing = true;
          event.recording = result.timers_stale ? null : state?.recording ?? null;
          event.scheduled_recording = result.timers_stale ? null : state?.scheduled_recording ?? null;
        }
      }
      this._timeline.updateRecordings();
      this._node("browse-recording-message").textContent = result.timers_stale ? this._t("staleTimers")
        : missing ? this._t("programRecordingUnavailable") : "";
    } catch (error) {
      if (requestId !== this._requestId || sequence !== this._browseSequence || !this._browseLoaded) return;
      for (const row of this._browsePrograms) {
        for (const event of row.events || [row.current, row.next]) {
          if (event) {
            event.recording = null;
            event.scheduled_recording = null;
          }
        }
      }
      this._timeline.updateRecordings();
      this._node("browse-recording-message").textContent = this._t("programRecordingUnavailable");
      console.error("Could not refresh EPG recording status", error);
    } finally {
      this._recordingRefreshPending = false;
    }
  }

  /** Load available bouquets for the chosen television or radio kind. */
  async _loadBouquets() {
    const previousBouquet = this._node("browse-bouquet").value || this._selectedBrowseBouquet;
    const previousManualBouquet = this._node("manual-bouquet").value || this._selectedManualBouquet;
    const kind = this._node("browse-kind").value;
    this._clearBrowse();
    const requestId = this._requestId;
    const sequence = this._bouquetSequence = (this._bouquetSequence || 0) + 1;
    const select = this._node("browse-bouquet");
    const manual = this._node("manual-bouquet");
    this._manualServiceSequence = (this._manualServiceSequence || 0) + 1;
    manual.replaceChildren();
    manual.disabled = true;
    this._node("manual-service").replaceChildren();
    this._node("manual-service").disabled = true;
    this._node("manual-services-message").textContent = "";
    select.replaceChildren();
    select.disabled = true;
    this._node("browse-submit").disabled = true;
    this._node("browse-message").textContent = this._t("bouquetsLoading");
    try {
      const browseResult = await this._hass.callWS({
        type: "vuplus_manager/epg/bouquets",
        entry_id: this._config.entry_id,
        kind,
      });
      const manualResult = kind === "tv" ? browseResult : await this._hass.callWS({
        type: "vuplus_manager/epg/bouquets",
        entry_id: this._config.entry_id,
        kind: "tv",
      });
      if (requestId !== this._requestId || sequence !== this._bouquetSequence) return;
      for (const bouquet of browseResult.bouquets) {
        const option = document.createElement("option");
        option.value = bouquet.ref;
        option.textContent = bouquet.name;
        select.append(option);
      }
      for (const bouquet of manualResult.bouquets) {
        const manualOption = document.createElement("option");
        manualOption.value = bouquet.ref;
        manualOption.textContent = bouquet.name;
        manual.append(manualOption);
      }
      if (browseResult.bouquets.length) {
        select.value = browseResult.bouquets.some((bouquet) => bouquet.ref === previousBouquet) ? previousBouquet : browseResult.bouquets[0].ref;
        this._selectedBrowseBouquet = select.value;
      }
      if (manualResult.bouquets.length) {
        manual.value = manualResult.bouquets.some((bouquet) => bouquet.ref === previousManualBouquet) ? previousManualBouquet : manualResult.bouquets[0].ref;
        this._selectedManualBouquet = manual.value;
      }
      select.disabled = !browseResult.bouquets.length;
      manual.disabled = !manualResult.bouquets.length;
      this._node("browse-submit").disabled = !browseResult.bouquets.length;
      this._node("browse-message").textContent = browseResult.bouquets.length ? this._t("browseChoose") : this._t("noBouquets");
      if (manualResult.bouquets.length) this._loadManualServices();
      else this._node("manual-services-message").textContent = this._t("noBouquets");
      if (browseResult.bouquets.length) this._browse();
    } catch (error) {
      if (requestId !== this._requestId || sequence !== this._bouquetSequence) return;
      this._node("browse-message").textContent = this._t("bouquetsError");
      this._node("manual-services-message").textContent = this._t("bouquetsError");
      console.error("Could not load bouquets", error);
    }
  }

  /** Load channels for manual timer creation independently of the EPG. */
  async _loadManualServices() {
    const requestId = this._requestId;
    const sequence = this._manualServiceSequence = (this._manualServiceSequence || 0) + 1;
    const bouquet = this._node("manual-bouquet").value;
    const select = this._node("manual-service");
    select.replaceChildren();
    select.disabled = true;
    this._node("manual-services-message").textContent = this._t("manualServicesLoading");
    try {
      const result = await this._hass.callWS({
        type: "vuplus_manager/epg/services", entry_id: this._config.entry_id, bouquet,
      });
      if (requestId !== this._requestId || sequence !== this._manualServiceSequence) return;
      const placeholder = document.createElement("option");
      placeholder.value = "";
      placeholder.textContent = this._t("manualSelectService");
      select.append(placeholder);
      for (const service of result.services) {
        const option = document.createElement("option");
        option.value = service.ref;
        option.textContent = service.name;
        select.append(option);
      }
      select.value = "";
      select.disabled = !result.services.length;
      this._node("manual-services-message").textContent = result.services.length ? "" : this._t("manualNoServices");
    } catch (error) {
      if (requestId !== this._requestId || sequence !== this._manualServiceSequence) return;
      this._node("manual-services-message").textContent = this._t("manualServicesError");
      console.error("Could not load timer channels", error);
    }
  }

  /** Populate seven real calendar dates in the Home Assistant time zone. */
  _populateBrowseDates(now = Date.now()) {
    const parts = Object.fromEntries(this._dateFormatter("input").formatToParts(new Date(now)).map((part) => [part.type, part.value]));
    const today = `${parts.year}-${parts.month}-${parts.day}`;
    const select = this._node("browse-window");
    select.replaceChildren();
    const formatter = new Intl.DateTimeFormat((this._hass.language || "en").replaceAll("_", "-"), {
      timeZone: "UTC", weekday: "short", year: "numeric", month: "2-digit", day: "2-digit",
    });
    for (let index = 0; index < 7; index += 1) {
      const date = new Date(Date.parse(`${today}T12:00:00Z`) + index * 86400000);
      const option = document.createElement("option");
      option.value = date.toISOString().slice(0, 10);
      option.textContent = formatter.format(date);
      select.append(option);
    }
    select.value = today;
    this._populateBrowseTimes(now);
  }

  /** Enumerate real two-hour clock times, including both DST folds if present. */
  _populateBrowseTimes(now = Date.now()) {
    const day = this._node("browse-window").value;
    const select = this._node("browse-hours");
    select.replaceChildren();
    const formatter = this._dateFormatter("input");
    const nowParts = Object.fromEntries(formatter.formatToParts(new Date(now)).map((part) => [part.type, part.value]));
    const today = `${nowParts.year}-${nowParts.month}-${nowParts.day}`;
    const options = [];
    if (day === today) options.push({ value: "now", label: `${this._t("browseNow")} · ${nowParts.hour}:${nowParts.minute}` });
    const start = Date.parse(`${day}T00:00:00Z`) - 86400000;
    for (let timestamp = start; timestamp <= start + 3 * 86400000; timestamp += 900000) {
      if (timestamp < now) continue;
      const parts = Object.fromEntries(formatter.formatToParts(new Date(timestamp)).map((part) => [part.type, part.value]));
      if (`${parts.year}-${parts.month}-${parts.day}` !== day || parts.minute !== "00" || Number(parts.hour) % 2) continue;
      options.push({ value: String(timestamp / 1000), label: `${parts.hour}:${parts.minute}` });
    }
    const zoneFormatter = new Intl.DateTimeFormat("en", { timeZone: this._hass.config.time_zone, timeZoneName: "shortOffset" });
    for (const choice of options) {
      const option = document.createElement("option");
      option.value = choice.value;
      const duplicate = options.filter((other) => other.label === choice.label).length > 1;
      const offset = duplicate ? zoneFormatter.formatToParts(new Date(Number(choice.value) * 1000)).find((part) => part.type === "timeZoneName").value : "";
      option.textContent = `${choice.label}${offset ? ` (${offset})` : ""}`;
      select.append(option);
    }
    select.value = options[0]?.value || "";
  }

  /** Load bounded program observations for the selected bouquet and time. */
  async _browse() {
    const bouquet = this._node("browse-bouquet").value;
    if (!bouquet) return;
    const chosen = this._node("browse-hours").value;
    const now = Date.now();
    const parts = Object.fromEntries(this._dateFormatter("input").formatToParts(new Date(now)).map((part) => [part.type, part.value]));
    const today = `${parts.year}-${parts.month}-${parts.day}`;
    if (!chosen || (chosen === "now" && this._node("browse-window").value !== today)
        || (chosen !== "now" && Number(chosen) * 1000 < now)) {
      this._populateBrowseDates();
      this._clearBrowse();
      this._node("browse-message").textContent = this._t("browseTimeExpired");
      return;
    }
    const requestId = this._requestId;
    const sequence = this._browseSequence = (this._browseSequence || 0) + 1;
    const selectedService = this._node("browse-service").value || this._selectedBrowseService;
    this._timeline.close();
    this._browseLoaded = false;
    this._node("browse-service").disabled = true;
    this._node("browse-filter").disabled = true;
    this._node("browse-message").textContent = this._t("browseLoading");
    this._node("browse-recording-message").textContent = "";
    this._node("browse-axis").replaceChildren();
    this._node("browse-events").replaceChildren();
    try {
      const result = await this._hass.callWS({
        type: "vuplus_manager/epg/current",
        entry_id: this._config.entry_id,
        kind: this._node("browse-kind").value,
        bouquet,
        start_timestamp: chosen === "now" ? "now" : Number(chosen),
      });
      if (requestId !== this._requestId || sequence !== this._browseSequence) return;
      if (!Array.isArray(result.programs) || !Number.isFinite(result.start) || !Number.isFinite(result.end) || result.end <= result.start) {
        throw new Error("Invalid current-program response");
      }
      this._browseLoaded = true;
      this._browseRequestedStart = chosen;
      this._browsePrograms = result.programs;
      this._receiverControlAvailable = result.receiver_control_available === true;
      this._instantRecordAvailable = result.instant_record_available === true;
      this._browseTimerAvailable = result.timer_create_available && !result.timers_stale;
      this._browseTimersStale = result.timers_stale;
      this._browseStart = result.start;
      this._browseEnd = result.end;
      const select = this._node("browse-service");
      select.replaceChildren();
      const all = document.createElement("option");
      all.value = "";
      all.textContent = this._t("browseAllServices");
      select.append(all);
      for (const { service } of result.programs) {
        const option = document.createElement("option");
        option.value = service.ref;
        option.textContent = service.name;
        select.append(option);
      }
      select.value = result.programs.some(({ service }) => service.ref === selectedService) ? selectedService : "";
      this._selectedBrowseService = select.value;
      select.disabled = false;
      this._node("browse-filter").disabled = false;
      this._renderBrowseEvents();
    } catch (error) {
      if (requestId !== this._requestId || sequence !== this._browseSequence) return;
      this._browseLoaded = false;
      this._browsePrograms = [];
      this._node("browse-axis").replaceChildren();
      this._node("browse-events").replaceChildren();
      this._node("browse-service").disabled = true;
      this._node("browse-filter").disabled = true;
      this._node("browse-message").textContent = this._t("browseError");
      console.error("Could not load bouquet EPG", error);
    }
  }

  /** Filter loaded program rows without making another receiver request. */
  _renderBrowseEvents() {
    if (!this._browseLoaded) return;
    const service = this._node("browse-service").value;
    const filter = this._node("browse-filter").value.trim().toLowerCase();
    const rows = this._browsePrograms.filter((row) =>
      (!service || row.service.ref === service)
      && (!filter || (row.events || [row.current, row.next]).some((event) =>
        event && [event.title, event.shortdesc, event.longdesc].some((text) => text?.toLowerCase().includes(filter)))));
    this._node("browse-message").textContent = [
      `${this._formatDate(this._browseStart)} – ${this._formatDate(this._browseEnd)}`,
      this._t("programBounded"),
      this._node("browse-kind").value === "radio" ? this._t("radioEpgUnverified") : "",
      this._browseTimersStale ? this._t("staleTimers") : "",
      !this._browseTimerAvailable && !this._browseTimersStale ? this._t("timerUnavailable") : "",
      rows.length ? "" : this._t(filter && this._browsePrograms.length ? "noMatchingEvents" : "noEvents"),
    ].filter(Boolean).join(" ");
    this._timeline.render(rows, this._browseStart, this._browseEnd, this._browseTimerAvailable, this._browseTimersStale);
  }

  /** Recheck the power state and request a guarded channel change for an on-air event. */
  async _switchReceiverChannel(event, service, button, notice) {
    if (this._receiverBusy) return;
    const now = Date.now() / 1000;
    if (!(event.begin_timestamp <= now && now < event.end_timestamp)) {
      button.disabled = true;
      notice.textContent = this._t("receiverOnlyCurrent");
      return;
    }
    this._receiverBusy = true;
    button.disabled = true;
    notice.textContent = this._t("receiverSwitching");
    let failed = false;
    let powerMayHaveChanged = false;
    try {
      const state = await this._hass.callWS({
        type: "vuplus_manager/receiver/status", entry_id: this._config.entry_id,
      });
      if (state.control_available !== true || typeof state.standby !== "boolean") {
        throw new Error("Receiver control is unavailable");
      }
      const wakeConfirmed = state.standby && window.confirm(
        this._t("receiverWakeConfirm").replace("{service}", service),
      );
      if (state.standby && !wakeConfirmed) {
        notice.textContent = "";
        return;
      }
      powerMayHaveChanged = state.standby;
      await this._hass.callWS({
        type: "vuplus_manager/receiver/zap", entry_id: this._config.entry_id,
        bouquet: this._node("browse-bouquet").value, sref: event.sref, event_id: event.id,
        begin_timestamp: event.begin_timestamp, end_timestamp: event.end_timestamp,
        wake_confirmed: Boolean(wakeConfirmed),
      });
      notice.textContent = this._t("receiverSwitched");
    } catch (error) {
      failed = true;
      notice.textContent = this._t(error?.code === "wake_confirmation_required"
        ? "receiverWakeRequired" : "receiverSwitchError");
      console.error("Could not verify receiver channel change", error);
    } finally {
      this._receiverBusy = false;
      const current = Date.now() / 1000;
      button.disabled = failed || !(event.begin_timestamp <= current && current < event.end_timestamp);
      if (powerMayHaveChanged) this._loadReceiverPower();
    }
  }

  /** Confirm recording of an on-air event on the already tuned TV service. */
  async _startInstantRecording(event, service, button, notice) {
    if (this._receiverBusy) return;
    const now = Date.now() / 1000;
    if (!(event.begin_timestamp <= now && now < event.end_timestamp)) {
      button.disabled = true;
      notice.textContent = this._t("receiverOnlyCurrent");
      return;
    }
    if (!window.confirm(this._t("instantRecordConfirm").replace("{service}", service))) return;
    this._receiverBusy = true;
    button.disabled = true;
    notice.textContent = this._t("instantRecordStarting");
    try {
      await this._hass.callWS({
        type: "vuplus_manager/receiver/record_now", entry_id: this._config.entry_id,
        bouquet: this._node("browse-bouquet").value, sref: event.sref, event_id: event.id,
        begin_timestamp: event.begin_timestamp, end_timestamp: event.end_timestamp, confirm: true,
      });
      notice.textContent = this._t("instantRecordStarted");
      this._loadTimers(this._timerOffset || 0);
    } catch (error) {
      notice.textContent = this._t(error?.code === "recording_wrong_service" ? "instantRecordWrongService"
        : error?.code === "recording_exists" ? "instantRecordExists" : "instantRecordError");
      console.error("Could not verify instant recording", error);
    } finally {
      this._receiverBusy = false;
    }
  }

  /** Confirm and create one timer through the authenticated HA API. */
  async _createTimer(event, query) {
    if (this._timerBusy || !window.confirm(this._t("confirmTimer").replace("{title}", event.title))) return;
    this._timerBusy = true;
    const requestId = this._requestId;
    this._node("timer-message").textContent = this._t("timerCreating");
    this._setActionNotice(this._t("timerCreating"));
    for (const button of this.shadowRoot.querySelectorAll("#events button, #browse-events button, #program-dialog button.timer-control")) button.disabled = true;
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
      if (requestId === this._requestId && (error.code === "timer_uncertain" || error.code === "timer_uncertain_found")) {
        this._uncertainEpgTimers.add(this._epgTimerKey(event));
      }
      message = error.code === "timer_uncertain_found"
        ? this._t("timerUncertainFound")
        : error.code === "timer_uncertain"
          ? this._t("timerUncertain")
          : `${this._t("timerCreateError")} ${error.message || ""}`.trim();
      console.error("Could not create receiver timer", error);
    }
    try {
      if (requestId !== this._requestId) return;
      if (this._node("query").value.trim()) await this._search();
      if (this._browseLoaded) await this._browse();
      if (requestId === this._requestId) {
        this._node("timer-message").textContent = message;
        this._setActionNotice(message);
      }
    } finally {
      this._timerBusy = false;
      for (const button of this.shadowRoot.querySelectorAll("#events button, #browse-events button, #program-dialog button.timer-control")) button.disabled = false;
    }
    if (requestId === this._requestId) this._loadTimers(this._timerOffset);
  }

  /** Confirm and remove only the timer associated with this exact EPG event. */
  async _deleteEpgTimer(event, service) {
    if (this._timerBusy) return;
    const unavailable = this._uncertainEpgTimers.has(this._epgTimerKey(event)) ? "timerUncertain"
      : !hasDeleteDetails(event) ? "searchCardDeleteUnavailable"
        : event.begin_timestamp <= Date.now() / 1000 ? "searchCardExpired" : "";
    if (unavailable) {
      this._setActionNotice(this._t(unavailable));
      if (this._node("program-dialog").open) this._node("program-dialog-notice").textContent = this._t(unavailable);
      return;
    }
    const values = {
      title: event.title, service: service || event.sname || this._t("unknownService"),
      when: this._formatDate(event.begin_timestamp), timerName: event.timer_delete_details.name,
      timerBegin: this._formatDate(event.timer_delete_details.begin), timerEnd: this._formatDate(event.timer_delete_details.end),
    };
    const confirmation = this._t("searchCardConfirmDelete")
      .replace(/\{(title|service|when|timerName|timerBegin|timerEnd)\}/g, (_match, field) => values[field]);
    if (!window.confirm(confirmation)) return;
    this._timerBusy = true;
    const requestId = this._requestId;
    this._setActionNotice(this._t("timerActionBusy"));
    for (const button of this.shadowRoot.querySelectorAll("#events button, #browse-events button, #program-dialog button.timer-control")) button.disabled = true;
    let message;
    try {
      const result = await this._hass.callWS({
        type: "vuplus_manager/timer/manage", entry_id: this._config.entry_id, action: "delete",
        token: event.timer_delete_token, confirm: true,
        epg_event: { sref: event.sref, id: event.id, begin_timestamp: event.begin_timestamp, end_timestamp: event.end_timestamp },
      });
      if (result.outcome !== "deleted") throw new Error("Unconfirmed timer deletion");
      message = this._t("searchCardDeleted");
    } catch (error) {
      const certain = ["timer_unavailable", "timer_changed", "timer_stale", "timer_check_failed",
        "timer_rejected", "unauthorized", "invalid_format"].includes(error.code);
      if (requestId === this._requestId && !certain) this._uncertainEpgTimers.add(this._epgTimerKey(event));
      message = certain ? `${this._t("timerActionError")} ${error.message || ""}`.trim() : this._t("timerUncertain");
      console.error("Could not remove the EPG timer", error);
    }
    try {
      if (requestId !== this._requestId) return;
      if (this._node("query").value.trim()) await this._search();
      if (this._browseLoaded) await this._browse();
      if (requestId === this._requestId) {
        this._node("timer-message").textContent = message;
        this._setActionNotice(message);
      }
    } finally {
      this._timerBusy = false;
      for (const button of this.shadowRoot.querySelectorAll("#events button, #browse-events button, #program-dialog button.timer-control")) button.disabled = false;
    }
    if (requestId === this._requestId) await this._loadTimers(this._timerOffset);
  }

  /** Load a single page of receiver timer metadata. */
  async _loadTimers(offset) {
    const requestId = this._requestId;
    const sequence = this._timerSequence = (this._timerSequence || 0) + 1;
    this._node("timers-message").textContent = this._t("loadingTimers");
    this._clearCollection("timers");
    this._node("timers").replaceChildren();
    this._node("timers-previous").disabled = true;
    this._node("timers-next").disabled = true;
    this._node("manual-open").disabled = true;
    try {
      const result = await this._hass.callWS({
        type: "vuplus_manager/timers/list",
        entry_id: this._config.entry_id,
        offset,
        limit: 50,
      });
      if (requestId !== this._requestId || sequence !== this._timerSequence) return;
      this._timerOffset = offset;
      this._layout.setManualAvailable(Boolean(result.management_available && !result.stale));
      this._node("manual-timezone").textContent = this._hass.config.time_zone;
      this._node("timers-message").textContent = [
        result.stale ? this._t("staleTimers") : "",
        result.total ? this._t("timersCount").replace("{count}", String(result.total)) : this._t("noTimers"),
      ].filter(Boolean).join(" ");
      for (const timer of result.timers) {
        const item = this._appendItem("timers", timer.title || this._t("noTitle"), [
          timer.service || this._t("unknownService"),
          timer.begin === null || timer.end === null ? this._t("unknownDate")
            : `${this._formatDate(timer.begin)} – ${this._formatDate(timer.end)}`,
          this._formatRepeat(timer.repeat),
        ], {
          label: timer.enabled === true ? this._t("timerEnabled") : timer.enabled === false ? this._t("timerDisabled") : this._t("timerUnknown"),
          state: result.stale ? "unknown" : timer.enabled === true ? "active" : timer.enabled === false ? "disabled" : "unknown",
          note: result.stale ? this._t("staleTimers") : "",
        }, true);
        if (result.management_available && !result.stale) {
          for (const action of ["toggle", "delete"]) {
            const token = action === "delete" ? (timer.delete_token || timer.action_token) : timer.action_token;
            if (!token) continue;
            const button = document.createElement("button");
            button.type = "button";
            const label = action === "delete" ? this._t("timerManageDelete")
              : timer.enabled ? this._t("timerManageDisable") : this._t("timerManageEnable");
            if (action === "delete") this._layout.appendDeleteIcon(button, label);
            else button.textContent = label;
            button.disabled = this._timerBusy;
            button.addEventListener("click", () => this._manageTimer(action, token, timer.title, label));
            if (action === "delete") {
              button.className = "danger";
              this._itemHeaderActions(item).append(button);
            } else {
              this._itemDetails(item).append(button);
            }
          }
          if (timer.toggle_unavailable_reason) {
            const notice = document.createElement("p");
            notice.className = "notice";
            const reason = timer.toggle_unavailable_reason;
            const message = reason === "recurring" ? "timerToggleRecurringUnavailable"
              : reason === "uncertain" ? "timerToggleUncertainUnavailable" : "timerToggleUnsupportedUnavailable";
            notice.textContent = this._t(message);
            this._itemDetails(item).append(notice);
          }
        }
        if (result.edit_available && !result.stale && timer.edit_unavailable_reason) {
          const notice = document.createElement("p");
          notice.className = "notice";
          const reason = timer.edit_unavailable_reason;
          const message = reason === "running" ? "timerEditRunningUnavailable"
            : reason === "recurrence" ? "timerEditRecurrenceUnavailable"
              : reason === "uncertain" ? "timerEditUncertainUnavailable" : "timerEditProfileUnavailable";
          notice.textContent = this._t(message);
          this._itemDetails(item).append(notice);
        }
        if (result.edit_available && !result.stale && timer.edit_token) {
          const label = document.createElement("label");
          label.textContent = this._t(timer.rename_ascii_only ? "timerRenameNameAscii" : "timerRenameName");
          const input = document.createElement("input");
          input.type = "text";
          input.value = timer.title || "";
          input.maxLength = 200;
          label.append(input);
          const button = document.createElement("button");
          button.type = "button";
          button.textContent = this._t("timerRename");
          button.disabled = this._timerBusy;
          button.addEventListener("click", () => this._renameTimer(timer.edit_token, timer.title, input.value, timer.rename_ascii_only));
          this._itemDetails(item).append(label, button);
          if (result.reschedule_available && timer.reschedule_unavailable_reason) {
            const notice = document.createElement("p");
            notice.className = "notice";
            notice.textContent = this._t("timerRescheduleOneMinuteOnly");
            this._itemDetails(item).append(notice);
          }
          if (result.reschedule_available && timer.reschedule_allowed === true && (timer.enabled === true || timer.enabled === false) && timer.begin % 60 === 0 && timer.end % 60 === 0) {
            const beginLabel = document.createElement("label");
            beginLabel.textContent = this._t("manualBegin");
            const begin = document.createElement("input");
            begin.type = "datetime-local";
            begin.value = this._formatLocalInput(timer.begin);
            beginLabel.append(begin);
            const endLabel = document.createElement("label");
            endLabel.textContent = this._t("manualEnd");
            const end = document.createElement("input");
            end.type = "datetime-local";
            end.value = this._formatLocalInput(timer.end);
            endLabel.append(end);
            const change = document.createElement("button");
            change.type = "button";
            change.textContent = this._t("timerReschedule");
            change.disabled = this._timerBusy;
            change.addEventListener("click", () => this._rescheduleTimer(timer.edit_token, timer.title, begin.value, end.value));
            this._itemDetails(item).append(beginLabel, endLabel, change);
          }
          if (result.reschedule_available && timer.shift_minute_allowed) {
            const shift = document.createElement("button");
            shift.type = "button";
            shift.textContent = this._t("timerShiftMinute");
            shift.disabled = this._timerBusy;
            shift.addEventListener("click", () => this._rescheduleTimer(
              timer.edit_token, timer.title, this._formatLocalInput(timer.begin + 60), this._formatLocalInput(timer.end + 60),
            ));
            this._itemDetails(item).append(shift);
          }
        }
      }

      this._node("timers-previous").disabled = offset === 0;
      this._node("timers-next").disabled = offset + result.timers.length >= result.total;
    } catch (error) {
      if (requestId !== this._requestId || sequence !== this._timerSequence) return;
      this._layout.setManualAvailable(false);
      this._clearCollection("timers");
      this._node("timers").replaceChildren();
      this._node("timers-message").textContent = this._t("timersError");
      console.error("Could not load timers", error);
    }
  }

  /** Create a disabled timer using a service from the loaded bouquet. */
  async _createManualTimer() {
    if (this._timerBusy) return;
    const service = this._node("manual-service").value;
    const bouquet = this._node("manual-bouquet").value;
    if (!bouquet || !service || this._node("manual-service").disabled) {
      this._setTimerActionMessage(this._t("manualChooseService"));
      return;
    }
    const name = this._node("manual-name").value.trim();
    const weekdayKeys = ["weekdayMonday", "weekdayTuesday", "weekdayWednesday", "weekdayThursday", "weekdayFriday", "weekdaySaturday", "weekdaySunday"];
    const days = weekdayKeys.filter((_day, index) => this._node(`manual-day-${index}`).checked);
    const repeated = weekdayKeys.reduce((mask, _day, index) => mask | (this._node(`manual-day-${index}`).checked ? 1 << index : 0), 0);
    const confirmation = repeated
      ? this._t("confirmManualRepeat").replace("{title}", name).replace("{days}", days.map((day) => this._t(day)).join(", "))
      : this._t("confirmManual").replace("{title}", name);
    if (!window.confirm(confirmation)) return;
    const created = await this._timerAction({
      type: "vuplus_manager/timer/manual_create",
      bouquet,
      sref: service,
      name,
      begin: this._node("manual-begin").value,
      end: this._node("manual-end").value,
      ...(repeated ? { repeated } : {}),
    });
    if (created) this._layout.closeManual();
  }

  /** Confirm one timer action; the server rechecks the full identity. */
  async _manageTimer(action, token, title, label) {
    if (this._timerBusy || !window.confirm(this._t("confirmManage")
      .replace("{action}", label).replace("{title}", title))) return;
    await this._timerAction({ type: "vuplus_manager/timer/manage", action, token });
  }

  /** Confirm a narrowly eligible timer rename. */
  async _renameTimer(token, title, value, asciiOnly = false) {
    if (this._timerBusy) return;
    const name = value.trim();
    if (!name || name.length > 200 || !(asciiOnly ? /^[\x20-\x7e]+$/ : /^[\x20-\x7eÄÖÜäöüß]+$/).test(name) || name === title) {
      this._node("timer-action-message").textContent = this._t(asciiOnly ? "timerRenameInvalidAscii" : "timerRenameInvalid");
      return;
    }
    const confirmation = this._t("confirmRename").replace(/\{(old|name)\}/g, (_match, field) =>
      field === "old" ? title : name);
    if (!window.confirm(confirmation)) return;
    await this._timerAction({ type: "vuplus_manager/timer/rename", token, name });
  }

  /** Format an instant for a local-time input in the Home Assistant time zone. */
  _formatLocalInput(timestamp) {
    const parts = this._dateFormatter("input").formatToParts(new Date(timestamp * 1000));
    const value = Object.fromEntries(parts.map((part) => [part.type, part.value]));
    return `${value.year}-${value.month}-${value.day}T${value.hour}:${value.minute}`;
  }

  /** Confirm a time change for an eligible timer. */
  async _rescheduleTimer(token, title, begin, end) {
    if (this._timerBusy) return;
    if (!begin || !end) {
      this._node("timer-action-message").textContent = this._t("timerRescheduleInvalid");
      return;
    }
    const values = { title, begin, end };
    const confirmation = this._t("confirmReschedule").replace(/\{(title|begin|end)\}/g, (_match, field) => values[field]);
    if (!window.confirm(confirmation)) return;
    await this._timerAction({ type: "vuplus_manager/timer/reschedule", token, begin, end });
  }

  /** Run a confirmed timer action and refresh the timer snapshot. */
  async _timerAction(request) {
    this._timerBusy = true;
    const requestId = this._requestId;
    this._node("manual-submit").disabled = true;
    this._node("manual-open").disabled = true;
    this._setTimerActionMessage(this._t("timerActionBusy"));
    let message;
    let success = false;
    try {
      await this._hass.callWS({ ...request, entry_id: this._config.entry_id, confirm: true });
      message = this._t("timerActionDone");
      success = true;
    } catch (error) {
      message = error.code === "timer_uncertain" ? this._t("timerUncertain")
        : `${this._t("timerActionError")} ${error.message || ""}`.trim();
      console.error("Could not update receiver timer", error);
    } finally {
      this._timerBusy = false;
    }
    if (requestId !== this._requestId) return;
    await this._loadTimers(this._timerOffset);
    if (this._node("query").value.trim()) await this._search();
    if (this._browseLoaded) await this._browse();
    if (requestId === this._requestId) {
      this._setTimerActionMessage(message);
      return success;
    }
  }

  /** Keep action feedback visible both in the timer section and an open dialog. */
  _setTimerActionMessage(message) {
    this._node("timer-action-message").textContent = message;
    this._node("manual-action-message").textContent = message;
    this._setActionNotice(message);
  }

  /** Show or hide recording filters without changing their values or results. */
  _setRecordingFiltersOpen(open) {
    this._recordingFiltersOpen = open;
    this._node("recordings-form").hidden = !open;
    this._node("recording-filters-toggle").setAttribute("aria-expanded", String(open));
  }

  /** Discover roots and bookmarks only through server-issued folder IDs. */
  async _loadRecordingFolders() {
    const requestId = this._requestId;
    const sequence = this._folderSequence = (this._folderSequence || 0) + 1;
    const select = this._node("recording-folder");
    const selected = select.value;
    this._node("recording-folders-message").textContent = "";
    try {
      const result = await this._hass.callWS({
        type: "vuplus_manager/recordings/folders", entry_id: this._config.entry_id,
        ...(selected ? { folder_id: selected } : {}),
      });
      if (requestId !== this._requestId || sequence !== this._folderSequence) return;
      if (!Array.isArray(result.folders)) throw new Error("Invalid recording folders response");
      const option = document.createElement("option");
      option.value = "";
      option.textContent = this._t("recordingDefault");
      select.replaceChildren(option);
      for (const folder of result.folders) {
        const node = document.createElement("option");
        node.value = folder.id;
        node.textContent = folder.name;
        select.append(node);
      }
      select.value = selected;
    } catch (error) {
      if (requestId !== this._requestId || sequence !== this._folderSequence) return;
      this._node("recording-folders-message").textContent = this._t("recordingFoldersError");
      console.error("Could not load recording folders", error);
    }
  }

  /** Load a single filtered page of recording metadata. */
  async _loadRecordings(offset) {
    const requestId = this._requestId;
    const sequence = this._recordingSequence = (this._recordingSequence || 0) + 1;
    this._recordingInfo?.cancel();
    this._recordingInfo = null;
    this._node("recordings-message").textContent = this._t("loadingRecordings");
    this._node("recordings").replaceChildren();
    this._node("recording-detail").replaceChildren();
    this._node("recording-detail").hidden = true;
    this._selectedRecording = null;
    this._recordingRows = [];
    this._recordingActionButtons = [];
    this._recordingPlayback.reset();
    this._node("previous").disabled = true;
    this._node("next").disabled = true;
    try {
      const request = {
        type: "vuplus_manager/recordings/list",
        entry_id: this._config.entry_id,
        offset,
        limit: 50,
        query: this._node("recording-query").value.trim(),
        sort: this._node("recording-sort").value,
        ...(this._node("recording-folder").value ? { folder_id: this._node("recording-folder").value } : {}),
      };
      const result = await this._hass.callWS(request);
      if (requestId !== this._requestId || sequence !== this._recordingSequence) return;
      if (typeof result.tmdb_enabled === "boolean") this._setTmdbEnabled(result.tmdb_enabled);
      this._offset = offset;
      const filtersActive = Boolean(request.query || request.folder_id || request.sort !== "date_desc");
      this._node("recording-filters-active").hidden = !filtersActive;
      this._node("recording-filters-toggle").setAttribute("aria-label", this._t(filtersActive ? "recordingFiltersActive" : "recordingFilters"));
      this._node("recordings-message").textContent = result.stale
        ? this._t("staleRecordings")
        : result.total ? this._t("recordingsCount").replace("{count}", String(result.total)) : this._t("noRecordings");
      if (result.actions_uncertain) {
        this._node("recording-action-message").textContent = this._t("recordingActionUncertain");
      } else if (result.playback_uncertain || result.playback_status_error) {
        this._node("recording-action-message").textContent = this._t(
          result.playback_uncertain ? "playbackError" : "playbackStatusError",
        );
      }
      const sortedByDate = this._node("recording-sort").value !== "title";
      const locale = (this._hass.language || "en").replaceAll("_", "-");
      const timeZone = this._hass.config.time_zone;
      const dayFormat = new Intl.DateTimeFormat(locale, { timeZone, weekday: "long", year: "numeric", month: "long", day: "numeric" });
      const timeFormat = new Intl.DateTimeFormat(locale, { timeZone, hour: "2-digit", minute: "2-digit" });
      let previousDay;
      for (const recording of result.recordings) {
        const date = recording.recording_time === null ? null : new Date(recording.recording_time * 1000);
        const day = date ? dayFormat.format(date) : this._t("unknownDate");
        if (sortedByDate && day !== previousDay) {
          const heading = document.createElement("li");
          heading.className = "recording-day";
          heading.textContent = day;
          this._node("recordings").append(heading);
          previousDay = day;
        }
        const item = document.createElement("li");
        item.className = "recording-item";
        const select = document.createElement("button");
        select.type = "button";
        select.className = "recording-row";
        select.setAttribute("aria-pressed", "false");
        const icon = document.createElement("span");
        icon.className = "recording-icon";
        icon.innerHTML = this._layout.icon("recordings");
        icon.setAttribute("aria-hidden", "true");
        const summary = document.createElement("span");
        summary.className = "recording-summary";
        const title = document.createElement("strong");
        title.textContent = recording.title || this._t("noTitle");
        const metadata = document.createElement("span");
        metadata.className = "recording-meta";
        metadata.textContent = [
          recording.service || this._t("unknownService"),
          date ? (sortedByDate ? timeFormat.format(date) : this._formatDate(recording.recording_time)) : this._t("unknownDate"),
          this._formatRecordingLength(recording.length),
        ].filter(Boolean).join(" · ");
        select.setAttribute("aria-label", [
          title.textContent,
          recording.service || this._t("unknownService"),
          date ? this._formatDate(recording.recording_time) : this._t("unknownDate"),
          this._formatRecordingLength(recording.length),
        ].filter(Boolean).join(" · "));
        summary.append(title, metadata);
        if (recording.description) {
          const preview = document.createElement("span");
          preview.className = "recording-preview";
          preview.textContent = recording.description.trim().split(/\r?\n/)[0];
          summary.append(preview);
        }
        const arrow = document.createElement("span");
        arrow.className = "recording-arrow";
        arrow.setAttribute("aria-hidden", "true");
        arrow.textContent = "›";
        select.append(icon, summary, arrow);
        const inline = document.createElement("div");
        inline.className = "recording-detail recording-inline-detail";
        inline.id = `recording-inline-${this._recordingRows.length}`;
        select.setAttribute("aria-controls", `recording-detail ${inline.id}`);
        inline.hidden = true;
        const row = { recording, select, inline, stale: result.stale, folderId: this._node("recording-folder").value };
        select.addEventListener("click", () => this._selectRecording(row));
        item.append(select, inline);
        this._node("recordings").append(item);
        this._recordingRows.push(row);
      }
      if (this._recordingRows.length) this._showRecordingPlaceholder();
      this._node("previous").disabled = offset === 0;
      this._node("next").disabled = offset + result.recordings.length >= result.total;
    } catch (error) {
      if (requestId !== this._requestId || sequence !== this._recordingSequence) return;
      this._node("recordings").replaceChildren();
      this._node("recording-detail").replaceChildren();
      this._node("recording-detail").hidden = true;
      this._selectedRecording = null;
      this._recordingRows = [];
      this._recordingActionButtons = [];
      this._recordingPlayback.reset();
      this._node("recordings-message").textContent = this._t("recordingsError");
      console.error("Could not load recordings", error);
    }
  }

  /** Format receiver minute:second durations without changing unknown formats. */
  _formatRecordingLength(length) {
    if (!length) return "";
    const match = /^(\d+):([0-5]\d)$/.exec(length);
    if (!match) return length;
    const minutes = Number(match[1]);
    if (!Number.isSafeInteger(minutes)) return length;
    return `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}:${match[2]}`;
  }

  /** Display one selected recording alongside the list or inline on narrow cards. */
  _selectRecording(selected) {
    const close = this._selectedRecording === selected;
    this._recordingInfo?.cancel();
    this._recordingInfo = null;
    this._selectedRecording = close ? null : selected;
    this._recordingActionButtons = [];
    this._recordingPlayback.reset();
    for (const row of this._recordingRows) {
      const active = row === this._selectedRecording;
      row.select.setAttribute("aria-pressed", String(active));
      row.inline.hidden = !active;
      row.inline.replaceChildren();
    }
    const detail = this._node("recording-detail");
    detail.replaceChildren();
    detail.hidden = false;
    if (this._selectedRecording) {
      const info = this._tmdbEnabled && selected.recording.title ? this._movieInfo(selected.recording.title) : null;
      this._recordingInfo = info;
      this._renderRecordingDetail(detail, selected, info);
      this._renderRecordingDetail(selected.inline, selected, info);
      if (info) info.load();
    } else this._showRecordingPlaceholder();
  }

  /** Explain the empty detail area until a recording is selected. */
  _showRecordingPlaceholder() {
    const detail = this._node("recording-detail");
    const hint = document.createElement("p");
    hint.className = "notice";
    hint.textContent = this._t("recordingChoose");
    detail.replaceChildren(hint);
    detail.hidden = false;
  }

  /** Populate a recording detail panel using receiver-provided text only. */
  _renderRecordingDetail(panel, row, info = null) {
    const { recording } = row;
    const heading = document.createElement("h3");
    heading.textContent = this._t("recordingDetails");
    const title = document.createElement("strong");
    title.className = "recording-detail-title";
    title.textContent = recording.title || this._t("noTitle");
    panel.append(heading, title);
    for (const [label, value] of [
      [this._t("recordingService"), recording.service || this._t("unknownService")],
      [this._t("recordingDate"), recording.recording_time === null ? this._t("unknownDate") : this._formatDate(recording.recording_time)],
      [this._t("recordingDuration"), this._formatRecordingLength(recording.length)],
    ]) {
      if (!value) continue;
      const fact = document.createElement("div");
      fact.className = "recording-fact";
      const name = document.createElement("span");
      name.textContent = label;
      const content = document.createElement("span");
      content.textContent = value;
      fact.append(name, content);
      panel.append(fact);
    }
    if (!row.stale && recording.playback_token) {
      panel.append(this._recordingPlayback.render(recording, row.folderId));
    }
    if (info) panel.append(info.createView(recording.description || ""));
    else if (recording.description) panel.append(this._description(recording.description));
    if (!row.stale && recording.stop_token) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = this._t("recordingStop");
      button.disabled = Boolean(this._recordingActionBusy);
      button.addEventListener("click", () => this._manageRecording(recording, row.folderId, "stop", recording.stop_token));
      this._recordingActionButtons.push(button);
      panel.append(button);
    }
    if (!row.stale && recording.action_token && ["delete", "stop_delete"].includes(recording.action)) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "danger";
      button.disabled = Boolean(this._recordingActionBusy);
      this._layout.appendDeleteIcon(button, this._t(recording.action === "delete" ? "recordingDelete" : "recordingStopDelete"));
      button.addEventListener("click", () => this._manageRecording(recording, row.folderId));
      this._recordingActionButtons.push(button);
      panel.append(button);
      const hint = document.createElement("p");
      hint.className = "notice recording-delete-hint";
      hint.textContent = this._t("recordingDeleteHint");
      panel.append(hint);
    }
  }

  /** Confirm the selected recording action and preserve partial-failure feedback. */
  async _manageRecording(recording, folderId, action = recording.action, token = recording.action_token) {
    if (this._recordingActionBusy) return;
    const confirmation = this._t(action === "stop" ? "recordingConfirmStopOnly"
      : action === "delete" ? "recordingConfirmDelete" : "recordingConfirmStop")
      .replace("{title}", recording.title || this._t("noTitle"))
      .replace("{service}", recording.service || this._t("unknownService"))
      .replace("{date}", recording.recording_time ? this._formatDate(recording.recording_time) : this._t("unknownDate"));
    if (!window.confirm(confirmation)) return;
    const requestId = this._requestId;
    this._recordingActionBusy = true;
    for (const button of this._recordingActionButtons || []) button.disabled = true;
    this._node("recording-action-message").textContent = this._t("recordingActionBusy");
    this._setActionNotice(this._t("recordingActionBusy"));
    let message;
    try {
      await this._hass.callWS({
        type: "vuplus_manager/recordings/manage", entry_id: this._config.entry_id,
        action, token, confirm: true,
        ...(folderId ? { folder_id: folderId } : {}),
      });
      message = this._t(action === "stop" ? "recordingStopped" : "recordingActionDone");
    } catch (error) {
      const key = {
        recording_stopped_delete_failed: "recordingPartialFailure",
        recording_stop_uncertain: "recordingStopUncertain",
        recording_uncertain: "recordingActionUncertain",
      }[error.code] || "recordingActionFailed";
      message = this._t(key);
      console.error("Could not complete recording operation", error);
    } finally {
      this._recordingActionBusy = false;
    }
    if (requestId !== this._requestId) return;
    await Promise.all([this._loadRecordings(this._offset), this._loadTimers(this._timerOffset || 0), this._loadStatus()]);
    if (requestId === this._requestId) {
      this._node("recording-action-message").textContent = message;
      this._setActionNotice(message);
    }
  }

  /** Keep action results and uncertain outcomes visible across section changes. */
  _setActionNotice(message) {
    this._actionNotice = message;
    this._node("action-notice").textContent = message;
  }

  /** Follow card width changes without recreating editable detail controls. */
  _connectCollectionResize() {
    if (this._collectionObserver || this._collectionResizeHandler) return;
    if (typeof window.ResizeObserver === "function") {
      this._collectionObserver = new window.ResizeObserver(() => this._placeCollectionDetails());
      this._collectionObserver.observe(this);
    } else if (typeof window.addEventListener === "function") {
      this._collectionResizeHandler = () => this._placeCollectionDetails();
      window.addEventListener("resize", this._collectionResizeHandler);
    }
  }

  /** Clear a collection's selection before replacing its server snapshot. */
  _clearCollection(listId) {
    const side = this._node(`${listId}-detail`);
    const placeholder = document.createElement("p");
    placeholder.className = "recording-detail notice";
    placeholder.textContent = this._t(listId === "timers" ? "timerChoose" : "autoChoose");
    side.replaceChildren(placeholder);
    side.hidden = true;
    this._collections[listId] = { rows: [], selected: null, placeholder };
  }

  /** Place selected details in the side panel or directly below the row. */
  _placeCollectionDetails() {
    const wide = this.clientWidth >= 850;
    for (const [listId, state] of Object.entries(this._collections)) {
      const side = this._node(`${listId}-detail`);
      for (const row of state.rows) {
        const selected = row === state.selected;
        const target = selected && wide ? side : row.item;
        if (row.panel.parentNode !== target) {
          const focused = this.shadowRoot.activeElement;
          const restoreFocus = focused && row.panel.contains(focused);
          target.append(row.panel);
          if (restoreFocus) focused.focus();
        }
        row.panel.hidden = !selected;
        row.button.setAttribute("aria-pressed", String(selected));
        row.button.setAttribute("aria-expanded", String(selected));
      }
      state.placeholder.hidden = !!state.selected;
      side.hidden = !wide || !state.rows.length;
    }
  }

  /** Select or close one timer or rule without discarding its edit inputs. */
  _selectCollectionItem(listId, row) {
    const state = this._collections[listId];
    state.selected = state.selected === row ? null : row;
    this._placeCollectionDetails();
  }

  /** Add a compact, keyboard-operable row and its single editable detail panel. */
  _appendCollectionItem(listId, title, details, status) {
    if (!this._collections[listId]) this._clearCollection(listId);
    const state = this._collections[listId];
    const item = document.createElement("li");
    item.className = "recording-item";
    const button = document.createElement("button");
    button.type = "button";
    button.className = "recording-row";
    button.setAttribute("aria-pressed", "false");
    button.setAttribute("aria-expanded", "false");
    const icon = document.createElement("span");
    icon.className = "recording-icon";
    icon.innerHTML = this._layout.icon(listId === "timers" ? "timers" : "autotimer");
    icon.setAttribute("aria-hidden", "true");
    const summary = document.createElement("span");
    summary.className = "recording-summary";
    const heading = document.createElement("strong");
    heading.textContent = title;
    const metadata = document.createElement("span");
    metadata.className = "recording-meta";
    metadata.textContent = details.filter(Boolean).join(" · ");
    summary.append(heading, metadata);
    const badge = document.createElement("span");
    badge.className = "collection-status-badge";
    badge.title = [status.label, status.note].filter(Boolean).join(" · ");
    const statusIcon = document.createElement("span");
    statusIcon.className = "collection-status-icon";
    statusIcon.setAttribute("aria-hidden", "true");
    statusIcon.innerHTML = this._layout.icon(
      status.state === "active" ? "statusActive" : status.state === "disabled" ? "statusDisabled" : "statusUnknown",
    );
    const statusLabel = document.createElement("span");
    statusLabel.className = "collection-status-label";
    statusLabel.textContent = status.label;
    badge.append(statusIcon, statusLabel);
    if (status.note) {
      const note = document.createElement("span");
      note.className = "collection-status-note";
      note.textContent = `. ${status.note}`;
      badge.append(note);
    }
    badge.setAttribute("data-state", status.state);
    button.append(icon, summary, badge);
    const panel = document.createElement("div");
    panel.className = "recording-detail collection-detail";
    panel.id = `${listId}-item-${state.rows.length}`;
    panel.hidden = true;
    button.setAttribute("aria-controls", panel.id);
    const panelHeading = document.createElement("h3");
    panelHeading.textContent = this._t(listId === "timers" ? "timerDetails" : "autoDetails");
    const panelTitle = document.createElement("strong");
    panelTitle.className = "recording-detail-title";
    panelTitle.textContent = title;
    const body = document.createElement("div");
    body.className = "item-body";
    panel.append(panelHeading, panelTitle);
    if (listId === "timers") {
      const panelMetadata = document.createElement("p");
      panelMetadata.className = "notice";
      panelMetadata.textContent = metadata.textContent;
      panel.append(panelMetadata);
    }
    panel.append(body);
    item._detailsBody = body;
    item._selectionBody = body;
    const row = { item, button, panel };
    state.rows.push(row);
    button.addEventListener("click", () => this._selectCollectionItem(listId, row));
    item.append(button, panel);
    this._node(listId).append(item);
    this._node(`${listId}-detail`).hidden = this.clientWidth < 850;
    return item;
  }

  /** Add a single collapsed container for secondary metadata and controls. */
  _itemDetails(item, summaryKey = "detailsActions") {
    if (!item._detailsBody) {
      const details = document.createElement("details");
      const summary = document.createElement("summary");
      summary.textContent = this._t(summaryKey);
      const body = document.createElement("div");
      body.className = "item-body";
      details.append(summary, body);
      item.append(details);
      item._detailsBody = body;
    }
    return item._detailsBody;
  }

  /** Create the header action group only when a status or action needs it. */
  _itemHeaderActions(item) {
    if (!item._headerActions) {
      item._headerActions = document.createElement("div");
      item._headerActions.className = "item-header-actions";
      if (item._selectionBody) item._selectionBody.append(item._headerActions);
      else {
        item.className += " has-header-actions";
        item.append(item._headerActions);
      }
    }
    return item._headerActions;
  }

  /** Render aligned metadata and an optional state badge using text-only receiver data. */
  _appendItem(listId, title, details, status, headerStatus = false) {
    if (listId === "timers" || listId === "auto-rules") {
      return this._appendCollectionItem(listId, title, details, status);
    }
    const item = document.createElement("li");
    item.className = "item-row";
    const heading = document.createElement("strong");
    heading.textContent = title;
    item.append(heading);
    const metadata = document.createElement("div");
    metadata.className = "item-metadata";
    for (const detail of details.filter(Boolean)) {
      const line = document.createElement("span");
      line.textContent = detail;
      metadata.append(line);
    }
    if (metadata.children.length) item.append(metadata);
    if (status) {
      const badge = document.createElement("span");
      badge.className = "status-badge";
      badge.textContent = status.label;
      badge.setAttribute("data-state", status.state);
      (headerStatus ? this._itemHeaderActions(item) : item).append(badge);
    }
    this._node(listId).append(item);
    return item;
  }

  /** Display Unix seconds in the configured Home Assistant time zone. */
  _formatDate(timestamp) {
    return this._dateFormatter("date").format(new Date(timestamp * 1000));
  }

  /** Reuse formatters until the Home Assistant language or time zone changes. */
  _dateFormatter(kind) {
    const language = (this._hass.language || "en").replaceAll("_", "-");
    const timeZone = this._hass.config.time_zone;
    if (!this._dateFormatters || this._dateFormatters.language !== language || this._dateFormatters.timeZone !== timeZone) {
      this._dateFormatters = { language, timeZone };
    }
    if (!this._dateFormatters[kind]) {
      this._dateFormatters[kind] = kind === "date"
        ? new Intl.DateTimeFormat(language, { dateStyle: "short", timeStyle: "short", timeZone })
        : kind === "programDay"
          ? new Intl.DateTimeFormat(language, { weekday: "short", day: "2-digit", month: "2-digit", timeZone })
        : new Intl.DateTimeFormat(kind === "input" ? "en-CA" : "en-GB", {
          timeZone,
          ...(kind === "tick" ? {} : { year: "numeric", month: "2-digit", day: "2-digit" }),
          hour: "2-digit", minute: "2-digit", hourCycle: "h23",
        });
    }
    return this._dateFormatters[kind];
  }

  /** Format an EPG interval using local calendar dates and 24-hour times. */
  _formatEventInterval(begin, end) {
    const formatter = this._dateFormatter("interval");
    const first = Object.fromEntries(formatter.formatToParts(new Date(begin * 1000)).map((part) => [part.type, part.value]));
    const last = Object.fromEntries(formatter.formatToParts(new Date(end * 1000)).map((part) => [part.type, part.value]));
    const firstDate = `${first.day}.${first.month}.${first.year.slice(-2)}`;
    const lastDate = `${last.day}.${last.month}.${last.year.slice(-2)}`;
    const firstTime = `${first.hour}:${first.minute}`;
    const lastTime = `${last.hour}:${last.minute}`;
    return first.year === last.year && first.month === last.month && first.day === last.day
      ? `${firstDate}: ${firstTime} - ${lastTime}`
      : `${firstDate} ${firstTime} - ${lastDate} ${lastTime}`;
  }

  /** Use a compact local date and retain the end date when a program crosses midnight. */
  _formatProgramDetailInterval(begin, end) {
    const first = new Date(begin * 1000);
    const last = new Date(end * 1000);
    const day = this._dateFormatter("programDay");
    const clock = this._dateFormatter("tick");
    const dateKey = (date) => this._dateFormatter("input").formatToParts(date)
      .filter((part) => ["year", "month", "day"].includes(part.type)).map((part) => part.value).join("-");
    const endDay = dateKey(first) === dateKey(last) ? "" : `${day.format(last)} · `;
    return `${day.format(first)} · ${clock.format(first)} – ${endDay}${clock.format(last)}`;
  }
}

customElements.define("vuplus-manager-card-editor", VuPlusManagerCardEditor);
customElements.define("vuplus-manager-card", VuPlusManagerCard);

window.customCards = window.customCards || [];
window.customCards.push({
  type: "vuplus-manager-card",
  name: "Vu+ Manager",
  description: "EPG, timers, recordings and AutoTimer",
  preview: false,
});
