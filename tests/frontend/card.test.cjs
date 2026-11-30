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
function loadCard() {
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
          return (nodes.get("events")?.children || []).flatMap((item) =>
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
    window: { confirm() { return true; } },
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
