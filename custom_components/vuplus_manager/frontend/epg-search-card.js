import { de } from "./translations/de.js";
import { english } from "./translations/en.js";
import { MovieInfo } from "./movie-info.js";
import { buttonIconStyles } from "./card-layout.js";

const text = (hass, key) => (hass?.language?.toLowerCase().startsWith("de") ? de : english)[key];
const serviceKey = (ref) => ref.replace(/:+$/, "");

function node(tag, value, className) {
  const element = document.createElement(tag);
  if (value !== undefined) element.textContent = value;
  if (className) element.className = className;
  return element;
}

/** Combine receiver descriptions without repeating the title or duplicated text. */
function eventDescription(event) {
  const normalize = (value) => (value || "").replace(/\r\n?/g, "\n").trim();
  let short = normalize(event.shortdesc);
  let long = normalize(event.longdesc);
  const title = normalize(event.title);
  if (short === title) short = "";
  if (long === title) long = "";
  if (!short || !long) return short || long;
  if (long === short || long.startsWith(`${short}\n`) || long.startsWith(`${short} `)) return long;
  return `${short}\n\n${long}`;
}

/** Require complete timer details before offering a destructive action. */
export function hasDeleteDetails(event) {
  const details = event.timer_delete_details;
  return typeof event.timer_delete_token === "string" && /^[0-9a-f]{64}$/.test(event.timer_delete_token)
    && details && typeof details.name === "string" && details.name.trim()
    && Number.isSafeInteger(details.begin) && Number.isSafeInteger(details.end) && details.end > details.begin
    && Number.isFinite(new Date(details.begin * 1000).getTime())
    && Number.isFinite(new Date(details.end * 1000).getTime());
}

class VuPlusSearchCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._entries = null;
    this._bouquets = [];
    this._services = [];
    this._sequence = 0;
  }

  setConfig(config) {
    const changed = this._config.entry_id !== config.entry_id || this._config.bouquet !== config.bouquet;
    this._config = { ...config };
    if (changed && this._hass) this._loadOptions();
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    const languageChanged = this._hass?.language !== hass.language;
    this._hass = hass;
    if (first) this._loadOptions();
    else if (languageChanged) this._render();
  }

  _change(changes) {
    this._config = { ...this._config, ...changes };
    this.dispatchEvent(new CustomEvent("config-changed", {
      detail: { config: this._config }, bubbles: true, composed: true,
    }));
    this._render();
  }

  async _loadOptions() {
    const sequence = ++this._sequence;
    this._loading = true;
    this._error = "";
    this._bouquets = [];
    this._services = [];
    this._render();
    try {
      const entries = await this._hass.callWS({ type: "config_entries/get", domain: "vuplus_manager" });
      if (!Array.isArray(entries)) throw new Error("Invalid integration list");
      if (sequence !== this._sequence) return;
      this._entries = entries.filter((entry) => typeof entry.entry_id === "string" && entry.entry_id.trim());
      if (!this._config.entry_id && this._entries.length === 1) {
        this._change({ entry_id: this._entries[0].entry_id });
      }
      const entryId = this._config.entry_id;
      if (entryId) {
        const bouquets = await this._hass.callWS({ type: "vuplus_manager/epg/bouquets", entry_id: entryId, kind: "tv" });
        if (!Array.isArray(bouquets.bouquets) || bouquets.bouquets.some((item) =>
          !item || typeof item.ref !== "string" || typeof item.name !== "string")) throw new Error("Invalid bouquet list");
        if (sequence !== this._sequence) return;
        this._bouquets = bouquets.bouquets;
        if (this._config.bouquet && this._bouquets.some((item) => item.ref === this._config.bouquet)) {
          const services = await this._hass.callWS({
            type: "vuplus_manager/epg/services", entry_id: entryId, bouquet: this._config.bouquet,
          });
          if (!Array.isArray(services.services) || services.services.some((item) =>
            !item || typeof item.ref !== "string" || typeof item.name !== "string")) throw new Error("Invalid service list");
          if (sequence !== this._sequence) return;
          this._services = services.services;
        }
      }
    } catch (error) {
      if (sequence !== this._sequence) return;
      console.error("Could not load search card settings", error);
      this._error = text(this._hass, "searchCardSettingsError");
    } finally {
      if (sequence === this._sequence) {
        this._loading = false;
        this._render();
      }
    }
  }

  _select(labelText, value, options, onChange) {
    const label = node("label", labelText);
    const select = node("select");
    for (const [optionValue, optionLabel] of options) {
      const option = node("option", optionLabel);
      option.value = String(optionValue);
      select.append(option);
    }
    select.value = String(value ?? "");
    select.addEventListener("change", () => onChange(select.value));
    label.append(select);
    return label;
  }

  _render() {
    if (!this._hass) return;
    const t = (key) => text(this._hass, key);
    const style = node("style", "label { display: flex; flex-direction: column; gap: 6px; margin: 12px 0; } input, select, button { font: inherit; padding: 8px; color: var(--primary-text-color, #212121); background: var(--card-background-color, #fff); border: 1px solid var(--divider-color, #ddd); border-radius: 4px; } .services { max-height: 220px; overflow: auto; } .service { display: flex; flex-direction: row; align-items: center; margin: 4px 0; }");
    style.textContent += buttonIconStyles();
    const entries = [["", t("editorChoose")], ...(this._entries || []).map((entry) => [entry.entry_id, entry.title || "Vu+ Manager"])];
    if (this._config.entry_id && !entries.some(([id]) => id === this._config.entry_id)) {
      entries.push([this._config.entry_id, t("editorMissing")]);
    }
    const entry = this._select(t("editorEntry"), this._config.entry_id, entries, (value) => {
      this._change({ entry_id: value, bouquet: "", services: null });
      this._loadOptions();
    });
    const query = node("label", t("searchCardQuery"));
    const input = node("input");
    input.type = "text";
    input.maxLength = 200;
    input.disabled = this._loading;
    input.value = this._config.query || "";
    input.addEventListener("change", () => this._change({ query: input.value.trim() }));
    query.append(input);
    const bouquets = [["", t("searchCardChooseBouquet")], ...this._bouquets.map((item) => [item.ref, item.name])];
    if (this._config.bouquet && !bouquets.some(([ref]) => ref === this._config.bouquet)) {
      bouquets.push([this._config.bouquet, t("editorMissing")]);
    }
    const bouquet = this._select(t("browseBouquet"), this._config.bouquet, bouquets, (value) => {
      this._change({ bouquet: value, services: null });
      this._loadOptions();
    });
    const period = node("label", t("searchCardDays"));
    const days = node("input");
    days.type = "number";
    days.min = "1";
    days.max = "365";
    days.value = String(this._config.days || 7);
    days.disabled = this._config.days === 0;
    days.addEventListener("change", () => this._change({ days: days.value.trim() ? Number(days.value) : -1 }));
    period.append(days);
    const allDaysLabel = node("label", undefined, "service");
    const allDays = node("input");
    allDays.type = "checkbox";
    allDays.checked = this._config.days === 0;
    allDays.addEventListener("change", () => this._change({ days: allDays.checked ? 0 : 7 }));
    allDaysLabel.append(allDays, node("span", t("searchCardAllDays")));
    const serviceBox = node("fieldset");
    serviceBox.append(node("legend", t("searchCardServices")));
    const all = this._config.services == null;
    const selected = Array.isArray(this._config.services) ? this._config.services : [];
    const allLabel = node("label", undefined, "service");
    const allInput = node("input");
    allInput.type = "checkbox";
    allInput.checked = all;
    allInput.addEventListener("change", () => this._change({ services: allInput.checked ? null : [] }));
    allLabel.append(allInput, node("span", t("browseAllServices")));
    serviceBox.append(allLabel);
    const list = node("div", undefined, "services");
    for (const service of this._services) {
      const label = node("label", undefined, "service");
      const checkbox = node("input");
      checkbox.type = "checkbox";
      checkbox.checked = all || selected.includes(service.ref);
      checkbox.addEventListener("change", () => {
        const refs = new Set(all ? this._services.map((item) => item.ref) : selected);
        if (checkbox.checked) refs.add(service.ref);
        else refs.delete(service.ref);
        this._change({ services: [...refs] });
      });
      label.append(checkbox, node("span", service.name));
      list.append(label);
    }
    serviceBox.append(list);
    const status = node("p", this._loading ? t("editorLoading") : this._error);
    status.setAttribute("role", "status");
    const children = [style, entry, query, bouquet, period, allDaysLabel, serviceBox, status];
    if (this._error) {
      const retry = node("button", t("editorRetry"));
      retry.setAttribute("data-icon", "refresh");
      retry.type = "button";
      retry.addEventListener("click", () => this._loadOptions());
      children.push(retry);
    }
    this.shadowRoot.replaceChildren(...children);
  }
}

class VuPlusSearchCard extends HTMLElement {
  static getConfigElement() {
    return document.createElement("vuplus-search-card-editor");
  }

  static async getStubConfig(hass) {
    try {
      const entries = await hass.callWS({ type: "config_entries/get", domain: "vuplus_manager" });
      if (!Array.isArray(entries)) throw new Error("Invalid integration list");
      const valid = entries.filter((entry) => typeof entry.entry_id === "string" && entry.entry_id.trim());
      return valid.length === 1 ? { entry_id: valid[0].entry_id, days: 7 } : { days: 7 };
    } catch (error) {
      console.error("Could not load Vu+ Manager integrations for the search card", error);
      return { days: 7 };
    }
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._sequence = 0;
    this._uncertain = new Set();
    this._events = [];
    this._expandedDescriptions = new Set();
    this._descriptions = [];
    this._movieInfos = new Map();
  }

  setConfig(config) {
    this._config = { ...config };
    this._expandedDescriptions.clear();
    this._sequence += 1;
    this._loaded = false;
    this._loading = false;
    this._backgroundLoading = false;
    this._error = "";
    this._notice = "";
    this._events = [];
    this._tmdbEnabled = false;
    for (const { info } of this._movieInfos.values()) info.cancel();
    this._movieInfos.clear();
    this._render();
    this._loadIfReady();
  }

  set hass(hass) {
    const changed = this._hass?.language !== hass.language || this._hass?.config?.time_zone !== hass.config.time_zone;
    if (this._hass?.language !== hass.language) {
      for (const { info } of this._movieInfos.values()) info.cancel();
      this._movieInfos.clear();
    }
    this._hass = hass;
    if (changed) this._render();
    this._loadIfReady();
  }

  connectedCallback() {
    if (this._refreshTimer == null) {
      this._refreshTimer = window.setInterval(() => this._load(true, true), 300000);
    }
    this._loadIfReady();
  }

  disconnectedCallback() {
    for (const { info } of this._movieInfos.values()) info.cancel();
    if (this._refreshTimer != null) {
      window.clearInterval(this._refreshTimer);
      this._refreshTimer = null;
    }
    this._descriptionObserver?.disconnect();
    this._sequence += 1;
    this._loaded = false;
    this._loading = false;
    this._backgroundLoading = false;
  }

  _valid() {
    const config = this._config;
    return typeof config?.entry_id === "string" && config.entry_id.trim()
      && typeof config.bouquet === "string" && config.bouquet.trim()
      && typeof config.query === "string" && config.query.trim() && config.query.trim().length <= 200
      && (config.services == null || (Array.isArray(config.services)
        && config.services.length > 0 && config.services.every((ref) => typeof ref === "string" && ref.trim())))
      && (config.days === undefined || (Number.isInteger(config.days) && config.days >= 0 && config.days <= 365));
  }

  _loadIfReady() {
    if (this._hass && this._valid() && !this._loaded && !this._loading) this._load(false);
  }

  async _load(refresh, background = false) {
    if (!this._hass || !this._valid() || this._loading || (background && this._busy)) return;
    const sequence = ++this._sequence;
    const config = { ...this._config };
    this._loading = true;
    this._backgroundLoading = background;
    if (background) this._syncControls();
    else {
      this._error = "";
      this._render();
    }
    try {
      if (refresh) {
        const result = await this._hass.callWS({ type: "vuplus_manager/refresh", entry_id: config.entry_id });
        if (sequence !== this._sequence) return;
        if (!result.available || result.stale) throw new Error("Receiver snapshot is stale");
      }
      const bouquets = await this._hass.callWS({ type: "vuplus_manager/epg/bouquets", entry_id: config.entry_id, kind: "tv" });
      if (sequence !== this._sequence) return;
      if (!Array.isArray(bouquets.bouquets) || !bouquets.bouquets.some((item) => item.ref === config.bouquet)) {
        throw new Error("Selected TV bouquet is unavailable");
      }
      const [services, result] = await Promise.all([
        this._hass.callWS({ type: "vuplus_manager/epg/services", entry_id: config.entry_id, bouquet: config.bouquet }),
        this._hass.callWS({ type: "vuplus_manager/epg/search", entry_id: config.entry_id, query: config.query.trim() }),
      ]);
      if (sequence !== this._sequence) return;
      if (!Array.isArray(services.services) || !Array.isArray(result.events) || typeof result.timers_stale !== "boolean"
          || services.services.some((item) => typeof item.ref !== "string" || typeof item.name !== "string")
          || result.events.some((event) => !event || typeof event.sref !== "string" || typeof event.title !== "string"
            || (event.shortdesc != null && typeof event.shortdesc !== "string")
            || (event.longdesc != null && typeof event.longdesc !== "string")
            || !Number.isInteger(event.id) || event.id < 0
            || !Number.isFinite(event.begin_timestamp) || !Number.isFinite(event.end_timestamp) || event.end_timestamp <= event.begin_timestamp)) {
        throw new Error("Invalid EPG search response");
      }
      const serviceNames = new Map(services.services.map((service) => [serviceKey(service.ref), service.name]));
      if (serviceNames.size !== services.services.length || serviceNames.has("")) throw new Error("Ambiguous service list");
      const selected = config.services == null ? null : new Set(config.services.map(serviceKey));
      if (selected && [...selected].some((ref) => !serviceNames.has(ref))) throw new Error("Selected service is unavailable");
      const now = Date.now() / 1000;
      const days = config.days ?? 7;
      const end = days ? now + days * 86400 : Infinity;
      const query = config.query.trim().toLocaleLowerCase();
      this._events = result.events.filter((event) => {
        const ref = serviceKey(event.sref);
        return serviceNames.has(ref) && (!selected || selected.has(ref))
          && event.begin_timestamp > now && event.begin_timestamp < end
          && event.title.toLocaleLowerCase().includes(query);
      }).sort((a, b) => a.begin_timestamp - b.begin_timestamp || a.title.localeCompare(b.title));
      const movieKeys = new Set(this._events.map((event) =>
        JSON.stringify([config.entry_id, serviceKey(event.sref), event.id, event.begin_timestamp, event.title])));
      for (const key of this._movieInfos.keys()) {
        if (!movieKeys.has(key) || result.tmdb_enabled !== true) {
          this._movieInfos.get(key).info.cancel();
          this._movieInfos.delete(key);
        }
      }
      this._serviceNames = serviceNames;
      this._tmdbEnabled = result.tmdb_enabled === true;
      this._stale = result.timers_stale;
      this._error = "";
      this._loaded = true;
    } catch (error) {
      if (sequence !== this._sequence) return;
      if (background) this._stale = true;
      else this._events = [];
      this._error = text(this._hass, "searchCardLoadError");
      this._loaded = true;
      console.error("Could not load the search card", error);
    } finally {
      if (sequence === this._sequence) {
        this._loading = false;
        this._backgroundLoading = false;
        if (background) {
          this._syncControls();
          this._renderResults();
        } else this._render();
      }
    }
  }

  async _action(event, action) {
    if (this._busy || this._loading || this._stale || this._uncertain.has(this._key(event))) return;
    const t = (key) => text(this._hass, key);
    if (event.begin_timestamp <= Date.now() / 1000) {
      this._notice = t("searchCardExpired");
      this._render();
      return;
    }
    if (action === "delete" && !hasDeleteDetails(event)) {
      this._notice = t("searchCardDeleteUnavailable");
      this._render();
      return;
    }
    const prompt = action === "create" ? t("searchCardConfirmCreate") : t("searchCardConfirmDelete");
    const format = new Intl.DateTimeFormat((this._hass.language || "en").replaceAll("_", "-"), {
      dateStyle: "short", timeStyle: "short", timeZone: this._hass.config.time_zone,
    });
    const values = {
      title: event.title, service: this._serviceNames.get(serviceKey(event.sref)),
      when: format.format(new Date(event.begin_timestamp * 1000)),
      ...(action === "delete" ? {
        timerName: event.timer_delete_details.name,
        timerBegin: format.format(new Date(event.timer_delete_details.begin * 1000)),
        timerEnd: format.format(new Date(event.timer_delete_details.end * 1000)),
      } : {}),
    };
    if (!window.confirm(prompt.replace(/\{(title|service|when|timerName|timerBegin|timerEnd)\}/g, (_, key) => values[key]))) return;
    const sequence = this._sequence;
    this._busy = true;
    this._notice = "";
    this._render();
    try {
      const request = action === "create" ? {
        type: "vuplus_manager/timer/create", query: this._config.query.trim(), sref: event.sref,
        event_id: event.id, begin_timestamp: event.begin_timestamp, end_timestamp: event.end_timestamp,
      } : {
        type: "vuplus_manager/timer/manage", action: "delete", token: event.timer_delete_token,
        epg_event: { sref: event.sref, id: event.id, begin_timestamp: event.begin_timestamp, end_timestamp: event.end_timestamp },
      };
      const result = await this._hass.callWS({ ...request, entry_id: this._config.entry_id, confirm: true });
      if (result.outcome !== (action === "create" ? "created" : "deleted")) throw new Error("Unconfirmed timer action");
      if (sequence !== this._sequence) return;
      this._notice = action === "create" ? t("timerCreated") : t("searchCardDeleted");
    } catch (error) {
      if (sequence !== this._sequence) return;
      const certain = ["timer_unavailable", "timer_changed", "timer_stale", "timer_check_failed",
        "timer_rejected", "timer_exists", "timer_unknown", "event_changed", "service_not_tv",
        "unauthorized", "invalid_format"].includes(error.code);
      const uncertain = !certain;
      if (uncertain) this._uncertain.add(this._key(event));
      this._notice = uncertain
        ? t("timerUncertain") : `${t("searchCardActionError")} ${error.message || ""}`.trim();
      console.error("Could not update the EPG timer", error);
    } finally {
      this._busy = false;
    }
    if (sequence === this._sequence) await this._load(false);
  }

  _key(event) {
    return JSON.stringify([this._config.entry_id, serviceKey(event.sref), event.id]);
  }

  /** Show the expansion control only when the description contains hidden content. */
  _updateDescriptions() {
    for (const { preview, toggle, multiline, key } of this._descriptions) {
      toggle.hidden = !this._expandedDescriptions.has(key)
        && !multiline && preview.scrollWidth <= preview.clientWidth;
    }
  }

  _syncControls() {
    if (!this._status || !this._refreshButton) return;
    const t = (key) => text(this._hass, key);
    this._refreshButton.disabled = !this._valid() || this._loading || this._busy;
    this._status.textContent = !this._valid() ? t("searchCardConfigure")
      : this._loading && !this._backgroundLoading ? t("browseLoading")
        : this._error || [this._notice, this._stale ? t("staleTimers") : ""].filter(Boolean).join(" ");
    for (const button of this._actionButtons || []) button.disabled = this._busy || this._loading;
  }

  _render() {
    const t = (key) => text(this._hass, key);
    const style = node("style", "ha-card { padding: 16px; } header { display: flex; justify-content: space-between; align-items: center; gap: 8px; } h2 { margin: 0; font-size: 1.2em; } h3 { margin: 16px 0 6px; } ul { list-style: none; margin: 0; padding: 0; } li { display: flex; align-items: center; justify-content: space-between; gap: 12px; border-top: 1px solid var(--divider-color, #ddd); padding: 10px 0; } .details { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; } .meta, .status { color: var(--secondary-text-color, #666); font-size: .9em; } .description-preview { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; } .description-full { white-space: pre-wrap; overflow-wrap: anywhere; } button { font: inherit; padding: 8px; color: var(--primary-text-color, #212121); background: var(--card-background-color, #fff); border: 1px solid var(--divider-color, #ddd); border-radius: 4px; cursor: pointer; } button:disabled { opacity: .5; cursor: default; } button.description-toggle { align-self: flex-start; padding: 0; border: 0; color: var(--primary-color, #03a9f4); } .actions { flex: 0 1 auto; max-width: 45%; text-align: right; display: flex; flex-direction: column; align-items: flex-end; gap: 4px; } [hidden] { display: none !important; }");
    style.textContent += buttonIconStyles();
    const card = node("ha-card");
    const header = node("header");
    header.append(node("h2", t("searchCardTitle")));
    this._refreshButton = node("button", t("refresh"));
    this._refreshButton.setAttribute("data-icon", "refresh");
    this._refreshButton.type = "button";
    this._refreshButton.addEventListener("click", () => this._load(true));
    header.append(this._refreshButton);
    this._status = node("p");
    this._status.className = "status";
    this._status.setAttribute("role", "status");
    this._results = node("div");
    this._credit = node("div");
    card.append(header, this._status, this._results, this._credit);
    this.shadowRoot.replaceChildren(style, card);
    this._renderResults();
    this._syncControls();
  }

  _renderResults() {
    const focused = [...(this._focusTargets || [])].find(([, element]) => element === this.shadowRoot.activeElement)?.[0];
    this._descriptionObserver?.disconnect();
    this._descriptionObserver = null;
    this._descriptions = [];
    this._focusTargets = new Map();
    this._actionButtons = [];
    const t = (key) => text(this._hass, key);
    this._credit.replaceChildren(...(this._tmdbEnabled ? [MovieInfo.credit(t)] : []));
    const results = node("div");
    const visibleEvents = this._events.filter((event) => event.begin_timestamp > Date.now() / 1000);
    if (!this._loading && !this._error && this._loaded && !visibleEvents.length) results.append(node("p", t("noEvents")));
    if (this._hass && visibleEvents.length) {
      const locale = (this._hass.language || "en").replaceAll("_", "-");
      const timeZone = this._hass.config.time_zone;
      const day = new Intl.DateTimeFormat(locale, { timeZone, weekday: "long", year: "numeric", month: "long", day: "numeric" });
      const time = new Intl.DateTimeFormat(locale, { timeZone, hour: "2-digit", minute: "2-digit" });
      let previous = "";
      let list;
      for (const event of visibleEvents) {
        const group = day.format(new Date(event.begin_timestamp * 1000));
        if (group !== previous) {
          results.append(node("h3", group));
          list = node("ul");
          results.append(list);
          previous = group;
        }
        const item = node("li");
        const details = node("div", undefined, "details");
        details.append(node("strong", event.title));
        const service = this._serviceNames.get(serviceKey(event.sref));
        const endDate = new Date(event.end_timestamp * 1000);
        const endTime = time.format(endDate);
        const interval = `${time.format(new Date(event.begin_timestamp * 1000))} – ${endTime}${day.format(endDate) !== group ? ` (${day.format(endDate)})` : ""}`;
        details.append(node("span", `${service} · ${interval}`, "meta"));
        const description = eventDescription(event);
        let movieDetails;
        if (this._tmdbEnabled && event.title) {
          const key = JSON.stringify([this._config.entry_id, serviceKey(event.sref), event.id, event.begin_timestamp, event.title]);
          if (!this._movieInfos.has(key)) {
            const info = new MovieInfo(this._hass, this._config.entry_id, event.title, t);
            const wrapper = node("details");
            wrapper.append(node("summary", t("movieSection")), info.createView());
            wrapper.addEventListener("toggle", () => { if (wrapper.open) info.load(); else info.cancel(); });
            this._movieInfos.set(key, { wrapper, info });
          }
          movieDetails = this._movieInfos.get(key);
        }
        if (description) {
          const key = JSON.stringify([this._config.entry_id, serviceKey(event.sref), event.id, event.begin_timestamp]);
          const preview = node("span", description.split("\n")[0], "description-preview");
          const full = node("span", description, "description-full");
          const toggle = node("button", undefined, "description-toggle");
          toggle.type = "button";
          const update = () => {
            const expanded = this._expandedDescriptions.has(key);
            preview.hidden = expanded;
            full.hidden = !expanded;
            toggle.textContent = t(expanded ? "searchCardShowLess" : "searchCardShowMore");
            toggle.setAttribute("data-icon", expanded ? "collapse" : "expand");
            toggle.setAttribute("aria-expanded", String(expanded));
            toggle.setAttribute("aria-label", `${toggle.textContent}: ${event.title} · ${service} · ${group} · ${interval}`);
            this._updateDescriptions();
          };
          toggle.addEventListener("click", () => {
            if (this._expandedDescriptions.has(key)) this._expandedDescriptions.delete(key);
            else {
              this._expandedDescriptions.add(key);
              if (movieDetails) {
                movieDetails.wrapper.open = true;
                movieDetails.info.load();
              }
            }
            update();
          });
          this._focusTargets.set(`${key}:description`, toggle);
          details.append(preview, full, toggle);
          this._descriptions.push({ preview, toggle, multiline: description.includes("\n"), key, details });
          update();
        }
        if (movieDetails) details.append(movieDetails.wrapper);
        const actions = node("div", undefined, "actions");
        const uncertain = this._uncertain.has(this._key(event));
        const state = this._stale || uncertain ? "unknown" : event.timer_status;
        const labels = { active: "timerActive", disabled: "timerDisabled", none: "timerNone", unknown: "timerUnknown" };
        actions.append(node("span", t(labels[state] || "timerUnknown"), "status"));
        const action = !this._stale && !uncertain && state === "none" && event.timer_create_available === true ? "create"
          : !this._stale && !uncertain && ["active", "disabled"].includes(state)
            && hasDeleteDetails(event) ? "delete" : null;
        if (action) {
          const button = node("button", t(action === "create" ? "searchCardCreate" : "searchCardDelete"));
          button.setAttribute("data-icon", action === "create" ? "timers" : "delete");
          button.type = "button";
          button.disabled = this._busy || this._loading;
          button.setAttribute("aria-label", `${button.textContent}: ${event.title} · ${service} · ${group} · ${interval}`);
          button.addEventListener("click", () => this._action(event, action));
          this._actionButtons.push(button);
          this._focusTargets.set(`${JSON.stringify([this._config.entry_id, serviceKey(event.sref), event.id, event.begin_timestamp])}:${action}`, button);
          actions.append(button);
        } else if (!this._stale && !uncertain && ["active", "disabled"].includes(state)) {
          const hint = node("span", t("searchCardDeleteUnavailable"), "status");
          actions.append(hint);
        } else if (!this._stale && !uncertain && state === "none") {
          actions.append(node("span", t("timerUnavailable"), "status"));
        }
        item.append(details, actions);
        list.append(item);
      }
    }
    this._results.replaceChildren(...results.children);
    this._updateDescriptions();
    if (this._descriptions.length && typeof window.ResizeObserver === "function") {
      this._descriptionObserver = new window.ResizeObserver(() => this._updateDescriptions());
      for (const { details } of this._descriptions) this._descriptionObserver.observe(details);
    }
    if (focused) (this._focusTargets.get(focused) || this._refreshButton).focus();
  }
}

customElements.define("vuplus-search-card-editor", VuPlusSearchCardEditor);
customElements.define("vuplus-search-card", VuPlusSearchCard);
window.customCards = window.customCards || [];
window.customCards.push({
  type: "vuplus-search-card",
  name: "Vu+ EPG Search",
  description: "Saved EPG search with timer actions",
  preview: false,
});
