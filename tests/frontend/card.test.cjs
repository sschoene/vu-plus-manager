const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

/** Provide the minimal DOM operations used by the dashboard card. */
class Element {
  /** Initialize a fake DOM element. */
  constructor(tagName = "") {
    this.textContent = "";
    this.value = "";
    this.children = [];
    this.listeners = {};
    this.disabled = false;
    this.tagName = tagName;
    this.open = false;
  }

  /** Store an event listener. */
  addEventListener(type, handler) {
    this.listeners[type] = handler;
  }

  /** Replace the element's children. */
  replaceChildren(...children) {
    this.children = children;
  }

  /** Append child nodes. */
  append(...children) {
    this.children.push(...children);
  }

  /** Store accessibility attributes used by dynamically rendered controls. */
  setAttribute(name, value) {
    this[name] = value;
  }

  /** Track programmatic focus for keyboard and dialog return-focus checks. */
  focus() {
    this.focused = true;
  }

  /** Simulate the native modal lifecycle without a browser dependency. */
  showModal() {
    this.open = true;
  }

  /** Close the fake dialog and dispatch its close listener. */
  close() {
    this.open = false;
    this.listeners.close?.();
  }
}

/** Find nested controls without coupling behavior tests to presentation wrappers. */
function descendants(node, predicate) {
  return node.children.flatMap((child) => [
    ...(predicate(child) ? [child] : []), ...descendants(child, predicate),
  ]);
}

/** Load the real card class into an isolated fake DOM. */
function loadCard(window = { confirm() { return true; } }) {
  const nodes = new Map();
  let Card;
  class Host {
    /** Provide an attached shadow root for the card. */
    attachShadow() {
      this.isConnected = true;
      this.shadowRoot = {
        getElementById(id) {
          if (!nodes.has(id)) nodes.set(id, new Element());
          return nodes.get(id);
        },
        querySelectorAll() {
          return [...(nodes.get("events")?.children || []), ...(nodes.get("browse-events")?.children || [])].flatMap((item) =>
            item.children.filter((child) => child.type === "button"));
        },
      };
    }
  }
  const source = readFileSync(
    path.join(__dirname, "../../custom_components/vuplus_manager/frontend/vuplus-manager-card.js"),
    "utf8",
  );
  const german = readFileSync(
    path.join(__dirname, "../../custom_components/vuplus_manager/frontend/translations/de.js"),
    "utf8",
  );
  const panel = readFileSync(path.join(__dirname, "../../custom_components/vuplus_manager/frontend/autotimer-panel.js"), "utf8");
  const layout = readFileSync(path.join(__dirname, "../../custom_components/vuplus_manager/frontend/card-layout.js"), "utf8");
  const script = `${german.replace("export const de", "const de")}\n${panel.replace("export class AutoTimerPanel", "class AutoTimerPanel")}\n${layout.replace("export class CardLayout", "class CardLayout")}\n${source.replace('import { de } from "./translations/de.js";', "").replace('import { AutoTimerPanel } from "./autotimer-panel.js";', "").replace('import { CardLayout } from "./card-layout.js";', "")}`;
  vm.runInNewContext(script, {
    HTMLElement: Host,
    customElements: { define(_name, component) { Card = component; } },
    document: { createElement(tagName) { return new Element(tagName); } },
    Intl,
    Date,
    window,
    console,
  });
  return { card: new Card(), nodes };
}

test("section tabs retain inputs and results and support roving keyboard focus", () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  assert.equal(nodes.get("panel-epg").hidden, false);
  assert.equal(nodes.get("panel-timers").hidden, true);
  card._node("query").value = "Saved input";
  card._node("events").append(new Element("li"));
  nodes.get("tab-recordings").listeners.click();
  assert.equal(nodes.get("panel-epg").hidden, true);
  assert.equal(nodes.get("panel-recordings").hidden, false);
  assert.equal(nodes.get("tab-recordings")["aria-selected"], "true");
  let prevented = false;
  nodes.get("tab-recordings").listeners.keydown({ key: "Home", preventDefault() { prevented = true; } });
  assert.equal(prevented, true);
  assert.equal(nodes.get("tab-epg").tabIndex, 0);
  assert.equal(nodes.get("tab-epg").focused, true);
  assert.equal(nodes.get("query").value, "Saved input");
  assert.equal(nodes.get("events").children.length, 1);
  nodes.get("epg-tab-program").listeners.click();
  assert.equal(nodes.get("epg-panel-search").hidden, true);
  assert.equal(nodes.get("epg-panel-program").hidden, false);
  nodes.get("tab-epg").listeners.keydown({ key: "ArrowLeft", preventDefault() {} });
  assert.equal(nodes.get("panel-autotimer").hidden, false);
  card._renderShell();
  assert.equal(nodes.get("panel-autotimer").hidden, false);
  assert.equal(nodes.get("epg-panel-program").hidden, false);
});

test("manual timer dialog preserves drafts, returns focus and closes when access disappears", () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card._layout.setManualAvailable(false);
  nodes.get("manual-open").listeners.click();
  assert.equal(nodes.get("manual-dialog").open, false);
  card._layout.setManualAvailable(true);
  nodes.get("manual-open").listeners.click();
  assert.equal(nodes.get("manual-dialog").open, true);
  card._node("manual-name").value = "Draft";
  nodes.get("manual-dialog").listeners.keydown({ key: "Escape", preventDefault() {}, stopPropagation() {} });
  assert.equal(nodes.get("manual-dialog").open, false);
  assert.equal(nodes.get("manual-open").focused, true);
  card._node("manual-day-0").checked = true;
  nodes.get("manual-open").listeners.click();
  assert.equal(nodes.get("manual-name").value, "Draft");
  assert.equal(nodes.get("manual-repeat").open, true);
  card._layout.setManualAvailable(false);
  assert.equal(nodes.get("manual-dialog").open, false);
  assert.equal(nodes.get("manual-open").hidden, true);
});

test("manual timer failures keep the dialog and draft while verified creation closes it", async () => {
  const { card, nodes } = loadCard();
  let reject = true;
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet", name: "TV" }] };
      if (message.type.endsWith("/epg/services")) return { services: [{ ref: "channel", name: "Channel" }] };
      if (message.type.endsWith("/timers/list")) return { timers: [], total: 0, management_available: true };
      if (message.type.endsWith("/recordings/list")) return { recordings: [], total: 0 };
      if (message.type.endsWith("/timer/manual_create")) {
        if (reject) throw { code: "invalid_time", message: "Choose a future start." };
        return { outcome: "created" };
      }
      return { folders: [], rules: [] };
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  nodes.get("manual-service").value = "channel";
  card._node("manual-name").value = "Draft";
  card._node("manual-begin").value = "2100-01-01T10:00";
  card._node("manual-end").value = "2100-01-01T11:00";
  card._layout.openManual();
  await card._createManualTimer();
  assert.equal(nodes.get("manual-dialog").open, true);
  assert.equal(nodes.get("manual-name").value, "Draft");
  assert.match(nodes.get("manual-action-message").textContent, /Choose a future start/);
  card._layout.closeManual();
  card._layout.select("recordings");
  assert.match(nodes.get("action-notice").textContent, /Choose a future start/);
  card._layout.select("timers");
  card._layout.openManual();
  reject = false;
  await card._createManualTimer();
  assert.equal(nodes.get("manual-dialog").open, false);
  assert.match(nodes.get("action-notice").textContent, /updated and verified/);
});

test("recording actions confirm destructive scope and never send receiver paths", async () => {
  const confirmations = [];
  let approved = false;
  const { card, nodes } = loadCard({ confirm(text) { confirmations.push(text); return approved; } });
  const calls = [];
  let recordings = [{
    title: "<Test>", service: "Station", recording_time: 100,
    action: "stop_delete", action_token: "opaque-token",
  }];
  let finish;
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      calls.push(message);
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/timers/list")) return { timers: [], total: 0 };
      if (message.type.endsWith("/recordings/list")) return { recordings, total: recordings.length };
      if (message.type.endsWith("/recordings/manage")) {
        await new Promise((resolve) => { finish = resolve; });
        recordings = [];
        return { outcome: "deleted", stopped: true };
      }
      return { folders: [], rules: [] };
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  nodes.get("recording-folder").value = "opaque-folder";
  await card._loadRecordings(0);
  const button = descendants(nodes.get("recordings"), (node) => node.type === "button")[0];
  assert.equal(button.textContent, "Stop and delete");
  await button.listeners.click();
  assert.equal(calls.filter((call) => call.type.endsWith("/recordings/manage")).length, 0);
  approved = true;
  const pending = button.listeners.click();
  assert.equal(button.disabled, true);
  await button.listeners.click();
  finish();
  await pending;
  const writes = calls.filter((call) => call.type.endsWith("/recordings/manage"));
  assert.equal(writes.length, 1);
  assert.equal(writes[0].token, "opaque-token");
  assert.equal(writes[0].folder_id, "opaque-folder");
  assert.equal(writes[0].confirm, true);
  assert.match(confirmations.at(-1), /Stop the running recording.*one-time timer.*permanent/);
  assert.equal(nodes.get("recordings").children.length, 0);
  assert.match(nodes.get("recording-action-message").textContent, /deleted.*verified/);
});

test("recording partial failure stays visible after refresh and stale data has no actions", async () => {
  const { card, nodes } = loadCard();
  const recording = { title: "Test", recording_time: 100, action: "delete", action_token: "token" };
  let stale = false;
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/timers/list")) return { timers: [], total: 0 };
      if (message.type.endsWith("/recordings/list")) return { recordings: [recording], total: 1, stale };
      if (message.type.endsWith("/recordings/manage")) throw { code: "recording_stopped_delete_failed" };
      return { folders: [], rules: [] };
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  await card._manageRecording(recording, "");
  assert.match(nodes.get("recording-action-message").textContent, /stopped, but deletion failed.*reload/);
  stale = true;
  await card._loadRecordings(0);
  assert.equal(descendants(nodes.get("recordings"), (node) => node.type === "button").length, 0);
});

test("card displays receiver data as text and flags stale results", async () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "Europe/Berlin" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: true, last_success: null };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/timers/list")) return { stale: true, total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) {
        return {
          stale: true,
          total: 1,
          recordings: [{ title: "<img src=x>", service: "Test", recording_time: null }],
        };
      }
      return { timers_stale: false, timer_create_available: true, events: [] };
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  assert.match(nodes.get("status").textContent, /stale/);
  assert.match(nodes.get("recordings-message").textContent, /stale/);
  assert.equal(nodes.get("recordings").children[0].children[0].textContent, "<img src=x>");
  assert.equal(nodes.get("next").disabled, true);
});

test("card rejects missing entry and distinguishes an empty EPG result", async () => {
  const { card, nodes } = loadCard();
  assert.throws(() => card.setConfig({}), /entry_id/);
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/timers/list")) return { stale: false, total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      return { timers_stale: false, timer_create_available: true, events: [] };
    },
  };
  nodes.get("query").value = "News";
  await card._search();
  assert.equal(nodes.get("epg-message").textContent, "No programs found.");
});

test("card follows German language changes and defaults other languages to English", async () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  const hass = {
    language: "en",
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/timers/list")) return { stale: false, total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      return { timers_stale: false, timer_create_available: true, events: [] };
    },
  };
  card.hass = hass;
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(nodes.get("status").textContent, "Receiver connected.");
  nodes.get("query").value = "News";
  card.hass = { ...hass, language: "de-DE" };
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(nodes.get("status").textContent, "Receiver verbunden.");
  assert.equal(nodes.get("epg-message").textContent, "Keine Sendungen gefunden.");
  assert.equal(nodes.get("query").value, "News");
  assert.match(card.shadowRoot.innerHTML, /<option value="2">In 2 Tagen<\/option>/);
  assert.throws(() => card.setConfig({}), /Bitte die Config-Entry-ID/);
  card.hass = { ...hass, language: "fr" };
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(nodes.get("status").textContent, "Receiver connected.");
});

test("card creates only an eligible timer and refreshes the search", async () => {
  const { card, nodes } = loadCard();
  const calls = [];
  let created = false;
  const event = { id: 42, sref: "service:", title: "Test", begin_timestamp: 4102444800, end_timestamp: 4102448400 };
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    user: { is_admin: true },
    config: { time_zone: "UTC" },
    async callWS(message) {
      calls.push(message);
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/timers/list")) return { stale: false, total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/timer/create")) {
        created = true;
        return { outcome: "created" };
      }
      return { timers_stale: false, timer_create_available: true, events: [{ ...event, timer_status: created ? "active" : "none" }] };
    },
  };
  nodes.get("query").value = "Test";
  await card._search();
  const button = nodes.get("events").children[0].children.at(-1);
  assert.equal(button.textContent, "Create timer");
  await button.listeners.click();
  assert.equal(calls.filter((call) => call.type.endsWith("/timer/create")).length, 1);
  assert.equal(calls.find((call) => call.type.endsWith("/timer/create")).confirm, true);
  assert.equal(calls.filter((call) => call.type.endsWith("/timers/list")).length, 2);
  assert.equal(nodes.get("timer-message").textContent, "Timer created and verified.");
  assert.equal(nodes.get("events").children[0].children.at(-1).textContent, "Timer active");
});

test("card does not offer actions when unavailable, stale or already timed", async () => {
  for (const [available, stale, status] of [[false, false, "none"], [true, true, "none"], [true, false, "disabled"], [true, false, "unknown"]]) {
    const { card, nodes } = loadCard();
    card.setConfig({ entry_id: "entry" });
    card.hass = {
      config: { time_zone: "UTC" },
      async callWS(message) {
        if (message.type.endsWith("/status")) return { stale: false };
        if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
        if (message.type.endsWith("/timers/list")) return { stale: false, total: 0, timers: [] };
        if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
        return { timers_stale: stale, timer_create_available: available, events: [{ id: 1, title: "Test", begin_timestamp: 1, end_timestamp: 2, timer_status: status }] };
      },
    };
    nodes.get("query").value = "Test";
    await card._search();
    assert.ok(nodes.get("events").children[0].children.every((child) => child.type !== "button"));
  }
});

test("card reports an uncertain timer outcome rather than success", async () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/timers/list")) return { stale: false, total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/timer/create")) throw { code: "timer_uncertain_found", message: "uncertain" };
      return { timers_stale: false, timer_create_available: true, events: [{ id: 1, sref: "service:", title: "Test", begin_timestamp: 1, end_timestamp: 2, timer_status: "none" }] };
    },
  };
  nodes.get("query").value = "Test";
  await card._search();
  await nodes.get("events").children[0].children.at(-1).listeners.click();
  assert.match(nodes.get("timer-message").textContent, /matching timer.*uncertain/i);
});

test("card displays paginated timer data and its freshness", async () => {
  const { card, nodes } = loadCard();
  const offsets = [];
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/timers/list")) {
        offsets.push(message.offset);
        return {
          stale: true, total: 51,
          timers: [{ title: "<b>Test</b>", service: "Station", begin: 100, end: 200, enabled: false, repeat: null }],
        };
      }
      return { timers_stale: false, timer_create_available: false, events: [] };
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  assert.match(nodes.get("timers-message").textContent, /stale/);
  assert.equal(nodes.get("timers").children[0].children[0].textContent, "<b>Test</b>");
  const badge = descendants(nodes.get("timers"), (node) => node.className === "status-badge")[0];
  assert.equal(badge.textContent, "Timer disabled");
  assert.equal(badge["data-state"], "unknown");
  assert.equal(nodes.get("timers-next").disabled, false);
  await nodes.get("timers-next").listeners.click();
  assert.deepEqual(offsets, [0, 50]);
  assert.equal(nodes.get("timers-next").disabled, true);
  assert.equal(nodes.get("timers-previous").disabled, false);
});

for (const [language, labels] of [
  ["de", ["Keine Wiederholung", "Wiederholt sich: Montag", "Wiederholt sich: Mittwoch, Samstag",
    "Wiederholt sich: Montag, Dienstag, Freitag, Sonntag",
    "Wiederholt sich: Montag, Dienstag, Mittwoch, Donnerstag, Freitag, Samstag, Sonntag",
    "Wiederholung nicht geprüft"]],
  ["en", ["No repeat", "Repeats on: Monday", "Repeats on: Wednesday, Saturday",
    "Repeats on: Monday, Tuesday, Friday, Sunday",
    "Repeats on: Monday, Tuesday, Wednesday, Thursday, Friday, Saturday, Sunday",
    "Repeat information not verified"]],
]) test(`card displays weekday masks in ${language} without recurring actions`, async () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    language,
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/timers/list")) return {
        stale: false, management_available: true, total: 9,
        timers: [0, 1, 36, 83, 127, null, -1, 128, "1"].map((repeat) =>
          ({ title: "Test", service: "Station", begin: 100, end: 200, enabled: false, repeat })),
      };
      return { timers_stale: false, timer_create_available: false, events: [] };
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  for (const [index, item] of nodes.get("timers").children.entries()) {
    assert.equal(descendants(item, (node) => node.textContent === labels[Math.min(index, 5)]).length, 1);
    assert.equal(descendants(item, (child) => child.type === "button").length, 0);
  }
});

test("timer badges distinguish enabled, disabled and unknown states without hiding metadata", async () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/timers/list")) return {
        stale: false, total: 3,
        timers: [true, false, null].map((enabled) =>
          ({ title: "<Timer>", service: "Station", begin: 100, end: 200, enabled, repeat: 1 })),
      };
      if (message.type.endsWith("/recordings/list")) return { total: 0, recordings: [] };
      return { bouquets: [], folders: [], rules: [] };
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  const rows = nodes.get("timers").children;
  for (const [index, state] of ["active", "disabled", "unknown"].entries()) {
    const row = rows[index];
    assert.equal(row.children[0].textContent, "<Timer>");
    assert.equal(descendants(row, (node) => node.className === "status-badge")[0]["data-state"], state);
    assert.equal(descendants(row, (node) => node.textContent === "Station").length, 1);
    assert.equal(descendants(row, (node) => node.textContent === "Repeats on: Monday").length, 1);
  }
});

test("connection indicator enters loading state while the next status request is pending", async () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/timers/list")) return { total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) return { total: 0, recordings: [] };
      return { bouquets: [], folders: [], rules: [] };
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(nodes.get("status")["data-loading"], "false");
  let finish;
  card._hass.callWS = () => new Promise((resolve) => { finish = resolve; });
  const pending = card._loadStatus();
  assert.equal(nodes.get("status")["data-loading"], "true");
  finish({ stale: true });
  await pending;
  assert.equal(nodes.get("status")["data-loading"], "false");
  assert.equal(nodes.get("status")["data-stale"], "true");
});

test("card filters loaded bouquet events by channel and text without receiver requests", async () => {
  const { card, nodes } = loadCard();
  const calls = [];
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      calls.push(message);
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/timers/list")) return { stale: false, total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:", name: "Favourites" }] };
      if (message.type.endsWith("/epg/services")) return { services: [] };
      if (message.type.endsWith("/epg/browse")) return {
        start: 100, end: 7300, timers_stale: false, timer_create_available: false,
        services: [{ ref: "s1:", name: "One" }, { ref: "s2:", name: "Two" }],
        events: [
          { id: 1, sref: "s1:", title: "First", begin_timestamp: 100, end_timestamp: 200, timer_status: "none" },
          { id: 2, sref: "s2:", title: "Second", longdesc: "Wetter und Nachrichten", begin_timestamp: 200, end_timestamp: 300, timer_status: "none" },
        ],
      };
      return { timers_stale: false, timer_create_available: false, events: [] };
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(nodes.get("browse-bouquet").value, "bouquet:");
  assert.equal(nodes.get("browse-filter").disabled, true);
  assert.match(card.shadowRoot.innerHTML, /<option value="6">In 6 days<\/option>/);
  assert.match(card.shadowRoot.innerHTML, /<option value="22">\+22 hours<\/option>/);
  nodes.get("browse-window").value = "2";
  nodes.get("browse-hours").value = "4";
  await card._browse();
  assert.equal(calls.find((call) => call.type.endsWith("/epg/browse")).day_offset, 2);
  assert.equal(calls.find((call) => call.type.endsWith("/epg/browse")).hour_offset, 4);
  assert.equal(nodes.get("browse-events").children.length, 2);
  assert.equal(nodes.get("browse-filter").disabled, false);
  nodes.get("browse-service").value = "s2:";
  nodes.get("browse-service").listeners.change();
  assert.equal(nodes.get("browse-events").children.length, 1);
  assert.equal(nodes.get("browse-events").children[0].children[0].textContent, "Second");
  nodes.get("browse-filter").value = " WETTER ";
  nodes.get("browse-filter").listeners.input();
  assert.equal(nodes.get("browse-events").children.length, 1);
  nodes.get("browse-filter").value = "first";
  nodes.get("browse-filter").listeners.input();
  assert.equal(nodes.get("browse-events").children.length, 0);
  assert.match(nodes.get("browse-message").textContent, /match this filter/);
  nodes.get("browse-service").value = "";
  nodes.get("browse-service").listeners.change();
  assert.equal(nodes.get("browse-events").children[0].children[0].textContent, "First");
  nodes.get("browse-filter").value = "";
  nodes.get("browse-filter").listeners.input();
  assert.equal(nodes.get("browse-events").children.length, 2);
  assert.equal(calls.filter((call) => call.type.endsWith("/epg/browse")).length, 1);
  nodes.get("browse-hours").listeners.change();
  assert.equal(nodes.get("browse-events").children.length, 0);
  assert.equal(nodes.get("browse-filter").disabled, true);
});

test("changing the EPG time discards an earlier in-flight response", async () => {
  const { card, nodes } = loadCard();
  let resolveBrowse;
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/timers/list")) return { stale: false, total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:", name: "TV" }] };
      if (message.type.endsWith("/epg/services")) return { services: [] };
      if (message.type.endsWith("/epg/browse")) return new Promise((resolve) => { resolveBrowse = resolve; });
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  const pending = card._browse();
  nodes.get("browse-hours").value = "2";
  nodes.get("browse-hours").listeners.change();
  resolveBrowse({
    start: 100, end: 7300, timers_stale: false, timer_create_available: false,
    services: [], events: [{ id: 1, sref: "s:", title: "Old", begin_timestamp: 100, end_timestamp: 200 }],
  });
  await pending;
  assert.equal(nodes.get("browse-events").children.length, 0);
  assert.equal(nodes.get("browse-filter").disabled, true);
});

test("card displays distinct long EPG descriptions as text", async () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/timers/list")) return { stale: false, total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      return { timers_stale: false, timer_create_available: false, events: [
        { id: 1, title: "Test", begin_timestamp: 100, end_timestamp: 200,
          shortdesc: "Short", longdesc: "<img src=x onerror=alert(1)>", timer_status: "none" },
        { id: 2, title: "Same", begin_timestamp: 100, end_timestamp: 200,
          shortdesc: "Same description", longdesc: "Same description", timer_status: "none" },
      ] };
    },
  };
  nodes.get("query").value = "Test";
  await card._search();
  const [first, second] = nodes.get("events").children;
  assert.equal(first.children.at(-1).children[0].textContent, "Details");
  assert.equal(first._detailsBody.children[0].textContent, "Short\n\n<img src=x onerror=alert(1)>");
  assert.equal(second._detailsBody.children[0].textContent, "Same description");
  assert.equal(first.children.at(-1).open, false);
});

test("card creates an eligible browsed event and reloads the bouquet", async () => {
  const { card, nodes } = loadCard();
  const calls = [];
  let created = false;
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      calls.push(message);
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/timers/list")) return { stale: false, total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:", name: "Test" }] };
      if (message.type.endsWith("/epg/services")) return { services: [] };
      if (message.type.endsWith("/timer/create")) {
        created = true;
        return { outcome: "created" };
      }
      if (message.type.endsWith("/epg/browse")) return {
        start: 100, end: 7300, timers_stale: false, timer_create_available: true,
        services: [{ ref: "service:", name: "Station" }],
        events: [{ id: 1, sref: "service:", title: "Test", begin_timestamp: 100, end_timestamp: 200, timer_status: created ? "active" : "none" }],
      };
      return { timers_stale: false, timer_create_available: true, events: [] };
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  await card._browse();
  await nodes.get("browse-events").children[0].children.at(-1).listeners.click();
  assert.equal(calls.find((call) => call.type.endsWith("/timer/create")).query, "Test");
  assert.equal(calls.filter((call) => call.type.endsWith("/epg/browse")).length, 2);
  assert.equal(nodes.get("browse-events").children[0].children.at(-1).textContent, "Timer active");
});

test("card offers confirmed actions only for manageable fresh timers", async () => {
  const { card, nodes } = loadCard();
  const calls = [];
  let stale = false;
  const token = "test-token";
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      calls.push(message);
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/timers/list")) return {
        stale, management_available: true, total: 1,
        timers: [{ title: "Test", service: "Station", begin: 100, end: 200, enabled: false, repeat: 0, action_token: token }],
      };
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(nodes.get("manual-form").hidden, false);
  const actions = descendants(nodes.get("timers"), (child) => child.type === "button");
  assert.deepEqual(actions.map((button) => button.textContent), ["Enable", "Delete"]);
  await actions[0].listeners.click();
  const request = calls.find((call) => call.type.endsWith("/timer/manage"));
  assert.equal(request.action, "toggle");
  assert.equal(request.token, token);
  assert.equal(request.confirm, true);
  assert.equal(nodes.get("timer-action-message").textContent, "Timer updated and verified.");
  stale = true;
  await card._loadTimers(0);
  assert.equal(nodes.get("manual-form").hidden, true);
  assert.equal(descendants(nodes.get("timers"), (child) => child.type === "button").length, 0);
});

test("card offers delete but not toggle for an eligible EPG timer", async () => {
  const { card, nodes } = loadCard();
  const calls = [];
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      calls.push(message);
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/timers/list")) return {
        stale: false, management_available: true, total: 1,
        timers: [{ title: "Test", service: "Station", begin: 100, end: 200, enabled: true, repeat: 0, delete_token: "delete-token" }],
      };
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  const actions = descendants(nodes.get("timers"), (child) => child.type === "button");
  assert.deepEqual(actions.map((button) => button.textContent), ["Delete"]);
  await actions[0].listeners.click();
  const request = calls.find((call) => call.type.endsWith("/timer/manage"));
  assert.equal(request.action, "delete");
  assert.equal(request.token, "delete-token");
  assert.equal(request.confirm, true);
});

test("card offers rename only for fresh eligible timers and requires confirmation", async () => {
  let confirmed = false;
  const { card, nodes } = loadCard({ confirm() { return confirmed; } });
  const calls = [];
  let stale = false;
  let available = true;
  let token = "opaque-token";
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      calls.push(message);
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/timers/list")) return {
        stale, edit_available: available, total: 1,
        timers: [{ title: "Test", service: "Station", begin: 100, end: 200, enabled: false, repeat: 0, edit_token: token }],
      };
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  const item = nodes.get("timers").children[0];
  const label = descendants(item, (child) => child.tagName === "label" && child.children.some((node) => node.type === "text"))[0];
  const input = label.children[0];
  const button = descendants(item, (child) => child.textContent === "Rename")[0];
  input.value = "Renamed";
  await button.listeners.click();
  assert.equal(calls.some((call) => call.type.endsWith("/timer/rename")), false);
  confirmed = true;
  input.value = "Ungültig";
  await button.listeners.click();
  assert.match(nodes.get("timer-action-message").textContent, /printable ASCII/);
  input.value = "Renamed";
  await button.listeners.click();
  const request = calls.find((call) => call.type.endsWith("/timer/rename"));
  assert.equal(request.name, "Renamed");
  assert.equal(request.token, token);
  assert.equal(request.confirm, true);
  for (const condition of ["stale", "unavailable", "missing token"]) {
    stale = condition === "stale";
    available = condition !== "unavailable";
    token = condition === "missing token" ? null : "opaque-token";
    await card._loadTimers(0);
    assert.equal(descendants(nodes.get("timers"), (child) => child.textContent === "Rename").length, 0);
  }
});

test("card changes disabled timer times in the Home Assistant time zone", async () => {
  let confirmed = false;
  const { card, nodes } = loadCard({ confirm() { return confirmed; } });
  const calls = [];
  let enabled = false;
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "Europe/Berlin" },
    async callWS(message) {
      calls.push(message);
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/timers/list")) return {
        stale: false, edit_available: true, reschedule_available: true, total: 1,
        timers: [{ title: "Test", service: "Station", begin: 4102444800, end: 4102448400, enabled, repeat: 0, edit_token: "edit-token" }],
      };
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  const item = nodes.get("timers").children[0];
  const inputs = descendants(item, (node) => node.type === "datetime-local");
  assert.deepEqual(inputs.map((node) => node.value), ["2100-01-01T01:00", "2100-01-01T02:00"]);
  const button = descendants(item, (child) => child.textContent === "Change times")[0];
  inputs[0].value = "2100-01-01T01:01";
  await button.listeners.click();
  assert.equal(calls.some((call) => call.type.endsWith("/timer/reschedule")), false);
  confirmed = true;
  await button.listeners.click();
  const request = calls.find((call) => call.type.endsWith("/timer/reschedule"));
  assert.equal(request.begin, "2100-01-01T01:01");
  assert.equal(request.end, "2100-01-01T02:00");
  assert.equal(request.token, "edit-token");
  assert.equal(request.confirm, true);
  enabled = true;
  await card._loadTimers(0);
  assert.equal(descendants(nodes.get("timers"), (child) => child.textContent === "Change times").length, 0);
});

test("card creates a manual timer only after selecting a loaded channel", async () => {
  const { card, nodes } = loadCard();
  const calls = [];
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "Europe/Berlin" },
    async callWS(message) {
      calls.push(message);
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/timers/list")) return { stale: false, management_available: true, total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:", name: "TV" }] };
      if (message.type.endsWith("/epg/services")) return {
        services: [{ ref: "service:", name: "Station" }],
      };
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  await card._createManualTimer();
  assert.match(nodes.get("timer-action-message").textContent, /select a bouquet and channel/i);
  assert.equal(calls.some((call) => call.type.endsWith("/timer/manual_create")), false);
  assert.equal(nodes.get("manual-service").disabled, false);
  assert.equal(nodes.get("manual-service").children[1].textContent, "Station");
  nodes.get("manual-service").value = "service:";
  card._node("manual-name").value = "Manual";
  card._node("manual-begin").value = "2100-01-01T10:00";
  card._node("manual-end").value = "2100-01-01T11:00";
  await card._createManualTimer();
  const request = calls.find((call) => call.type.endsWith("/timer/manual_create"));
  assert.equal(request.sref, "service:");
  assert.equal(request.bouquet, "bouquet:");
  assert.equal(request.begin, "2100-01-01T10:00");
  assert.equal(request.confirm, true);
  assert.equal(calls.some((call) => call.type.endsWith("/epg/browse")), false);
});

test("card confirms and sends selected recurring weekdays", async () => {
  let confirmation;
  const { card, nodes } = loadCard({ confirm(text) { confirmation = text; return true; } });
  const calls = [];
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      calls.push(message);
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/timers/list")) return { stale: false, management_available: true, total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:", name: "TV" }] };
      if (message.type.endsWith("/epg/services")) return { services: [{ ref: "service:", name: "Station" }] };
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  nodes.get("manual-service").value = "service:";
  card._node("manual-name").value = "Series";
  card._node("manual-begin").value = "2100-01-06T10:00";
  card._node("manual-end").value = "2100-01-06T11:00";
  card._node("manual-day-2").checked = true;
  card._node("manual-day-5").checked = true;
  await card._createManualTimer();
  assert.match(confirmation, /Wednesday, Saturday/);
  assert.equal(calls.find((call) => call.type.endsWith("/timer/manual_create")).repeated, 36);
});

test("manual timer channels follow the selected bouquet and ignore older responses", async () => {
  const { card, nodes } = loadCard();
  let resolveFirst;
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/timers/list")) return { stale: false, management_available: true, total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "first:", name: "First" }, { ref: "second:", name: "Second" }] };
      if (message.type.endsWith("/epg/services")) {
        if (message.bouquet === "first:") return new Promise((resolve) => { resolveFirst = resolve; });
        return { services: [{ ref: "s2:", name: "Second channel" }] };
      }
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(nodes.get("manual-service").disabled, true);
  nodes.get("manual-bouquet").value = "second:";
  await nodes.get("manual-bouquet").listeners.change();
  resolveFirst({ services: [{ ref: "s1:", name: "Old channel" }] });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(nodes.get("manual-service").children[1].textContent, "Second channel");
  assert.equal(nodes.get("manual-service").value, "");
});

test("manual timer channel errors are visible and prevent creation", async () => {
  const { card, nodes } = loadCard();
  const calls = [];
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      calls.push(message);
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/timers/list")) return { stale: false, management_available: true, total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:", name: "TV" }] };
      if (message.type.endsWith("/epg/services")) throw new Error("offline");
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(nodes.get("manual-service").disabled, true);
  assert.match(nodes.get("manual-services-message").textContent, /could not load channels/i);
  await card._createManualTimer();
  assert.equal(calls.some((call) => call.type.endsWith("/timer/manual_create")), false);
});

test("recording controls send opaque folders, filters, sorting and pagination", async () => {
  const { card, nodes } = loadCard();
  const calls = [];
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      calls.push(message);
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/timers/list")) return { stale: false, total: 0, timers: [] };
      if (message.type.endsWith("/autotimer/list")) return { rules: [], management_available: false };
      if (message.type.endsWith("/recordings/folders")) return { folders: [{ id: "opaque", name: "<Archive>" }] };
      if (message.type.endsWith("/recordings/list")) return {
        stale: false, total: 101, services: ["Station"],
        recordings: [{ title: "Test", service: "Station", recording_time: 100 }],
      };
      throw new Error("Unexpected request");
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(nodes.get("recording-folder").children[1].textContent, "<Archive>");
  nodes.get("recording-folder").value = "opaque";
  await nodes.get("recording-folder").listeners.change();
  await new Promise((resolve) => setImmediate(resolve));
  nodes.get("recording-query").value = " Series ";
  nodes.get("recording-service").value = "Station";
  nodes.get("recording-sort").value = "title";
  await card._loadRecordings(50);
  const request = calls.filter((call) => call.type.endsWith("/recordings/list")).at(-1);
  assert.equal(request.folder_id, "opaque");
  assert.equal(request.query, "Series");
  assert.equal(request.service, "Station");
  assert.equal(request.sort, "title");
  assert.equal(request.offset, 50);
  await nodes.get("recording-sort").listeners.change();
  assert.equal(calls.filter((call) => call.type.endsWith("/recordings/list")).at(-1).offset, 0);
  assert.equal(calls.some((call) => "dirname" in call), false);
});

test("AutoTimer displays active-rule warnings and confirms disabled-rule actions", async () => {
  let confirmed = false;
  const { card, nodes } = loadCard({ confirm() { return confirmed; } });
  const calls = [];
  const rules = [
    { id: "1", name: "<Active>", match: "<script>", enabled: true, service_count: 1, bouquet_count: 0, criteria: {}, filters: [], has_other_settings: true },
    { id: "2", name: "Disabled", match: "Series", enabled: false, token: "rule-token", service_count: 0, bouquet_count: 0, criteria: { searchType: "partial" }, filters: [] },
  ];
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      calls.push(message);
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/timers/list")) return { stale: false, total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/recordings/folders")) return { folders: [] };
      if (message.type.endsWith("/autotimer/list")) return { api_version: "1.3", rules, management_available: true };
      if (message.type.endsWith("/autotimer/manage")) return { outcome: message.action };
      throw new Error("Unexpected request");
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(nodes.get("auto-create").hidden, false);
  const active = nodes.get("auto-rules").children[0];
  assert.equal(active.children[0].textContent, "<Active>");
  assert.match(active.children[1].textContent, /automatic recordings/);
  assert.equal(active.children.length, 3);
  const disabled = nodes.get("auto-rules").children[1];
  assert.equal(disabled._detailsBody.children.length, 5);
  disabled._detailsBody.children[1].value = "Renamed";
  await disabled._detailsBody.children[3].listeners.click();
  assert.equal(calls.filter((call) => call.type.endsWith("/autotimer/manage")).length, 0);
  confirmed = true;
  await disabled._detailsBody.children[3].listeners.click();
  const request = calls.find((call) => call.type.endsWith("/autotimer/manage"));
  assert.equal(request.action, "edit");
  assert.equal(request.name, "Renamed");
  assert.equal(request.token, "rule-token");
  assert.equal(request.confirm, true);
  assert.equal("enabled" in request, false);
});

test("AutoTimer uncertainty hides write controls rather than showing success", async () => {
  const { card, nodes } = loadCard();
  let uncertain = false;
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/timers/list")) return { stale: false, total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/recordings/folders")) return { folders: [] };
      if (message.type.endsWith("/autotimer/list")) return { rules: [], management_available: !uncertain, uncertain };
      if (message.type.endsWith("/autotimer/manage")) {
        uncertain = true;
        throw { code: "autotimer_uncertain" };
      }
      throw new Error("Unexpected request");
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  await card._autoTimer.manage({ action: "create", name: "Test", match: "Test" });
  assert.equal(nodes.get("auto-create").hidden, true);
  assert.match(nodes.get("auto-action-message").textContent, /uncertain/);
  assert.doesNotMatch(nodes.get("auto-action-message").textContent, /verified/);
});
