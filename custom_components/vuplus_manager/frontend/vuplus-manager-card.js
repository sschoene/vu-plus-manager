import { de } from "./translations/de.js";
import { AutoTimerPanel } from "./autotimer-panel.js";
import { CardLayout } from "./card-layout.js";
import { ProgramTimeline } from "./program-timeline.js";

const english = {
  navigation: "Manager sections",
  epgMode: "EPG view",
  close: "Close",
  detailsActions: "Details and actions",
  featureLimits: "Supported actions and limitations",
  ruleCreate: "New disabled rule",
  missingEntry: "Provide the config entry ID as entry_id.",
  editorEntry: "Vu+ Manager integration",
  editorChoose: "Select an integration",
  editorLoading: "Loading integrations…",
  editorEmpty: "No Vu+ Manager integration found. Set it up first.",
  editorError: "Could not load Vu+ Manager integrations.",
  editorMissing: "Current integration is unavailable",
  editorRetry: "Retry",
  loadingStatus: "Loading connection status…",
  refresh: "Refresh",
  epgSearch: "EPG search",
  searchPlaceholder: "Search for a program",
  search: "Search",
  noSearch: "No search performed yet.",
  epgBrowse: "Current Program",
  browseKind: "Service type",
  browseTv: "TV",
  browseRadio: "Radio (not verified)",
  browseBouquet: "Bouquet",
  browseService: "Channel",
  browseAllServices: "All channels",
  browseFilter: "Filter loaded programs",
  browseWindow: "Days from now",
  browseHours: "Additional hours from now",
  browseNow: "Now",
  browseDays: "In {count} days",
  browseDay: "In 1 day",
  browseExtraHours: "+{count} hours",
  browseLoad: "Load programs",
  browseChoose: "Select a bouquet and load programs.",
  browseLoading: "Loading programs…",
  bouquetsLoading: "Loading bouquets…",
  noBouquets: "No bouquets found.",
  bouquetsError: "Could not load bouquets.",
  browseError: "Could not load the bouquet EPG.",
  timelineLabel: "Program timeline",
  programCurrent: "Current",
  programNext: "Next",
  programCandidate: "Next observed program; EPG may be incomplete.",
  programIncomplete: "Program data unavailable or incomplete.",
  programAmbiguous: "Program data is ambiguous.",
  programBounded: "Limited EPG window; additional programs may be missing.",
  recordings: "Recordings",
  recordingFolder: "Recording folder",
  recordingDefault: "Default folder (snapshot)",
  recordingQuery: "Search recordings",
  recordingService: "Recording channel",
  recordingAllServices: "All channels",
  recordingSort: "Sort recordings",
  recordingNewest: "Newest first",
  recordingOldest: "Oldest first",
  recordingTitle: "Title",
  recordingFoldersError: "Folder navigation unavailable; the default recording snapshot is still available.",
  recordingHelp: "Deletion follows the receiver's trash setting and may be permanent. Only verified TS recordings offer actions. Running recurring recordings and uncertain identities must be managed on the receiver.",
  recordingDelete: "Delete recording",
  recordingStopDelete: "Stop and delete",
  recordingConfirmDelete: "Delete recording “{title}” ({service}, {date}) and its receiver-managed companion files? This may be permanent.",
  recordingConfirmStop: "Stop the running recording “{title}” ({service}, {date}), remove its one-time timer and delete the recording and receiver-managed companion files? This may be permanent.",
  recordingActionBusy: "Updating recording…",
  recordingActionDone: "Recording deleted and absence verified.",
  recordingActionFailed: "Recording operation failed. Refresh and check the receiver.",
  recordingActionUncertain: "The result is uncertain. Check the receiver; recording writes are blocked until integration reload.",
  recordingStopUncertain: "Stopping could not be verified. No recording deletion was attempted. Check the receiver; recording writes are blocked until integration reload.",
  recordingPartialFailure: "The recording was stopped, but deletion failed or is unverified. Check the receiver; recording writes are blocked until integration reload.",
  autoHelp: "Enabled rules may automatically create future recording timers. Only disabled rules can be created, renamed, have their match text changed, or be deleted here. Other criteria are preserved; activation and automatic scanning are unavailable.",
  autoName: "Rule name (ASCII)",
  autoMatch: "Match text (ASCII)",
  autoCreate: "Create disabled rule",
  autoLoading: "Loading AutoTimer rules…",
  autoUnavailable: "AutoTimer API is unavailable or returned invalid data.",
  autoCount: "{count} rules",
  autoEnabled: "Enabled (automatic recordings)",
  autoDisabled: "Disabled",
  autoServices: "Channels / bouquets",
  autoOtherSettings: "Additional settings exist; manage them on the receiver.",
  autoSave: "Save disabled rule",
  autoConfirm: "{action} disabled rule “{title}”?",
  autoActioncreate: "Create",
  autoActionedit: "Edit",
  autoActiondelete: "Delete",
  autoDone: "Disabled rule updated and verified.",
  autoFailed: "Could not update the rule. Refresh and check the receiver.",
  autoUncertain: "Rule state is uncertain. Check the receiver before retrying. Further rule writes are blocked until integration reload.",
  loadingRecordings: "Loading recordings…",
  previous: "Previous",
  next: "Next",
  timers: "Timers",
  loadingTimers: "Loading timers…",
  timersCount: "{count} timers",
  noTimers: "No timers found.",
  timersError: "Could not load timers.",
  timerEnabled: "Timer enabled",
  repeatNone: "No repeat",
  repeatDays: "Repeats on: {days}",
  weekdayMonday: "Monday",
  weekdayTuesday: "Tuesday",
  weekdayWednesday: "Wednesday",
  weekdayThursday: "Thursday",
  weekdayFriday: "Friday",
  weekdaySaturday: "Saturday",
  weekdaySunday: "Sunday",
  repeatUnknown: "Repeat information not verified",
  unavailable: "With the respective options enabled, eligible idle default-profile timers can be renamed or rescheduled. Some verified repeating or disabled VPS timers can be renamed or shifted one minute later. Other timer edits and automatic rule activation are unavailable.",
  manualTimer: "Create manual timer",
  manualHelp: "Select a TV bouquet and channel. Times use the Home Assistant time zone. The timer is created disabled.",
  manualRepeat: "Repeat on weekdays (optional)",
  manualRepeatHelp: "The start date must be a selected weekday. Home Assistant and the receiver must use the same time zone. Recurring creation is blocked if another timer exists on this channel. Check the receiver before enabling.",
  confirmManualRepeat: "Create disabled timer “{title}” repeating on {days}?",
  manualBouquet: "Timer bouquet",
  manualService: "Timer channel",
  manualSelectService: "Select a channel",
  manualServicesLoading: "Loading channels…",
  manualServicesError: "Could not load channels.",
  manualNoServices: "No channels found in this bouquet.",
  manualName: "Timer name",
  manualBegin: "Start",
  manualEnd: "End",
  manualChooseService: "Select a bouquet and channel first.",
  confirmManual: "Create disabled timer “{title}”?",
  timerManageEnable: "Enable",
  timerManageDisable: "Disable",
  timerManageDelete: "Delete",
  timerRename: "Rename",
  timerRenameName: "New timer name (printable ASCII and ÄÖÜäöüß)",
  timerRenameNameAscii: "New timer name (printable ASCII only)",
  timerRenameInvalid: "Enter a different name using printable ASCII or ÄÖÜäöüß (up to 200).",
  timerRenameInvalidAscii: "Enter a different name using printable ASCII only (up to 200).",
  confirmRename: "Rename timer “{old}” to “{name}”?",
  timerReschedule: "Change times",
  timerShiftMinute: "Shift one minute later",
  timerRescheduleInvalid: "Enter a start and end time.",
  confirmReschedule: "Change the times for timer “{title}” to {begin} – {end}?",
  confirmManage: "{action} timer “{title}”?",
  timerActionBusy: "Updating timer…",
  timerActionDone: "Timer updated and verified.",
  timerActionError: "Timer operation failed.",
  offline: "Receiver unavailable; data may be stale.",
  connected: "Receiver connected.",
  lastUpdated: "Last updated",
  statusError: "Could not load connection status.",
  enterQuery: "Enter a search term.",
  searching: "Searching…",
  staleTimers: "Timer data is stale.",
  noEvents: "No programs found.",
  noMatchingEvents: "No programs match this filter.",
  eventDetails: "Details",
  timerActive: "Timer active",
  timerDisabled: "Timer disabled",
  timerNone: "No timer",
  timerCreateCompact: "No timer · Create",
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
    this._selectedBrowseBouquet = "";
    this._selectedBrowseService = "";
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
      const browseFilter = this._node("browse-filter").value;
      const browseWindow = this._node("browse-window").value;
      const browseHours = this._node("browse-hours").value;
      this._selectedBrowseBouquet = this._node("browse-bouquet").value || this._selectedBrowseBouquet;
      if (!this._node("browse-service").disabled) this._selectedBrowseService = this._node("browse-service").value;
      this._selectedManualBouquet = this._node("manual-bouquet").value || this._selectedManualBouquet;
      const offset = this._offset;
      const timerOffset = this._timerOffset;
      const recordingState = ["recording-query", "recording-sort", "recording-service", "recording-folder"].map((id) => [id, this._node(id).value]);
      const folderOptions = [...this._node("recording-folder").children].slice(1);
      const serviceOptions = [...this._node("recording-service").children];
      this._renderShell();
      this._node("query").value = query;
      this._node("browse-filter").value = browseFilter;
      this._node("browse-window").value = browseWindow;
      this._node("browse-hours").value = browseHours;
      this._node("recording-folder").append(...folderOptions);
      if (serviceOptions.length) serviceOptions[0].textContent = this._t("recordingAllServices");
      this._node("recording-service").append(...serviceOptions);
      for (const [id, value] of recordingState) this._node(id).value = value;
      if (this._loaded) {
        this._requestId += 1;
        this._loadStatus();
        this._loadRecordings(offset);
        this._loadTimers(timerOffset);
        this._loadBouquets();
        this._loadRecordingFolders();
        this._autoTimer.load();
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

  /** Fill the containing section, including wide sections, and grow with content. */
  getGridOptions() {
    return { columns: "full", rows: "auto" };
  }

  /** Build the fixed layout; receiver data is inserted only as text. */
  _renderShell() {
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
            <label>${this._t("browseKind")}<select id="browse-kind" aria-label="${this._t("browseKind")}">
              <option value="tv">${this._t("browseTv")}</option>
              <option value="radio" disabled>${this._t("browseRadio")}</option>
            </select></label>
            <label>${this._t("browseBouquet")}<select id="browse-bouquet" aria-label="${this._t("browseBouquet")}" disabled></select></label>
            <label>${this._t("browseWindow")}<select id="browse-window" aria-label="${this._t("browseWindow")}">
              <option value="0">${this._t("browseNow")}</option>
              <option value="1">${this._t("browseDay")}</option>
              ${Array.from({ length: 5 }, (_, i) => `<option value="${i + 2}">${this._t("browseDays").replace("{count}", i + 2)}</option>`).join("")}
            </select></label>
            <label>${this._t("browseHours")}<select id="browse-hours" aria-label="${this._t("browseHours")}">
              ${Array.from({ length: 12 }, (_, i) => `<option value="${i * 2}">${this._t("browseExtraHours").replace("{count}", i * 2)}</option>`).join("")}
            </select></label>
            <button type="submit" id="browse-submit" disabled>${this._t("browseLoad")}</button>
          </form>
          <div class="filters">
          <label>${this._t("browseService")}<select id="browse-service" aria-label="${this._t("browseService")}" disabled></select></label>
          <label>${this._t("browseFilter")}<input id="browse-filter" type="search" aria-label="${this._t("browseFilter")}" placeholder="${this._t("browseFilter")}" maxlength="200" disabled></label>
          </div>
          <p class="notice" id="browse-message" role="status">${this._t("browseChoose")}</p>
          <div class="timeline-scroll" role="region" aria-label="${this._t("timelineLabel")}" tabindex="0">
            <div class="timeline-header"><span class="timeline-label">${this._t("browseService")}</span><div id="browse-axis" class="timeline-axis"></div></div>
            <ul id="browse-events"></ul>
          </div>
          </section>
          </section>
          <section id="panel-recordings" role="tabpanel" aria-labelledby="tab-recordings" tabindex="0" hidden>
          <div class="section-heading"><h2>${this._t("recordings")}</h2></div>
          <form id="recordings-form">
            <label>${this._t("recordingFolder")}<select id="recording-folder" aria-label="${this._t("recordingFolder")}"></select></label>
            <label>${this._t("recordingQuery")}<input id="recording-query" type="search" aria-label="${this._t("recordingQuery")}" placeholder="${this._t("recordingQuery")}" maxlength="200"></label>
            <label>${this._t("recordingService")}<select id="recording-service" aria-label="${this._t("recordingService")}"></select></label>
            <label>${this._t("recordingSort")}<select id="recording-sort" aria-label="${this._t("recordingSort")}">
              <option value="date_desc">${this._t("recordingNewest")}</option>
              <option value="date_asc">${this._t("recordingOldest")}</option>
              <option value="title">${this._t("recordingTitle")}</option>
            </select></label>
            <button type="submit">${this._t("search")}</button>
          </form>
          <p class="notice" id="recording-folders-message" role="status"></p>
          <p class="notice collection-status" id="recordings-message" role="status">${this._t("loadingRecordings")}</p>
          <details class="help"><summary>${this._t("featureLimits")}</summary><p class="notice">${this._t("recordingHelp")}</p></details>
          <p class="notice" id="recording-action-message" role="status"></p>
          <ul id="recordings"></ul>
          <div class="pages">
            <button type="button" id="previous" disabled>${this._t("previous")}</button>
            <button type="button" id="next" disabled>${this._t("next")}</button>
          </div>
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
          <ul id="timers"></ul>
          <div class="pages">
            <button type="button" id="timers-previous" disabled>${this._t("previous")}</button>
            <button type="button" id="timers-next" disabled>${this._t("next")}</button>
          </div>
          <details class="help"><summary>${this._t("featureLimits")}</summary><p class="notice">${this._t("unavailable")}</p></details>
          </section>
          <section id="panel-autotimer" role="tabpanel" aria-labelledby="tab-autotimer" tabindex="0" hidden>
          ${this._autoTimer.template()}
          </section>
        </div>
      </ha-card>`;
    this._layout.bind();
    this._node("action-notice").textContent = this._actionNotice || "";
    this._offset = 0;
    this._timerOffset = 0;
    this._browseLoaded = false;
    this._browsePrograms = [];
    this._node("recording-sort").value = "date_desc";
    this._node("recording-folder").value = "";
    this._node("recording-service").value = "";
    const defaultFolder = document.createElement("option");
    defaultFolder.value = "";
    defaultFolder.textContent = this._t("recordingDefault");
    this._node("recording-folder").replaceChildren(defaultFolder);
    this._node("recordings-form").addEventListener("submit", (event) => {
      event.preventDefault();
      this._loadRecordings(0);
    });
    this._node("recording-folder").addEventListener("change", () => {
      this._node("recording-service").value = "";
      this._loadRecordings(0);
      this._loadRecordingFolders();
    });
    this._node("recording-service").addEventListener("change", () => this._loadRecordings(0));
    this._node("recording-sort").addEventListener("change", () => this._loadRecordings(0));
    this._autoTimer.bind();
    this._node("browse-kind").value = "tv";
    this._node("browse-window").value = "0";
    this._node("browse-hours").value = "0";
    this._node("browse-kind").addEventListener("change", () => this._loadBouquets());
    this._node("browse-bouquet").addEventListener("change", () => {
      this._selectedBrowseBouquet = this._node("browse-bouquet").value;
      this._selectedBrowseService = "";
      this._clearBrowse();
      this._browse();
    });
    this._node("browse-window").addEventListener("change", () => this._clearBrowse());
    this._node("browse-hours").addEventListener("change", () => this._clearBrowse());
    this._node("browse-service").addEventListener("change", () => {
      this._selectedBrowseService = this._node("browse-service").value;
      this._renderBrowseEvents();
    });
    this._node("browse-filter").addEventListener("input", () => this._renderBrowseEvents());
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
    this._node("refresh").addEventListener("click", () => this._refresh());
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
  _refresh() {
    this._requestId += 1;
    this._loadStatus();
    this._loadRecordings(0);
    this._loadTimers(0);
    this._loadBouquets();
    this._loadRecordingFolders();
    this._autoTimer.load();
    if (this._node("query").value.trim()) this._search();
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
      this._node("status").setAttribute("data-loading", "false");
      this._node("status").textContent = this._t("statusError");
      this._node("status").setAttribute("data-stale", "true");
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
      for (const event of result.events) {
        this._appendEvent("events", event, result.timer_create_available && !result.timers_stale, query, result.timers_stale);
      }
    } catch (error) {
      if (requestId !== this._requestId || sequence !== this._searchSequence) return;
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
    if (event.longdesc || event.shortdesc) {
      const details = this._itemDetails(item, "eventDetails");
      const description = document.createElement("p");
      description.textContent = [event.shortdesc, event.longdesc !== event.shortdesc ? event.longdesc : ""].filter(Boolean).join("\n\n");
      details.append(description);
    }
    item.append(this._timerControl(event, available, query, stale));
  }

  /** Combine timer status and eligible creation in one compact control. */
  _timerControl(event, available, query, stale) {
    const labels = { active: this._t("timerActive"), disabled: this._t("timerDisabled"), none: this._t("timerNone"), unknown: this._t("timerUnknown") };
    const uncertain = this._uncertainEpgTimers.has(this._epgTimerKey(event));
    const state = !stale && !uncertain && Object.hasOwn(labels, event.timer_status) ? event.timer_status : "unknown";
    const eligible = available && state === "none" && query.trim() && query.trim().length <= 200;
    const control = document.createElement(eligible ? "button" : "span");
    control.className = "timer-control status-badge";
    control.setAttribute("data-state", state);
    if (eligible) {
      control.type = "button";
      control.textContent = this._t("timerCreateCompact");
      control.setAttribute("aria-label", `${this._t("createTimer")}: ${event.title}`);
      control.disabled = this._timerBusy;
      control.addEventListener("click", () => this._createTimer(event, query));
    } else {
      control.textContent = labels[state];
      if (uncertain) control.title = this._t("timerUncertain");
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
    this._browseSequence = (this._browseSequence || 0) + 1;
    this._browseLoaded = false;
    this._browsePrograms = [];
    this._node("browse-axis").replaceChildren();
    this._node("browse-events").replaceChildren();
    this._node("browse-service").replaceChildren();
    this._node("browse-service").disabled = true;
    this._node("browse-filter").disabled = true;
    this._node("browse-message").textContent = this._t("browseChoose");
  }

  /** Load available bouquets for the chosen television or radio kind. */
  async _loadBouquets() {
    const previousBouquet = this._node("browse-bouquet").value || this._selectedBrowseBouquet;
    const previousManualBouquet = this._node("manual-bouquet").value || this._selectedManualBouquet;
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
      const result = await this._hass.callWS({
        type: "vuplus_manager/epg/bouquets",
        entry_id: this._config.entry_id,
        kind: this._node("browse-kind").value,
      });
      if (requestId !== this._requestId || sequence !== this._bouquetSequence) return;
      for (const bouquet of result.bouquets) {
        const option = document.createElement("option");
        option.value = bouquet.ref;
        option.textContent = bouquet.name;
        select.append(option);
        const manualOption = document.createElement("option");
        manualOption.value = bouquet.ref;
        manualOption.textContent = bouquet.name;
        manual.append(manualOption);
      }
      if (result.bouquets.length) {
        select.value = result.bouquets.some((bouquet) => bouquet.ref === previousBouquet) ? previousBouquet : result.bouquets[0].ref;
        manual.value = result.bouquets.some((bouquet) => bouquet.ref === previousManualBouquet) ? previousManualBouquet : result.bouquets[0].ref;
        this._selectedBrowseBouquet = select.value;
        this._selectedManualBouquet = manual.value;
      }
      select.disabled = !result.bouquets.length;
      manual.disabled = !result.bouquets.length;
      this._node("browse-submit").disabled = !result.bouquets.length;
      this._node("browse-message").textContent = result.bouquets.length ? this._t("browseChoose") : this._t("noBouquets");
      if (result.bouquets.length) {
        this._loadManualServices();
        this._browse();
      }
      else this._node("manual-services-message").textContent = this._t("noBouquets");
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

  /** Load bounded current and next program observations for the selected bouquet. */
  async _browse() {
    const bouquet = this._node("browse-bouquet").value;
    if (!bouquet) return;
    const requestId = this._requestId;
    const sequence = this._browseSequence = (this._browseSequence || 0) + 1;
    const selectedService = this._node("browse-service").value || this._selectedBrowseService;
    this._browseLoaded = false;
    this._node("browse-service").disabled = true;
    this._node("browse-filter").disabled = true;
    this._node("browse-message").textContent = this._t("browseLoading");
    this._node("browse-axis").replaceChildren();
    this._node("browse-events").replaceChildren();
    try {
      const result = await this._hass.callWS({
        type: "vuplus_manager/epg/current",
        entry_id: this._config.entry_id,
        kind: this._node("browse-kind").value,
        bouquet,
        day_offset: Number(this._node("browse-window").value),
        hour_offset: Number(this._node("browse-hours").value),
      });
      if (requestId !== this._requestId || sequence !== this._browseSequence) return;
      if (!Array.isArray(result.programs) || !Number.isFinite(result.start) || !Number.isFinite(result.end) || result.end <= result.start) {
        throw new Error("Invalid current-program response");
      }
      this._browseLoaded = true;
      this._browsePrograms = result.programs;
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
      && (!filter || [row.current, row.next].some((event) =>
        event && [event.title, event.shortdesc, event.longdesc].some((text) => text?.toLowerCase().includes(filter)))));
    this._node("browse-message").textContent = [
      `${this._formatDate(this._browseStart)} – ${this._formatDate(this._browseEnd)}`,
      this._t("programBounded"),
      this._browseTimersStale ? this._t("staleTimers") : "",
      !this._browseTimerAvailable && !this._browseTimersStale ? this._t("timerUnavailable") : "",
      rows.length ? "" : this._t(filter && this._browsePrograms.length ? "noMatchingEvents" : "noEvents"),
    ].filter(Boolean).join(" ");
    this._timeline.render(rows, this._browseStart, this._browseEnd, this._browseTimerAvailable, this._browseTimersStale);
  }

  /** Confirm and create one timer through the authenticated HA API. */
  async _createTimer(event, query) {
    if (this._timerBusy || !window.confirm(this._t("confirmTimer").replace("{title}", event.title))) return;
    this._timerBusy = true;
    const requestId = this._requestId;
    this._node("timer-message").textContent = this._t("timerCreating");
    this._setActionNotice(this._t("timerCreating"));
    for (const button of this.shadowRoot.querySelectorAll("#events button, #browse-events button")) button.disabled = true;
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
      for (const button of this.shadowRoot.querySelectorAll("#events button, #browse-events button")) button.disabled = false;
    }
    if (requestId === this._requestId) this._loadTimers(this._timerOffset);
  }

  /** Load a single page of receiver timer metadata. */
  async _loadTimers(offset) {
    const requestId = this._requestId;
    const sequence = this._timerSequence = (this._timerSequence || 0) + 1;
    this._node("timers-message").textContent = this._t("loadingTimers");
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
        }, true);
        if (result.management_available && !result.stale) {
          for (const action of ["toggle", "delete"]) {
            const token = action === "delete" ? (timer.delete_token || timer.action_token) : timer.action_token;
            if (!token) continue;
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = action === "delete" ? this._t("timerManageDelete")
              : timer.enabled ? this._t("timerManageDisable") : this._t("timerManageEnable");
            button.disabled = this._timerBusy;
            button.addEventListener("click", () => this._manageTimer(action, token, timer.title, button.textContent));
            if (action === "delete") {
              button.className = "danger";
              this._itemHeaderActions(item).append(button);
            } else {
              this._itemDetails(item).append(button);
            }
          }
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
          if (result.reschedule_available && timer.reschedule_allowed !== false && (timer.enabled === true || timer.enabled === false) && timer.begin % 60 === 0 && timer.end % 60 === 0) {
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
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: this._hass.config.time_zone, year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", hourCycle: "h23",
    }).formatToParts(new Date(timestamp * 1000));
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
    this._node("recordings-message").textContent = this._t("loadingRecordings");
    this._node("recordings").replaceChildren();
    this._recordingActionButtons = [];
    this._node("previous").disabled = true;
    this._node("next").disabled = true;
    try {
      const result = await this._hass.callWS({
        type: "vuplus_manager/recordings/list",
        entry_id: this._config.entry_id,
        offset,
        limit: 50,
        query: this._node("recording-query").value.trim(),
        sort: this._node("recording-sort").value,
        ...(this._node("recording-service").value ? { service: this._node("recording-service").value } : {}),
        ...(this._node("recording-folder").value ? { folder_id: this._node("recording-folder").value } : {}),
      });
      if (requestId !== this._requestId || sequence !== this._recordingSequence) return;
      this._offset = offset;
      const service = this._node("recording-service");
      const selectedService = service.value;
      const allServices = document.createElement("option");
      allServices.value = "";
      allServices.textContent = this._t("recordingAllServices");
      service.replaceChildren(allServices);
      for (const name of result.services || []) {
        const option = document.createElement("option");
        option.value = name;
        option.textContent = name;
        service.append(option);
      }
      service.value = (result.services || []).includes(selectedService) ? selectedService : "";
      this._node("recordings-message").textContent = result.stale
        ? this._t("staleRecordings")
        : result.total ? this._t("recordingsCount").replace("{count}", String(result.total)) : this._t("noRecordings");
      if (result.actions_uncertain) {
        this._node("recording-action-message").textContent = this._t("recordingActionUncertain");
      }
      for (const recording of result.recordings) {
        const item = this._appendItem("recordings", recording.title || this._t("noTitle"), [
          recording.service || this._t("unknownService"),
          recording.recording_time === null ? this._t("unknownDate") : this._formatDate(recording.recording_time),
          recording.length || "",
        ]);
        if (recording.description) {
          const description = document.createElement("p");
          description.textContent = recording.description;
          this._itemDetails(item).append(description);
        }
        if (!result.stale && recording.action_token && ["delete", "stop_delete"].includes(recording.action)) {
          const button = document.createElement("button");
          button.type = "button";
          button.textContent = this._t(recording.action === "delete" ? "recordingDelete" : "recordingStopDelete");
          button.disabled = Boolean(this._recordingActionBusy);
          button.className = "danger";
          const folderId = this._node("recording-folder").value;
          button.addEventListener("click", () => this._manageRecording(recording, folderId));
          this._recordingActionButtons.push(button);
          this._itemHeaderActions(item).append(button);
        }
      }
      this._node("previous").disabled = offset === 0;
      this._node("next").disabled = offset + result.recordings.length >= result.total;
    } catch (error) {
      if (requestId !== this._requestId || sequence !== this._recordingSequence) return;
      this._node("recordings-message").textContent = this._t("recordingsError");
      console.error("Could not load recordings", error);
    }
  }

  /** Confirm the destructive action and preserve explicit partial-failure feedback. */
  async _manageRecording(recording, folderId) {
    if (this._recordingActionBusy) return;
    const confirmation = this._t(recording.action === "delete" ? "recordingConfirmDelete" : "recordingConfirmStop")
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
        action: recording.action, token: recording.action_token, confirm: true,
        ...(folderId ? { folder_id: folderId } : {}),
      });
      message = this._t("recordingActionDone");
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
      item.className += " has-header-actions";
      item.append(item._headerActions);
    }
    return item._headerActions;
  }

  /** Render aligned metadata and an optional state badge using text-only receiver data. */
  _appendItem(listId, title, details, status, headerStatus = false) {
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
    return new Intl.DateTimeFormat((this._hass.language || "en").replaceAll("_", "-"), {
      dateStyle: "short",
      timeStyle: "short",
      timeZone: this._hass.config.time_zone,
    }).format(new Date(timestamp * 1000));
  }

  /** Format an EPG interval using local calendar dates and 24-hour times. */
  _formatEventInterval(begin, end) {
    const formatter = new Intl.DateTimeFormat("en-GB", {
      timeZone: this._hass.config.time_zone,
      year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", hourCycle: "h23",
    });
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
}

class VuPlusManagerCardEditor extends HTMLElement {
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
      retry.addEventListener("click", () => this._loadEntries());
      children.push(retry);
    }
    this.shadowRoot.replaceChildren(...children);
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
