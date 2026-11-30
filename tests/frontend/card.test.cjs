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
      return { timers_stale: false, events: [] };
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
      return { timers_stale: false, events: [] };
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
      return { timers_stale: false, events: [] };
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
