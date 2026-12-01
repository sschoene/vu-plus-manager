const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

/** Provide the minimal DOM operations used by the dashboard card. */
class Element {
  /** Initialize a fake DOM element. */
  constructor() {
    this.textContent = "";
    this.value = "";
    this.children = [];
    this.listeners = {};
    this.disabled = false;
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
  const script = `${german.replace("export const de", "const de")}\n${source.replace('import { de } from "./translations/de.js";', "")}`;
  vm.runInNewContext(script, {
    HTMLElement: Host,
    customElements: { define(_name, component) { Card = component; } },
    document: { createElement() { return new Element(); } },
    Intl,
    Date,
    window,
    console,
  });
  return { card: new Card(), nodes };
}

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
  assert.match(card.shadowRoot.innerHTML, /<option value="2">In 48 Stunden<\/option>/);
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
  assert.equal(nodes.get("timers").children[0].children[3].textContent, "Timer disabled");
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
    assert.equal(item.children[4].textContent, labels[Math.min(index, 5)]);
    assert.equal(item.children.filter((child) => child.type === "button").length, 0);
  }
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
  assert.match(card.shadowRoot.innerHTML, /<option value="2">In 48 hours<\/option>/);
  nodes.get("browse-window").value = "2";
  await card._browse();
  assert.equal(calls.find((call) => call.type.endsWith("/epg/browse")).day_offset, 2);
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
  assert.equal(first.children.at(-1).children[1].textContent, "<img src=x onerror=alert(1)>");
  assert.equal(second.children.at(-1).textContent, "Same description");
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
  const actions = nodes.get("timers").children[0].children.filter((child) => child.type === "button");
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
  assert.equal(nodes.get("timers").children[0].children.filter((child) => child.type === "button").length, 0);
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
  const label = item.children.find((child) => child.children.some((node) => node.type === "text"));
  const input = label.children[0];
  const button = item.children.find((child) => child.textContent === "Rename");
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
    assert.equal(nodes.get("timers").children[0].children.some((child) => child.textContent === "Rename"), false);
  }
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
      if (message.type.endsWith("/epg/browse")) return {
        start: 100, end: 7300, timers_stale: false, timer_create_available: false,
        services: [{ ref: "service:", name: "Station" }], events: [],
      };
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  await card._createManualTimer();
  assert.match(nodes.get("timer-action-message").textContent, /select one channel/i);
  assert.equal(calls.some((call) => call.type.endsWith("/timer/manual_create")), false);
  await card._browse();
  nodes.get("browse-service").value = "service:";
  card._node("manual-name").value = "Manual";
  card._node("manual-begin").value = "2100-01-01T10:00";
  card._node("manual-end").value = "2100-01-01T11:00";
  await card._createManualTimer();
  const request = calls.find((call) => call.type.endsWith("/timer/manual_create"));
  assert.equal(request.sref, "service:");
  assert.equal(request.bouquet, "bouquet:");
  assert.equal(request.begin, "2100-01-01T10:00");
  assert.equal(request.confirm, true);
});
