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
    this.style = {};
    this.clientWidth = 0;
    this.scrollWidth = 0;
  }

  /** Store an event listener. */
  addEventListener(type, handler) {
    this.listeners[type] = handler;
  }

  /** Replace the element's children. */
  replaceChildren(...children) {
    for (const child of this.children) child.parentNode = null;
    this.children = [];
    this.append(...children);
  }

  /** Append child nodes. */
  append(...children) {
    for (const child of children) {
      if (child.parentNode) {
        const index = child.parentNode.children.indexOf(child);
        if (index !== -1) child.parentNode.children.splice(index, 1);
      }
      child.parentNode = this;
      this.children.push(child);
    }
  }

  contains(child) {
    return this === child || this.children.some((node) => node.contains(child));
  }

  /** Store accessibility attributes used by dynamically rendered controls. */
  setAttribute(name, value) {
    this[name] = value;
  }

  getAttribute(name) {
    return this[name] ?? null;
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

/** Read visible text from fake DOM nodes, including nested button labels. */
function visibleText(node) {
  return node.children.length ? node.children.map(visibleText).join("") : node.textContent;
}

/** Verify a delete control has a decorative SVG trash icon. */
function assertDeleteIcon(button) {
  const icon = button.children.find((child) => child.tagName === "svg");
  assert.ok(icon);
  assert.equal(icon["aria-hidden"], "true");
  assert.equal(icon.children[0].tagName, "path");
}

/** Load the real card class into an isolated fake DOM. */
function loadCard(window = { confirm() { return true; } }, intl = Intl) {
  const nodes = new Map();
  const registry = new Map();
  let Card;
  class Host {
    /** Provide an attached shadow root for the card. */
    attachShadow() {
      this.isConnected = true;
      this.shadowRoot = {
        children: [],
        replaceChildren(...children) { this.children = children; },
        getElementById(id) {
          if (!nodes.has(id)) nodes.set(id, new Element());
          return nodes.get(id);
        },
        querySelectorAll() {
          return [nodes.get("events"), nodes.get("browse-events")].filter(Boolean).flatMap((root) =>
            descendants(root, (child) => child.type === "button"));
        },
      };
    }

    dispatchEvent(event) {
      this.lastEvent = event;
      return true;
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
  const english = readFileSync(path.join(__dirname, "../../custom_components/vuplus_manager/frontend/translations/en.js"), "utf8");
  const editor = readFileSync(path.join(__dirname, "../../custom_components/vuplus_manager/frontend/card-editor.js"), "utf8");
  const panel = readFileSync(path.join(__dirname, "../../custom_components/vuplus_manager/frontend/autotimer-panel.js"), "utf8");
  const layout = readFileSync(path.join(__dirname, "../../custom_components/vuplus_manager/frontend/card-layout.js"), "utf8");
  const timeline = readFileSync(path.join(__dirname, "../../custom_components/vuplus_manager/frontend/program-timeline.js"), "utf8");
  const movie = readFileSync(path.join(__dirname, "../../custom_components/vuplus_manager/frontend/movie-info.js"), "utf8");
  const searchCard = readFileSync(path.join(__dirname, "../../custom_components/vuplus_manager/frontend/epg-search-card.js"), "utf8");
  const playback = readFileSync(path.join(__dirname, "../../custom_components/vuplus_manager/frontend/recording-playback.js"), "utf8");
  const withoutImports = (module) => module.replace(/^import .*;\n/gm, "");
  const script = `${german.replace("export const de", "const de")}\n${english.replace("export const english", "const english")}\n${withoutImports(movie).replace("export class MovieInfo", "class MovieInfo")}\n${playback.replace("export class RecordingPlayback", "class RecordingPlayback")}\n${withoutImports(editor).replace("export class VuPlusManagerCardEditor", "class VuPlusManagerCardEditor")}\n${panel.replace("export class AutoTimerPanel", "class AutoTimerPanel")}\n${layout.replace("export class CardLayout", "class CardLayout").replace("export function buttonIconStyles", "function buttonIconStyles")}\n${timeline.replace("export class ProgramTimeline", "class ProgramTimeline")}\n${withoutImports(searchCard).replace("export function hasDeleteDetails", "function hasDeleteDetails")}\n${withoutImports(source)}`;
  vm.runInNewContext(script, {
    HTMLElement: Host,
    customElements: { define(name, component) { registry.set(name, component); if (name === "vuplus-manager-card") Card = component; } },
    document: {
      createElement(tagName) { const Constructor = registry.get(tagName); return Constructor ? new Constructor() : new Element(tagName); },
      createElementNS(_namespace, tagName) { return new Element(tagName); },
    },
    CustomEvent: class { constructor(type, options) { this.type = type; Object.assign(this, options); } },
    Intl: intl,
    Date,
    window,
    console,
  });
  return { card: new Card(), nodes, Card, registry };
}

test("receiver switching is limited to on-air programs and asks only for standby", async () => {
  for (const standby of [false, true]) {
    let confirmations = 0;
    const { card, nodes } = loadCard({ confirm() { confirmations++; return true; } });
    const calls = [];
    card._config = { entry_id: "entry" };
    card._receiverControlAvailable = true;
    card._hass = { language: "en", config: { time_zone: "UTC" }, async callWS(message) {
      calls.push(message);
      return message.type.endsWith("/status") ? { standby, control_available: true } : { outcome: "switched" };
    } };
    nodes.get("browse-bouquet")?.replaceChildren();
    card._node("browse-bouquet").value = "bouquet:";
    const now = Math.floor(Date.now() / 1000);
    const event = { id: 1, sref: "service:", title: "Live", begin_timestamp: now - 60, end_timestamp: now + 60 };
    const live = card._timeline._eventCard(event, "available", false, false, false, true, "Station");
    const button = descendants(live, (item) => item.textContent === "Switch to channel")[0];
    assert.equal(button.disabled, false);
    assert.equal(button["data-icon"], "television");
    await button.listeners.click();
    assert.equal(confirmations, Number(standby));
    assert.equal(calls.length, standby ? 3 : 2);
    assert.equal(calls[1].wake_confirmed, standby);
    const future = card._timeline._eventCard({ ...event, begin_timestamp: now + 60, end_timestamp: now + 120 },
      "candidate", true, false, false, true, "Station");
    assert.equal(descendants(future, (item) => item.textContent === "Switch to channel")[0].disabled, true);
    assert.equal(calls.length, standby ? 3 : 2);
  }
});

test("power control confirms a fresh state and displays the verified result", async () => {
  for (const standby of [false, true]) {
    let current = standby;
    let confirmations = 0;
    const calls = [];
    const { card } = loadCard({ confirm() { confirmations++; return true; } });
    card._config = { entry_id: "entry" };
    card._hass = { language: "en", async callWS(message) {
      calls.push(message);
      if (message.type.endsWith("/power")) {
        assert.equal(message.expected_standby, standby);
        assert.equal(message.confirm, true);
        current = !current;
        return { standby: current };
      }
      return { standby: current, power_control_available: true };
    } };
    await card._loadReceiverPower();
    assert.equal(card._node("receiver-panel").hidden, false);
    await card._changeReceiverPower();
    assert.equal(confirmations, 1);
    assert.equal(calls.filter((item) => item.type.endsWith("/power")).length, 1);
    assert.equal(card._node("receiver-power-state").textContent, current ? "In standby" : "On");
    assert.equal(card._node("receiver-power").disabled, false);
  }
});

test("power control cancels safely and disables an unverified action", async () => {
  let confirmed = false;
  const { card } = loadCard({ confirm() { return confirmed; } });
  const calls = [];
  card._config = { entry_id: "entry" };
  card._hass = { language: "en", async callWS(message) {
    calls.push(message);
    if (message.type.endsWith("/power")) throw Object.assign(new Error("uncertain"), { code: "receiver_uncertain" });
    return { standby: true, power_control_available: true };
  } };
  await card._changeReceiverPower();
  assert.equal(calls.filter((item) => item.type.endsWith("/power")).length, 0);
  assert.equal(card._node("receiver-power").disabled, false);
  confirmed = true;
  await card._changeReceiverPower();
  assert.equal(card._node("receiver-power").disabled, true);
  assert.match(card._node("receiver-power-state").textContent, /not verified/i);
});

test("standalone power control stays hidden without its separate opt-in", async () => {
  const { card } = loadCard();
  card._config = { entry_id: "entry" };
  card._hass = { language: "en", async callWS() {
    return { standby: false, control_available: true, power_control_available: false };
  } };
  await card._loadReceiverPower();
  assert.equal(card._node("receiver-panel").hidden, true);
  assert.equal(card._node("receiver-power").disabled, true);
});

test("receiver wake cancellation and expired events do not send a switch", async () => {
  const { card } = loadCard({ confirm() { return false; } });
  const calls = [];
  card._config = { entry_id: "entry" };
  card._hass = { language: "en", async callWS(message) {
    calls.push(message);
    return { standby: true, control_available: true };
  } };
  const now = Math.floor(Date.now() / 1000);
  const button = new Element("button");
  const notice = new Element("p");
  const event = { id: 1, sref: "service:", begin_timestamp: now - 60, end_timestamp: now + 60 };
  await card._switchReceiverChannel(event, "Station", button, notice);
  assert.equal(calls.length, 1);
  assert.equal(button.disabled, false);
  await card._switchReceiverChannel({ ...event, end_timestamp: now - 1 }, "Station", button, notice);
  assert.equal(calls.length, 1);
  assert.equal(button.disabled, true);
});

test("current and future programs use the same EPG timer action", async () => {
  const { card } = loadCard({ confirm() { return true; } });
  const calls = [];
  card._config = { entry_id: "entry" };
  card._hass = { language: "en", config: { time_zone: "UTC" }, async callWS(message) {
    calls.push(message);
    return { outcome: "created" };
  } };
  card._loadTimers = async () => {};
  const now = Math.floor(Date.now() / 1000);
  for (const [id, begin, end] of [[1, now - 60, now + 60], [2, now + 60, now + 120]]) {
    const event = { id, sref: "service:", title: "Program", timer_status: "none", begin_timestamp: begin, end_timestamp: end };
    const detail = card._timeline._eventCard(event, "available", false, true, false, true, "Station");
    const button = descendants(detail, (item) => item.textContent === "Create timer")[0];
    assert.ok(button);
    assert.equal(button["data-icon"], "timers");
    assert.equal(descendants(detail, (item) => item.textContent === "Start recording now").length, 0);
    await button.listeners.click();
    assert.equal(calls.at(-1).type, "vuplus_manager/timer/create");
    assert.equal(calls.at(-1).confirm, true);
    assert.equal(calls.at(-1).event_id, id);
  }
  assert.equal(calls.length, 2);
});

test("TMDB automatically loads one complete exact match and renders safe links", async () => {
  const { card } = loadCard();
  const calls = [];
  card._config = { entry_id: "entry" };
  card._hass = { language: "en", async callWS(message) {
    calls.push(message);
    if (message.type.endsWith("/search")) return { complete: true, matches: [
      { id: 1, title: "Another", year: "2000" },
      { id: 2, title: "Test", year: "2020" },
    ] };
    return { movie: { id: 2, title: "<Film>", year: "2020", overview: "<unsafe>", rating: 7.5, votes: 42, imdb_id: "tt1234567" } };
  } };
  const info = card._movieInfo("Test");
  const widget = info.createView();
  assert.equal(calls.length, 0);
  await info.load();
  assert.equal(calls.length, 2);
  assert.equal(calls[0].title, "Test");
  assert.equal(calls[1].movie_id, 2);
  assert.equal(descendants(widget, (item) => item.tagName === "strong")[0].textContent, "<Film> (2020)");
  assert.equal(descendants(widget, (item) => item.tagName === "p" && item.textContent === "<unsafe>").length, 1);
  const links = descendants(widget, (item) => item.tagName === "a");
  assert.deepEqual(links.map((item) => item.href), [
    "https://www.themoviedb.org/movie/2", "https://www.imdb.com/title/tt1234567/",
  ]);
  assert.deepEqual(links.map((item) => item.textContent), ["TMDB ↗", "IMDb ↗"]);
  assert.equal(descendants(widget, (item) => item.className === "tmdb-credit").length, 0);
  assert.doesNotMatch(visibleText(widget), /not endorsed or certified by TMDB/);
});

test("TMDB posters use only validated paths and show a useful error if loading fails", async () => {
  for (const [posterPath, expected] of [
    ["/safe_poster.jpg", "https://image.tmdb.org/t/p/w185/safe_poster.jpg"],
    [null, null],
    ["//attacker.example/poster.jpg", null],
    ["/../poster.jpg", null],
  ]) {
    const { card } = loadCard();
    card._config = { entry_id: "entry" };
    card._hass = { language: "en", async callWS(message) {
      if (message.type.endsWith("/search")) return { complete: true, matches: [{ id: 2, title: "Test" }] };
      return { movie: { id: 2, title: "Test", votes: 42, rating: 7.151, poster_path: posterPath } };
    } };
    const info = card._movieInfo("Test");
    const widget = info.createView();
    await info.load();
    const images = descendants(widget, (item) => item.tagName === "img");
    const poster = images.find((item) => item.src.startsWith("https://image.tmdb.org/"));
    assert.equal(poster?.src ?? null, expected);
    if (poster) {
      assert.equal(poster.referrerPolicy, "no-referrer");
      assert.match(visibleText(widget), /7\.2 \/ 10/);
      poster.listeners.error();
      assert.equal(poster.hidden, true);
      assert.match(visibleText(widget), /Could not load the movie poster/);
    }
  }
});

test("manager footer follows the TMDB option and survives status errors", async () => {
  const { card, nodes } = loadCard();
  let enabled = false;
  let fail = false;
  card.setConfig({ entry_id: "entry" });
  card._hass = { language: "en", config: { time_zone: "UTC" }, async callWS() {
    if (fail) throw new Error("offline");
    return { stale: false, tmdb_enabled: enabled };
  } };
  const footer = nodes.get("tmdb-footer");
  await card._loadStatus();
  assert.equal(footer.children.length, 0);
  enabled = true;
  await card._loadStatus();
  assert.equal(footer.children.length, 1);
  assert.equal(footer.children[0].tagName, "footer");
  assert.equal(descendants(footer, (item) => item.tagName === "img")[0].src, "/vuplus_manager/tmdb-logo.svg");
  assert.match(visibleText(footer), /not endorsed or certified by TMDB/);
  fail = true;
  await card._loadStatus();
  assert.equal(footer.children.length, 1);
  fail = false;
  enabled = false;
  await card._loadStatus();
  assert.equal(footer.children.length, 0);
});

test("standalone search footer follows the TMDB option on background refresh", async () => {
  const { registry } = loadCard();
  const card = new (registry.get("vuplus-search-card"))();
  let enabled = true;
  card.setConfig({ entry_id: "entry", bouquet: "bouquet:", query: "Film" });
  card.hass = { language: "en", config: { time_zone: "UTC" }, async callWS(message) {
    if (message.type.endsWith("/refresh")) return { available: true, stale: false };
    if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:", name: "Favorites" }] };
    if (message.type.endsWith("/epg/services")) return { services: [] };
    return { events: [], timers_stale: false, tmdb_enabled: enabled };
  } };
  await new Promise((resolve) => setImmediate(resolve));
  const root = card.shadowRoot.children[1];
  assert.equal(descendants(root, (item) => item.className === "tmdb-credit").length, 1);
  assert.match(visibleText(root), /not endorsed or certified by TMDB/);
  enabled = false;
  await card._load(true, true);
  assert.equal(descendants(root, (item) => item.className === "tmdb-credit").length, 0);
});

test("long descriptions remain available through the show-more control", async () => {
  const { card } = loadCard();
  const description = "A".repeat(220);
  const view = card._description(description);
  const paragraph = descendants(view, (item) => item.tagName === "p")[0];
  const toggle = descendants(view, (item) => item.tagName === "button")[0];
  assert.equal(paragraph["data-collapsed"], "true");
  toggle.listeners.click();
  assert.equal(paragraph["data-collapsed"], "false");
  assert.equal(toggle["aria-expanded"], "true");
  assert.equal(paragraph.textContent, description);
  toggle.listeners.click();
  assert.equal(paragraph["data-collapsed"], "true");
});

test("ambiguous or incomplete searches require a movie selection", async () => {
  for (const result of [
    { complete: true, matches: [{ id: 1, title: "Test" }, { id: 2, title: "Test" }] },
    { complete: false, matches: [{ id: 1, title: "Test" }] },
    { complete: true, matches: [{ id: 1, title: "Test sequel" }] },
  ]) {
    const { card } = loadCard();
    const calls = [];
    card._config = { entry_id: "entry" };
    card._hass = { language: "en", async callWS(message) {
      calls.push(message);
      if (message.type.endsWith("/search")) return result;
      return { movie: { id: message.movie_id, title: "Test", votes: 0 } };
    } };
    const info = card._movieInfo("Test");
    const widget = info.createView();
    await info.load();
    assert.equal(calls.length, 1);
    const choices = descendants(widget, (item) => item.type === "button" && item.textContent.startsWith("Test"));
    assert.equal(choices.length, result.matches.length);
    await choices[0].listeners.click();
    assert.equal(calls.length, 2);
  }
});

test("recording selection starts one shared lookup for both responsive views", async () => {
  const { card, nodes } = loadCard();
  const calls = [];
  card.setConfig({ entry_id: "entry" });
  card.hass = { language: "en", config: { time_zone: "UTC" }, async callWS(message) {
    calls.push(message);
    if (message.type.endsWith("/status")) return { stale: false, tmdb_enabled: true };
    if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
    if (message.type.endsWith("/timers/list")) return { timers: [], total: 0 };
    if (message.type.endsWith("/recordings/list")) return { recordings: [{ title: "Film", recording_time: 100 }], total: 1 };
    if (message.type.endsWith("/tmdb/search")) return { matches: [{ id: 2, title: "Film", year: "2020" }], complete: true };
    if (message.type.endsWith("/tmdb/details")) return { movie: { id: 2, title: "Film", votes: 0 } };
    return { folders: [], rules: [] };
  } };
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(calls.filter((message) => message.type.includes("/tmdb/")).length, 0);
  descendants(nodes.get("recordings"), (item) => item.className === "recording-row")[0].listeners.click();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(descendants(nodes.get("recording-detail"), (item) => item.className === "movie-info").length, 1);
  assert.equal(descendants(nodes.get("recordings"), (item) => item.textContent === "No TMDB rating available.").length, 1);
  assert.equal(descendants(nodes.get("recording-detail"), (item) => item.textContent === "No TMDB rating available.").length, 1);
  assert.equal(calls.filter((message) => message.type.includes("/tmdb/")).length, 2);
});

test("closing a recording prevents a pending search from requesting movie details", async () => {
  const { card, nodes } = loadCard();
  const calls = [];
  let resolveSearch;
  card.setConfig({ entry_id: "entry" });
  card.hass = { language: "en", config: { time_zone: "UTC" }, async callWS(message) {
    calls.push(message);
    if (message.type.endsWith("/status")) return { stale: false, tmdb_enabled: true };
    if (message.type.endsWith("/recordings/list")) return { recordings: [{ title: "Film", recording_time: 100 }], total: 1 };
    if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
    if (message.type.endsWith("/timers/list")) return { timers: [], total: 0 };
    if (message.type.endsWith("/tmdb/search")) return new Promise((resolve) => { resolveSearch = resolve; });
    return { folders: [], rules: [] };
  } };
  await new Promise((resolve) => setImmediate(resolve));
  const row = descendants(nodes.get("recordings"), (item) => item.className === "recording-row")[0];
  row.listeners.click();
  row.listeners.click();
  resolveSearch({ complete: true, matches: [{ id: 2, title: "Film" }] });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(calls.filter((message) => message.type.endsWith("/tmdb/search")).length, 1);
  assert.equal(calls.filter((message) => message.type.endsWith("/tmdb/details")).length, 0);
});

test("EPG details load only the individually opened event", async () => {
  const { card, nodes } = loadCard();
  const calls = [];
  card.setConfig({ entry_id: "entry" });
  card._hass = { language: "en", config: { time_zone: "UTC" }, async callWS(message) {
    calls.push(message);
    return message.type.endsWith("/search")
      ? { matches: [], complete: true } : { movie: { id: 1, title: "Film", votes: 0 } };
  } };
  card._tmdbEnabled = true;
  const event = { title: "Film", sref: "s:", id: 1, begin_timestamp: 100, end_timestamp: 1900 };
  card._appendEvent("events", event, false, "Film", false);
  const details = descendants(nodes.get("events"), (item) => item.tagName === "details")[0];
  assert.equal(calls.length, 0);
  details.open = true;
  await details.listeners.toggle();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(calls.length, 1);
  await details.listeners.toggle();
  assert.equal(calls.length, 1);
  const program = card._timeline._eventCard(event, "available", false, false, false);
  assert.equal(calls.length, 1);
  const groupDetails = descendants(program, (item) => item.tagName === "details")[0];
  groupDetails.open = true;
  groupDetails.listeners.toggle();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(calls.length, 2);
  card._timeline._eventCard(event, "available", false, false, false, true);
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(calls.length, 3);
});

test("search card preserves selected TMDB details during background refresh", async () => {
  const { registry } = loadCard();
  const card = new (registry.get("vuplus-search-card"))();
  const calls = [];
  const now = Math.floor(Date.now() / 1000);
  const event = { id: 1, sref: "s:", title: "Film", begin_timestamp: now + 3600, end_timestamp: now + 5400, timer_status: "none" };
  card.setConfig({ entry_id: "entry", bouquet: "bouquet:", query: "Film" });
  card.hass = { language: "en", config: { time_zone: "UTC" }, async callWS(message) {
    calls.push(message);
    if (message.type.endsWith("/refresh")) return { available: true, stale: false };
    if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:", name: "Favorites" }] };
    if (message.type.endsWith("/epg/services")) return { services: [{ ref: "s:", name: "Station" }] };
    if (message.type.endsWith("/epg/search")) return { events: [event], timers_stale: false, tmdb_enabled: true };
    if (message.type.endsWith("/tmdb/search")) return { matches: [{ id: 2, title: "Film", year: "2020" }], complete: true };
    return { movie: { id: 2, title: "Film", votes: 0 } };
  } };
  await new Promise((resolve) => setImmediate(resolve));
  const root = card.shadowRoot.children[1];
  const widget = descendants(root, (item) => item.className === "movie-info")[0];
  assert.equal(calls.filter((message) => message.type.includes("/tmdb/")).length, 0);
  const wrapper = widget.parentNode;
  wrapper.open = true;
  wrapper.listeners.toggle();
  await new Promise((resolve) => setImmediate(resolve));
  await card._load(true, true);
  assert.equal(descendants(root, (item) => item.className === "movie-info")[0], widget);
  assert.equal(descendants(widget, (item) => item.textContent === "No TMDB rating available.").length, 1);
  assert.equal(calls.filter((message) => message.type.includes("/tmdb/")).length, 2);
});

test("card picker and visual editor select the configured integration", async () => {
  const browser = { confirm() { return true; } };
  const { Card } = loadCard(browser);
  assert.equal(browser.customCards.find((entry) => entry.type === "vuplus-manager-card").name, "Vu+ Manager");
  const hass = {
    language: "de",
    async callWS(message) {
      assert.equal(message.type, "config_entries/get");
      assert.equal(message.domain, "vuplus_manager");
      return [{ entry_id: "one", title: "Receiver" }];
    },
  };
  assert.equal((await Card.getStubConfig(hass)).entry_id, "one");
  const editor = Card.getConfigElement();
  editor.setConfig({ type: "custom:vuplus-manager-card", grid_options: { columns: 6 } });
  editor.hass = hass;
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(editor.lastEvent.type, "config-changed");
  assert.equal(editor.lastEvent.detail.config.entry_id, "one");
  assert.equal(editor.lastEvent.detail.config.grid_options.columns, 6);
});

test("search card editor loads TV bouquets and saves a channel selection", async () => {
  const { registry } = loadCard();
  const editor = new (registry.get("vuplus-search-card-editor"))();
  editor.setConfig({ type: "custom:vuplus-search-card", entry_id: "entry", bouquet: "bouquet:", query: "News" });
  editor.hass = { language: "en", async callWS(message) {
    if (message.type === "config_entries/get") return [{ entry_id: "entry", title: "Receiver" }];
    if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:", name: "Favorites" }] };
    if (message.type.endsWith("/epg/services")) return { services: [{ ref: "one:", name: "One" }, { ref: "two:", name: "Two" }] };
    throw new Error("Unexpected request");
  } };
  await new Promise((resolve) => setImmediate(resolve));
  const labels = editor.shadowRoot.children.flatMap((root) => descendants(root, (item) => item.className === "service"));
  const one = labels.find((label) => label.children[1]?.textContent === "One");
  assert.equal(one.children[0].checked, true);
  one.children[0].checked = false;
  one.children[0].listeners.change();
  assert.deepEqual([...editor.lastEvent.detail.config.services], ["two:"]);
  assert.equal(editor.lastEvent.detail.config.query, "News");
});

test("search card groups filtered future title matches and guards timer actions", async () => {
  let confirmed = false;
  let prompt;
  const { registry } = loadCard({ confirm(message) { prompt = message; return confirmed; } });
  const card = new (registry.get("vuplus-search-card"))();
  const now = Math.floor(Date.now() / 1000);
  const token = "a".repeat(64);
  const calls = [];
  let created = false;
  let stale = false;
  const events = [
    { id: 2, sref: "one:", title: "News later", begin_timestamp: now + 3 * 86400, end_timestamp: now + 3 * 86400 + 1800, timer_status: "active", timer_delete_token: token,
      timer_delete_details: { name: "Actual timer", begin: now + 3 * 86400 - 300, end: now + 3 * 86400 + 2400 } },
    { id: 1, sref: "one:", title: "News today", begin_timestamp: now + 3600, end_timestamp: now + 5400, timer_status: "none", timer_create_available: true },
    { id: 3, sref: "two:", title: "News elsewhere", begin_timestamp: now + 3600, end_timestamp: now + 5400, timer_status: "none" },
    { id: 4, sref: "one:", title: "Sport", shortdesc: "News", begin_timestamp: now + 3600, end_timestamp: now + 5400, timer_status: "none" },
    { id: 5, sref: "one:", title: "News old", begin_timestamp: now - 60, end_timestamp: now + 60, timer_status: "none" },
    { id: 6, sref: "one:", title: "News far away", begin_timestamp: now + 9 * 86400, end_timestamp: now + 9 * 86400 + 60, timer_status: "none" },
  ];
  card.setConfig({ entry_id: "entry", bouquet: "bouquet:", query: "news", services: ["one:"] });
  card.hass = { language: "en", config: { time_zone: "UTC" }, async callWS(message) {
    calls.push(message);
    if (message.type.endsWith("/refresh")) return { available: true, stale: false };
    if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:", name: "Favorites" }] };
    if (message.type.endsWith("/epg/services")) return { services: [{ ref: "one:", name: "One" }, { ref: "two:", name: "Two" }] };
    if (message.type.endsWith("/epg/search")) return { timers_stale: stale, events: events.map((event) =>
      event.id === 1 && created ? { ...event, timer_status: "active", timer_delete_token: token,
        timer_delete_details: { name: "Actual timer", begin: now + 3300, end: now + 6000 } } : event) };
    if (message.type.endsWith("/timer/create")) { created = true; return { outcome: "created" }; }
    if (message.type.endsWith("/timer/manage")) return { outcome: "deleted" };
    throw new Error("Unexpected request");
  } };
  await new Promise((resolve) => setImmediate(resolve));
  let root = card.shadowRoot.children[1];
  assert.equal(descendants(root, (item) => item.tagName === "h3").length, 2);
  assert.deepEqual(descendants(root, (item) => item.tagName === "strong").map((item) => item.textContent), ["News today", "News later"]);
  let create = descendants(root, (item) => item.type === "button" && item.textContent === "Create timer")[0];
  await create.listeners.click();
  assert.equal(calls.filter((item) => item.type.endsWith("/timer/create")).length, 0);
  confirmed = true;
  await create.listeners.click();
  const request = calls.find((item) => item.type.endsWith("/timer/create"));
  assert.equal(request.query, "news");
  assert.equal(request.confirm, true);
  root = card.shadowRoot.children[1];
  const deletes = descendants(root, (item) => item.type === "button" && item.textContent === "Remove timer");
  assert.equal(deletes.length, 2);
  await deletes[0].listeners.click();
  const deletion = calls.find((item) => item.type.endsWith("/timer/manage"));
  assert.equal(deletion.token, token);
  assert.equal(deletion.epg_event.id, 1);
  assert.equal(deletion.epg_event.begin_timestamp, now + 3600);
  const format = (timestamp) => new Intl.DateTimeFormat("en", {
    dateStyle: "short", timeStyle: "short", timeZone: "UTC",
  }).format(new Date(timestamp * 1000));
  assert.ok(prompt.includes("Actual timer"));
  assert.ok(prompt.includes("One"));
  assert.ok(prompt.includes(format(now + 3300)));
  assert.ok(prompt.includes(format(now + 6000)));
  stale = true;
  root = card.shadowRoot.children[1];
  await descendants(root, (item) => item.type === "button" && item.textContent === "Refresh")[0].listeners.click();
  root = card.shadowRoot.children[1];
  assert.equal(descendants(root, (item) => item.type === "button" && item.textContent === "Remove timer").length, 0);
  assert.equal(calls.filter((item) => item.type.endsWith("/refresh")).length, 1);
  card.setConfig({ entry_id: "entry", bouquet: "bouquet:", query: "news", days: 0, services: ["one:"] });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(descendants(card.shadowRoot.children[1], (item) => item.tagName === "strong").length, 3);
});

test("search card does not offer deletion without valid timer details", async () => {
  const { registry } = loadCard();
  const card = new (registry.get("vuplus-search-card"))();
  const now = Math.floor(Date.now() / 1000);
  const common = { sref: "one:", begin_timestamp: now + 3600, end_timestamp: now + 7200,
    timer_status: "active", timer_delete_token: "a".repeat(64) };
  card.setConfig({ entry_id: "entry", bouquet: "bouquet:", query: "news" });
  card.hass = { language: "en", config: { time_zone: "UTC" }, async callWS(message) {
    if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:" }] };
    if (message.type.endsWith("/epg/services")) return { services: [{ ref: "one:", name: "One" }] };
    return { timers_stale: false, events: [
      { ...common, id: 1, title: "News without details" },
      { ...common, id: 2, title: "News invalid details", timer_delete_details: { name: "Timer", begin: now + 7200, end: now + 3600 } },
    ] };
  } };
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(descendants(card.shadowRoot.children[1], (item) => item.textContent === "Remove timer").length, 0);
});

test("search card discards responses from an earlier configuration", async () => {
  const { registry } = loadCard();
  const card = new (registry.get("vuplus-search-card"))();
  const now = Math.floor(Date.now() / 1000);
  let finish;
  const event = { id: 1, sref: "one:", begin_timestamp: now + 3600, end_timestamp: now + 7200, timer_status: "none" };
  card.setConfig({ entry_id: "entry", bouquet: "bouquet:", query: "old" });
  card.hass = { config: { time_zone: "UTC" }, async callWS(message) {
    if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:" }] };
    if (message.type.endsWith("/epg/services")) return { services: [{ ref: "one:", name: "One" }] };
    if (message.query === "old") return new Promise((resolve) => { finish = resolve; });
    return { events: [{ ...event, title: "New" }], timers_stale: false };
  } };
  await new Promise((resolve) => setImmediate(resolve));
  card.setConfig({ entry_id: "entry", bouquet: "bouquet:", query: "new" });
  await new Promise((resolve) => setImmediate(resolve));
  finish({ events: [{ ...event, title: "Old" }], timers_stale: false });
  await new Promise((resolve) => setImmediate(resolve));
  assert.deepEqual(descendants(card.shadowRoot.children[1], (item) => item.tagName === "strong").map((item) => item.textContent), ["New"]);
});

test("search card hides actions after an uncertain timer response", async () => {
  const { registry } = loadCard({ confirm() { return true; } });
  const card = new (registry.get("vuplus-search-card"))();
  const now = Math.floor(Date.now() / 1000);
  const event = { id: 1, sref: "one:", title: "News", begin_timestamp: now + 3600, end_timestamp: now + 7200,
    timer_status: "none", timer_create_available: true };
  card.setConfig({ entry_id: "entry", bouquet: "bouquet:", query: "news", days: 0 });
  card.hass = { config: { time_zone: "UTC" }, async callWS(message) {
    if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:" }] };
    if (message.type.endsWith("/epg/services")) return { services: [{ ref: "one:", name: "One" }] };
    if (message.type.endsWith("/epg/search")) return { timers_stale: false, events: [event] };
    throw Object.assign(new Error("timeout"), { code: "timer_uncertain" });
  } };
  await new Promise((resolve) => setImmediate(resolve));
  const root = card.shadowRoot.children[1];
  await descendants(root, (item) => item.textContent === "Create timer")[0].listeners.click();
  assert.equal(descendants(card.shadowRoot.children[1], (item) => item.textContent === "Create timer").length, 0);
  assert.ok(descendants(card.shadowRoot.children[1], (item) => /uncertain/.test(item.textContent)).length);
});

test("search card refuses timer actions after the program starts", async () => {
  const { registry } = loadCard({ confirm() { throw new Error("Must not confirm an expired event"); } });
  const card = new (registry.get("vuplus-search-card"))();
  const now = Math.floor(Date.now() / 1000);
  const event = { id: 1, sref: "one:", title: "News", begin_timestamp: now + 60,
    end_timestamp: now + 3600, timer_status: "none", timer_create_available: true };
  const calls = [];
  card.setConfig({ entry_id: "entry", bouquet: "bouquet:", query: "news" });
  card.hass = { config: { time_zone: "UTC" }, async callWS(message) {
    calls.push(message.type);
    if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:" }] };
    if (message.type.endsWith("/epg/services")) return { services: [{ ref: "one:", name: "One" }] };
    if (message.type.endsWith("/epg/search")) return { timers_stale: false, events: [event] };
    throw new Error("Unexpected timer action");
  } };
  await new Promise((resolve) => setImmediate(resolve));
  const button = descendants(card.shadowRoot.children[1], (item) => item.textContent === "Create timer")[0];
  event.begin_timestamp = now - 1;
  await button.listeners.click();
  assert.equal(calls.some((type) => type.endsWith("/timer/create")), false);
  assert.ok(descendants(card.shadowRoot.children[1], (item) => /has started/.test(item.textContent)).length);
});

test("search card previews descriptions and expands only when there is more to read", async () => {
  const { registry } = loadCard();
  const card = new (registry.get("vuplus-search-card"))();
  const now = Math.floor(Date.now() / 1000);
  const common = { sref: "one:", begin_timestamp: now + 3600, end_timestamp: now + 7200, timer_status: "none" };
  const events = [
    { ...common, id: 1, title: "News A", shortdesc: "First line", longdesc: "Full details <script>not markup</script>" },
    { ...common, id: 2, title: "News B", shortdesc: "Short" },
    { ...common, id: 3, title: "News C", longdesc: "A long single line" },
    { ...common, id: 4, title: "News D" },
    { ...common, id: 5, title: "News E", shortdesc: "News E", longdesc: "News E" },
    { ...common, id: 6, title: "News F", shortdesc: "Same text", longdesc: "Same text" },
    { ...common, id: 7, title: "News G", shortdesc: "Preview", longdesc: "Preview\nMore information" },
  ];
  card.setConfig({ entry_id: "entry", bouquet: "bouquet:", query: "news" });
  card.hass = { language: "en", config: { time_zone: "UTC" }, async callWS(message) {
    if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:" }] };
    if (message.type.endsWith("/epg/services")) return { services: [{ ref: "one:", name: "One" }] };
    if (message.type.endsWith("/epg/search")) return { timers_stale: false, events };
    throw new Error("Unexpected request");
  } };
  await new Promise((resolve) => setImmediate(resolve));
  const rows = descendants(card.shadowRoot.children[1], (item) => item.tagName === "li");
  const find = (row, cls) => descendants(row, (item) => item.className === cls);
  const preview = find(rows[0], "description-preview")[0];
  const full = find(rows[0], "description-full")[0];
  const toggle = find(rows[0], "description-toggle")[0];
  assert.equal(preview.textContent, "First line");
  assert.equal(full.hidden, true);
  assert.equal(toggle.hidden, false);
  toggle.listeners.click();
  assert.equal(preview.hidden, true);
  assert.equal(full.hidden, false);
  assert.equal(full.textContent, "First line\n\nFull details <script>not markup</script>");
  assert.equal(toggle["aria-expanded"], "true");
  card._render();
  const rerendered = descendants(card.shadowRoot.children[1], (item) => item.className === "description-full")[0];
  assert.equal(rerendered.hidden, false);
  const rowsAfter = descendants(card.shadowRoot.children[1], (item) => item.tagName === "li");
  assert.equal(find(rowsAfter[1], "description-toggle")[0].hidden, true);
  assert.equal(find(rowsAfter[3], "description-preview").length, 0);
  assert.equal(find(rowsAfter[4], "description-preview").length, 0);
  assert.equal(find(rowsAfter[5], "description-full")[0].textContent, "Same text");
  assert.equal(find(rowsAfter[5], "description-toggle")[0].hidden, true);
  assert.equal(find(rowsAfter[6], "description-full")[0].textContent, "Preview\nMore information");
  assert.equal(find(rowsAfter[6], "description-toggle")[0].hidden, false);
  const clipped = find(rowsAfter[2], "description-preview")[0];
  clipped.clientWidth = 50;
  clipped.scrollWidth = 100;
  card._updateDescriptions();
  assert.equal(find(rowsAfter[2], "description-toggle")[0].hidden, false);
  clipped.clientWidth = 200;
  card._updateDescriptions();
  assert.equal(find(rowsAfter[2], "description-toggle")[0].hidden, true);
});

test("search card observes description resizing and releases observers", async () => {
  const observers = [];
  class ResizeObserver {
    constructor(callback) { this.callback = callback; this.targets = []; observers.push(this); }
    observe(target) { this.targets.push(target); }
    disconnect() { this.disconnected = true; }
  }
  const { registry } = loadCard({ confirm() { return true; }, ResizeObserver });
  const card = new (registry.get("vuplus-search-card"))();
  const now = Math.floor(Date.now() / 1000);
  card.setConfig({ entry_id: "entry", bouquet: "bouquet:", query: "news" });
  card.hass = { language: "en", config: { time_zone: "UTC" }, async callWS(message) {
    if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:" }] };
    if (message.type.endsWith("/epg/services")) return { services: [{ ref: "one:", name: "One" }] };
    return { timers_stale: false, events: [{ sref: "one:", id: 1, title: "News", shortdesc: "Description",
      begin_timestamp: now + 3600, end_timestamp: now + 7200, timer_status: "none" }] };
  } };
  await new Promise((resolve) => setImmediate(resolve));
  const observer = observers.at(-1);
  assert.equal(observer.targets.length, 1);
  const preview = descendants(card.shadowRoot.children[1], (item) => item.className === "description-preview")[0];
  const toggle = descendants(card.shadowRoot.children[1], (item) => item.className === "description-toggle")[0];
  preview.clientWidth = 40;
  preview.scrollWidth = 80;
  observer.callback();
  assert.equal(toggle.hidden, false);
  card._render();
  assert.equal(observer.disconnected, true);
  card.disconnectedCallback();
  assert.equal(observers.at(-1).disconnected, true);
});

test("search card refreshes in the background and preserves expanded details and focus", async () => {
  let interval;
  const cancelled = [];
  let intervals = 0;
  const browser = {
    confirm() { return true; },
    setInterval(callback, delay) { intervals += 1; interval = { callback, delay }; return 23; },
    clearInterval(id) { cancelled.push(id); },
  };
  const { registry } = loadCard(browser);
  const card = new (registry.get("vuplus-search-card"))();
  const now = Math.floor(Date.now() / 1000);
  let finish;
  let refreshed = false;
  const calls = [];
  const event = { sref: "one:", id: 1, title: "News", shortdesc: "First line", longdesc: "More details",
    begin_timestamp: now + 3600, end_timestamp: now + 7200, timer_status: "none", timer_create_available: true };
  card.setConfig({ entry_id: "entry", bouquet: "bouquet:", query: "news" });
  card.hass = { language: "en", config: { time_zone: "UTC" }, async callWS(message) {
    calls.push(message.type);
    if (message.type.endsWith("/refresh")) return new Promise((resolve) => { finish = resolve; });
    if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:" }] };
    if (message.type.endsWith("/epg/services")) return { services: [{ ref: "one:", name: "One" }] };
    if (message.type.endsWith("/epg/search")) return { timers_stale: false, events: [
      refreshed ? { ...event, longdesc: "Updated details", timer_status: "active", timer_create_available: false } : event,
    ] };
    throw new Error("Unexpected request");
  } };
  await new Promise((resolve) => setImmediate(resolve));
  card.connectedCallback();
  card.connectedCallback();
  assert.equal(intervals, 1);
  assert.equal(interval.delay, 300000);
  const shell = card.shadowRoot.children[1];
  const toggle = descendants(shell, (item) => item.className === "description-toggle")[0];
  toggle.listeners.click();
  card.shadowRoot.activeElement = toggle;
  const pending = interval.callback();
  assert.equal(card.shadowRoot.children[1], shell);
  assert.equal(descendants(shell, (item) => item.className === "description-full")[0].hidden, false);
  assert.equal(descendants(shell, (item) => item.textContent === "Create timer")[0].disabled, true);
  refreshed = true;
  finish({ available: true, stale: false });
  await pending;
  assert.equal(card.shadowRoot.children[1], shell);
  const full = descendants(shell, (item) => item.className === "description-full")[0];
  assert.equal(full.hidden, false);
  assert.match(full.textContent, /Updated details/);
  assert.equal(descendants(shell, (item) => item.className === "description-toggle")[0].focused, true);
  assert.equal(descendants(shell, (item) => item.textContent === "Create timer").length, 0);
  assert.equal(calls.filter((type) => type.endsWith("/refresh")).length, 1);
  card._busy = true;
  await interval.callback();
  assert.equal(calls.filter((type) => type.endsWith("/refresh")).length, 1);
  card._busy = false;
  card.disconnectedCallback();
  assert.deepEqual(cancelled, [23]);
});

test("search card discards background responses after disconnect", async () => {
  let interval;
  let finish;
  const { registry } = loadCard({
    confirm() { return true; },
    setInterval(callback) { interval = callback; return 7; },
    clearInterval() {},
  });
  const card = new (registry.get("vuplus-search-card"))();
  card.setConfig({ entry_id: "entry", bouquet: "bouquet:", query: "news" });
  card.hass = { language: "en", config: { time_zone: "UTC" }, async callWS(message) {
    if (message.type.endsWith("/refresh")) return new Promise((resolve) => { finish = resolve; });
    if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:" }] };
    if (message.type.endsWith("/epg/services")) return { services: [{ ref: "one:", name: "One" }] };
    if (message.type.endsWith("/epg/search")) return { timers_stale: false, events: [] };
    throw new Error("Unexpected request");
  } };
  await new Promise((resolve) => setImmediate(resolve));
  card.connectedCallback();
  const pending = interval();
  const shell = card.shadowRoot.children[1];
  card.disconnectedCallback();
  finish({ available: true, stale: false });
  await pending;
  assert.equal(card.shadowRoot.children[1], shell);
  assert.equal(card._loaded, false);
  assert.equal(card._loading, false);
});

test("background search refresh reports failure, blocks stale actions and recovers", async () => {
  let interval;
  let fail = true;
  const browser = {
    confirm() { return true; },
    setInterval(callback) { interval = callback; return 42; },
    clearInterval() {},
  };
  const { registry } = loadCard(browser);
  const card = new (registry.get("vuplus-search-card"))();
  const now = Math.floor(Date.now() / 1000);
  const event = { sref: "one:", id: 1, title: "News", begin_timestamp: now + 3600,
    end_timestamp: now + 7200, timer_status: "none", timer_create_available: true };
  card.setConfig({ entry_id: "entry", bouquet: "bouquet:", query: "news" });
  card.hass = { language: "en", config: { time_zone: "UTC" }, async callWS(message) {
    if (message.type.endsWith("/refresh")) {
      if (fail) throw new Error("offline");
      return { available: true, stale: false };
    }
    if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "bouquet:" }] };
    if (message.type.endsWith("/epg/services")) return { services: [{ ref: "one:", name: "One" }] };
    if (message.type.endsWith("/epg/search")) return { timers_stale: false, events: [event] };
    throw new Error("Unexpected request");
  } };
  await new Promise((resolve) => setImmediate(resolve));
  card.connectedCallback();
  await interval();
  let root = card.shadowRoot.children[1];
  assert.equal(descendants(root, (item) => item.tagName === "strong")[0].textContent, "News");
  assert.ok(descendants(root, (item) => /could not load program search/i.test(item.textContent)).length);
  assert.equal(descendants(root, (item) => item.textContent === "Create timer").length, 0);
  fail = false;
  await interval();
  root = card.shadowRoot.children[1];
  assert.equal(descendants(root, (item) => /could not load program search/i.test(item.textContent)).length, 0);
  assert.equal(descendants(root, (item) => item.textContent === "Create timer").length, 1);
  card.disconnectedCallback();
});

test("visual editor preserves existing configuration and reports discovery errors", async () => {
  const { Card } = loadCard();
  const editor = Card.getConfigElement();
  editor.setConfig({ type: "custom:vuplus-manager-card", entry_id: "existing", custom: true });
  let available = false;
  editor.hass = { language: "en", async callWS() {
    if (!available) throw new Error("offline");
    return [{ entry_id: "new", title: "Receiver" }];
  } };
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(editor.lastEvent, undefined);
  assert.match(editor.shadowRoot.children.map((node) => node.textContent).join(" "), /Could not load/);
  available = true;
  editor.shadowRoot.children.at(-1).listeners.click();
  await new Promise((resolve) => setImmediate(resolve));
  const select = editor.shadowRoot.children[1].children[0];
  assert.equal(select.value, "existing");
  select.value = "new";
  select.listeners.change();
  assert.equal(editor.lastEvent.detail.config.entry_id, "new");
  assert.equal(editor.lastEvent.detail.config.custom, true);
});

test("card editor handles absent and multiple integrations without guessing", async () => {
  const { Card } = loadCard();
  let entries = [];
  const hass = { language: "de", async callWS() { return entries; } };
  assert.equal((await Card.getStubConfig(hass)).entry_id, undefined);
  const editor = Card.getConfigElement();
  editor.setConfig({ type: "custom:vuplus-manager-card" });
  editor.hass = hass;
  await new Promise((resolve) => setImmediate(resolve));
  assert.match(editor.shadowRoot.children[2].textContent, /Keine Vu\+ Manager-Integration/);
  assert.equal(editor.lastEvent, undefined);
  entries = [{ entry_id: "one", title: "First" }, { entry_id: "two", title: "Second" }];
  assert.equal((await Card.getStubConfig(hass)).entry_id, undefined);
});

test("section tabs retain inputs and results and support roving keyboard focus", () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  assert.equal(nodes.get("panel-epg").hidden, false);
  assert.equal(nodes.get("panel-timers").hidden, true);
  assert.equal(nodes.get("epg-panel-program").hidden, false);
  assert.equal(nodes.get("epg-tab-program")["aria-selected"], "true");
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
  assert.ok(card._layout.epgNavigation().indexOf("epg-tab-program") < card._layout.epgNavigation().indexOf("epg-tab-search"));
  nodes.get("epg-tab-program").listeners.keydown({ key: "ArrowRight", preventDefault() {} });
  assert.equal(nodes.get("epg-tab-search").focused, true);
  assert.equal(nodes.get("epg-panel-search").hidden, false);
  nodes.get("epg-tab-search").listeners.keydown({ key: "Home", preventDefault() {} });
  assert.equal(nodes.get("epg-panel-program").hidden, false);
  nodes.get("tab-epg").listeners.keydown({ key: "ArrowLeft", preventDefault() {} });
  assert.equal(nodes.get("panel-autotimer").hidden, false);
  card._renderShell();
  assert.equal(nodes.get("panel-autotimer").hidden, false);
  assert.equal(nodes.get("epg-panel-program").hidden, false);
});

test("card allows text selection even when the dashboard disables it", () => {
  const { card } = loadCard();
  const hostRule = card._layout.styles().match(/:host\s*\{([^}]+)\}/)[1];
  assert.match(hostRule, /(?:^|;)\s*-webkit-user-select:\s*text\s*;/);
  assert.match(hostRule, /(?:^|;)\s*user-select:\s*text\s*;/);
});

test("EPG intervals use the requested local dates and 24-hour times", () => {
  const { card } = loadCard();
  card._hass = { language: "en", config: { time_zone: "Europe/Berlin" } };
  /** Convert a UTC test instant to Unix seconds. */
  const seconds = (value) => Date.parse(value) / 1000;
  assert.equal(card._formatEventInterval(seconds("2026-12-03T11:05:00Z"), seconds("2026-12-03T12:51:00Z")), "03.12.26: 12:05 - 13:51");
  assert.equal(card._formatEventInterval(seconds("2026-12-03T22:30:00Z"), seconds("2026-12-03T23:25:00Z")), "03.12.26 23:30 - 04.12.26 00:25");
  assert.equal(card._formatEventInterval(seconds("2026-03-29T00:30:00Z"), seconds("2026-03-29T01:30:00Z")), "29.03.26: 01:30 - 03:30");
  assert.equal(card._formatEventInterval(seconds("2026-12-31T22:30:00Z"), seconds("2026-12-31T23:30:00Z")), "31.12.26 23:30 - 01.01.27 00:30");
});

test("compact program details retain the end date across midnight", () => {
  const { card } = loadCard();
  card._hass = { language: "de", config: { time_zone: "Europe/Berlin" } };
  const start = Date.parse("2026-12-03T22:30:00Z") / 1000;
  assert.equal(card._formatProgramDetailInterval(start, start + 1800), "Do., 03.12. · 23:30 – Fr., 04.12. · 00:00");
  assert.equal(card._formatProgramDetailInterval(start, start + 1200), "Do., 03.12. · 23:30 – 23:50");
});

test("date formatters are reused and refreshed when language or time zone changes", () => {
  const calls = [];
  const intl = { DateTimeFormat: function(locale, options) {
    calls.push({ locale, timeZone: options.timeZone });
    return new Intl.DateTimeFormat(locale, options);
  } };
  const { card } = loadCard(undefined, intl);
  card._hass = { language: "en", config: { time_zone: "UTC" } };
  const instant = Date.parse("2026-12-03T11:05:00Z") / 1000;
  for (let i = 0; i < 10; i++) {
    card._formatDate(instant);
    card._formatLocalInput(instant);
    card._formatEventInterval(instant, instant + 3600);
  }
  assert.equal(calls.length, 3);
  card._hass = { language: "en", config: { time_zone: "Europe/Berlin" } };
  assert.equal(card._formatLocalInput(instant), "2026-12-03T12:05");
  assert.equal(card._formatEventInterval(instant, instant + 3600), "03.12.26: 12:05 - 13:05");
  card._formatDate(instant);
  assert.equal(calls.length, 6);
  card._hass = { language: "de", config: { time_zone: "Europe/Berlin" } };
  card._formatDate(instant);
  assert.equal(calls.length, 7);
  assert.equal(calls.at(-1).locale, "de");
});

test("EPG reports missing bouquets and current-program load errors", async () => {
  for (const hasBouquet of [false, true]) {
    const { card, nodes } = loadCard();
    const requests = [];
    card.setConfig({ entry_id: "entry" });
    card.hass = {
      config: { time_zone: "UTC" },
      async callWS(message) {
        requests.push(message);
        if (message.type.endsWith("/status")) return { stale: false };
        if (message.type.endsWith("/epg/bouquets")) return { bouquets: hasBouquet ? [{ ref: "one:", name: "One" }] : [] };
        if (message.type.endsWith("/epg/services")) return { services: [] };
        if (message.type.endsWith("/epg/current")) throw new Error("offline");
        if (message.type.endsWith("/timers/list")) return { timers: [], total: 0 };
        if (message.type.endsWith("/recordings/list")) return { recordings: [], total: 0 };
        return { folders: [], rules: [] };
      },
    };
    await new Promise((resolve) => setImmediate(resolve));
    assert.match(nodes.get("browse-message").textContent, hasBouquet ? /Could not load/ : /No bouquets/);
    assert.equal(requests.filter((message) => message.type.endsWith("/epg/current")).length, hasBouquet ? 1 : 0);
    assert.equal(nodes.get("browse-events").children.length, 0);
  }
});

test("radio EPG browsing follows the server option, stays read-only and discards stale results", async () => {
  const { card, nodes } = loadCard();
  const requests = [];
  let radioEnabled = true;
  let radioBrowseCount = 0;
  let resolveRadio;
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      requests.push(message);
      if (message.type.endsWith("/status")) return { stale: false, radio_enabled: radioEnabled };
      if (message.type.endsWith("/epg/bouquets")) {
        return { bouquets: message.kind === "radio" ? [{ ref: "radio:", name: "Radio" }] : [{ ref: "tv:", name: "TV" }] };
      }
      if (message.type.endsWith("/epg/services")) return { services: [{ ref: "tv-service:", name: "TV station" }] };
      if (message.type.endsWith("/epg/current")) {
        if (message.kind === "radio") {
          radioBrowseCount += 1;
          if (radioBrowseCount > 1) return new Promise((resolve) => { resolveRadio = resolve; });
          return {
            start: 100, end: 7300, timers_stale: false, timer_create_available: true,
            programs: [],
          };
        }
        return {
          start: 100, end: 7300, timers_stale: false, timer_create_available: false,
          programs: [{ service: { ref: "tv-service:", name: "TV station" }, current: null, current_status: "incomplete", next: null, next_status: "incomplete" }],
        };
      }
      if (message.type.endsWith("/timers/list")) return { timers: [], total: 0 };
      if (message.type.endsWith("/recordings/list")) return { recordings: [], total: 0 };
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(nodes.get("browse-kind-control").hidden, false);
  assert.equal(nodes.get("manual-bouquet").value, "tv:");
  assert.equal(nodes.get("manual-service").children[1].textContent, "TV station");

  nodes.get("browse-kind").value = "radio";
  await nodes.get("browse-kind").listeners.change();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(requests.filter((item) => item.type.endsWith("/epg/current")).at(-1).kind, "radio");
  assert.equal(nodes.get("browse-message").textContent.includes("Radio EPG data is not verified"), true);
  assert.equal(nodes.get("manual-bouquet").value, "tv:");
  assert.equal(requests.filter((item) => item.type.endsWith("/epg/bouquets") && item.kind === "radio").length, 1);
  const pendingRadioBrowse = card._browse();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(typeof resolveRadio, "function");

  radioEnabled = false;
  await card._loadStatus();
  await new Promise((resolve) => setImmediate(resolve));
  resolveRadio({
    start: 100, end: 7300, timers_stale: false, timer_create_available: true,
    programs: [{ service: { ref: "old-radio:", name: "Old radio" }, current: null, current_status: "incomplete", next: null, next_status: "incomplete" }],
  });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(nodes.get("browse-kind-control").hidden, true);
  assert.equal(nodes.get("browse-kind").value, "tv");
  assert.equal(nodes.get("browse-bouquet").value, "tv:");
  assert.equal(card._browsePrograms.some((row) => row.service.ref === "old-radio:"), false);
  assert.equal(requests.filter((item) => item.type.endsWith("/epg/current")).at(-1).kind, "tv");
  await pendingRadioBrowse;
});

test("EPG loads the first bouquet and retains selections across refresh and language changes", async () => {
  const { card, nodes } = loadCard();
  const requests = [];
  card.setConfig({ entry_id: "entry" });
  const hass = {
    language: "en", config: { time_zone: "UTC" },
    async callWS(message) {
      requests.push(message);
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "first:", name: "First" }, { ref: "second:", name: "Second" }] };
      if (message.type.endsWith("/epg/services")) return { services: [] };
      if (message.type.endsWith("/epg/current")) return {
        start: 100, end: 7300, timers_stale: false, timer_create_available: false,
        programs: [{ service: { ref: "station:", name: "Station" }, current: null, current_status: "incomplete", next: null, next_status: "incomplete" }],
      };
      if (message.type.endsWith("/timers/list")) return { timers: [], total: 0 };
      if (message.type.endsWith("/recordings/list")) return { recordings: [], total: 0 };
      return { folders: [], rules: [] };
    },
  };
  card.hass = hass;
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(requests.filter((item) => item.type.endsWith("/epg/current")).length, 1);
  assert.equal(requests.find((item) => item.type.endsWith("/epg/current")).bouquet, "first:");
  nodes.get("browse-bouquet").value = "second:";
  nodes.get("browse-bouquet").listeners.change();
  await new Promise((resolve) => setImmediate(resolve));
  nodes.get("browse-service").value = "station:";
  nodes.get("browse-service").listeners.change();
  nodes.get("browse-window").value = nodes.get("browse-window").children[2].value;
  nodes.get("browse-window").listeners.change();
  nodes.get("browse-hours").value = nodes.get("browse-hours").children[2].value;
  const selectedStart = Number(nodes.get("browse-hours").value);
  nodes.get("browse-filter").value = "Station";
  card._refresh();
  await new Promise((resolve) => setImmediate(resolve));
  let current = requests.filter((item) => item.type.endsWith("/epg/current")).at(-1);
  assert.equal(current.bouquet, "second:");
  assert.equal(current.start_timestamp, selectedStart);
  assert.equal(nodes.get("browse-service").value, "station:");
  card.hass = { ...hass, language: "de" };
  await new Promise((resolve) => setImmediate(resolve));
  current = requests.filter((item) => item.type.endsWith("/epg/current")).at(-1);
  assert.equal(current.bouquet, "second:");
  assert.equal(current.start_timestamp, selectedStart);
  assert.equal(nodes.get("browse-filter").value, "Station");
  assert.match(card.shadowRoot.innerHTML, /Aktuelles Programm/);
});

test("global refresh updates the receiver snapshot before reloading card data", async () => {
  const { card, nodes } = loadCard();
  const requests = [];
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      requests.push(message.type);
      if (message.type.endsWith("/refresh")) return { stale: false };
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/timers/list")) return { timers: [], total: 0 };
      if (message.type.endsWith("/recordings/list")) return { recordings: [], total: 0 };
      if (message.type.endsWith("/recordings/folders")) return { folders: [] };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/autotimer/list")) return { rules: [], management_available: false };
      throw new Error("Unexpected request");
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  requests.length = 0;
  await nodes.get("refresh").listeners.click();
  await new Promise((resolve) => setImmediate(resolve));
  const refreshIndex = requests.indexOf("vuplus_manager/refresh");
  const timersIndex = requests.indexOf("vuplus_manager/timers/list");
  assert.ok(refreshIndex >= 0);
  assert.ok(timersIndex > refreshIndex);
  assert.equal(requests.filter((type) => type.endsWith("/timers/list")).length, 1);
});

test("timeline keeps a common time scale and makes missing and candidate data explicit", () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card._hass = { config: { time_zone: "UTC" } };
  const current = { title: "Current", sref: "s:", id: 1, begin_timestamp: 100, end_timestamp: 1900, timer_status: "active" };
  const next = { title: "Next", sref: "s:", id: 2, begin_timestamp: 1900, end_timestamp: 3700, timer_status: "disabled" };
  card._timeline.render([
    { service: { ref: "s:", name: "Station" }, current, current_status: "available", next, next_status: "candidate" },
    { service: { ref: "empty:", name: "Empty" }, current: null, current_status: "incomplete", next: null, next_status: "ambiguous" },
  ], 100, 7300, false, false);
  const rows = nodes.get("browse-events").children;
  assert.equal(rows.length, 2);
  assert.equal(rows[1].children[0].children[0].textContent, "Empty");
  assert.equal(rows[0].children[0].children.length, 1);
  const stationLink = rows[1].children[0].children[0];
  assert.equal(stationLink.tagName, "a");
  assert.equal(stationLink["aria-haspopup"], "dialog");
  assert.match(stationLink["aria-label"], /Empty.*unavailable or incomplete.*ambiguous/);
  assert.equal(rows[1].children[0].children.length, 1);
  const bars = descendants(rows[0], (node) => node.className?.startsWith("program-bar") && node.type === "button");
  assert.equal(bars[0].style.left, "0%");
  assert.equal(bars[0].style.width, "25%");
  assert.equal(bars[1].style.left, "25%");
  assert.equal(bars[1].style.width, "25%");
  assert.match(bars[1]["aria-label"], /may be incomplete/);
  assert.equal(nodes.get("program-dialog").open, false);
  bars[1].listeners.click();
  assert.equal(nodes.get("program-dialog").open, true);
  assert.equal(bars[1]["data-selected"], "true");
  assert.equal(descendants(nodes.get("program-dialog-body"), (node) => /may be incomplete/.test(node.textContent)).length, 1);
  let prevented = false;
  nodes.get("program-dialog").listeners.keydown({ key: "Escape", preventDefault() { prevented = true; }, stopPropagation() {} });
  assert.equal(prevented, true);
  assert.equal(bars[1]["data-selected"], "false");
  assert.equal(bars[1].focused, true);
  let linkDefaultPrevented = false;
  stationLink.listeners.click({ preventDefault() { linkDefaultPrevented = true; } });
  assert.equal(linkDefaultPrevented, true);
  assert.equal(nodes.get("program-dialog").open, true);
  assert.equal(descendants(nodes.get("program-dialog-body"), (node) => /unavailable or incomplete/.test(node.textContent)).length, 1);
  assert.equal(descendants(nodes.get("program-dialog-body"), (node) => /ambiguous/.test(node.textContent)).length, 1);
  nodes.get("program-dialog").close();
  assert.equal(stationLink.focused, true);
});

test("program details close on the backdrop but not on the dialog or its contents", () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  const dialog = nodes.get("program-dialog");
  dialog.getBoundingClientRect = () => ({ left: 100, right: 400, top: 50, bottom: 500 });
  const opener = new Element("button");
  card._timeline.open({ service: { name: "Station" }, current: null, next: null }, false, false, false, opener);
  dialog.listeners.click({ target: dialog, clientX: 200, clientY: 100 });
  assert.equal(dialog.open, true);
  dialog.listeners.click({ target: new Element("button"), clientX: 20, clientY: 20 });
  assert.equal(dialog.open, true);
  dialog.listeners.click({ target: dialog, clientX: 20, clientY: 100 });
  assert.equal(dialog.open, false);
  assert.equal(opener["data-selected"], "false");
  assert.equal(opener.focused, true);
});

test("timeline updates running and scheduled recording badges without disrupting the open dialog", async () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  const now = Math.floor(Date.now() / 1000);
  const current = { id: 1, sref: "s:", title: "Live", begin_timestamp: now - 60, end_timestamp: now + 60, recording: false, scheduled_recording: false };
  const next = { id: 2, sref: "s:", title: "Later", begin_timestamp: now + 10800, end_timestamp: now + 14400, recording: false, scheduled_recording: true };
  const row = { service: { ref: "s:", name: "Station" }, current, next,
    current_status: "available", next_status: "candidate", events: [current, next] };
  const responseFor = (events, stale = false) => ({ programs: [{ events }], timers_stale: stale });
  let response = responseFor([{ ...current, recording: true }, next]);
  card._hass = { language: "de", config: { time_zone: "UTC" }, async callWS(message) {
    assert.equal(message.type, "vuplus_manager/epg/current");
    assert.equal(message.start_timestamp, "now");
    if (response instanceof Error) throw response;
    return response;
  } };
  nodes.get("browse-bouquet").value = "bouquet:";
  card._browseLoaded = true;
  card._browsePrograms = [row];
  card._timeline.render([row], now - 60, now + 21600, false, false);
  const bars = descendants(nodes.get("browse-events"), (node) => node.className?.startsWith("program-bar") && node.type === "button");
  const icon = bars[0].children[0];
  assert.equal(icon.hidden, true);
  assert.equal(bars[1].children[0].hidden, false);
  assert.match(bars[1]["aria-label"], /Aufnahme geplant/);
  bars[0].listeners.click();
  await card._refreshBrowseRecordings();
  assert.equal(icon.hidden, false);
  assert.equal(icon.textContent, "● REC");
  assert.match(bars[0]["aria-label"], /Wird aufgenommen/);
  assert.equal(bars[1].children[0].hidden, false);
  assert.equal(bars[1].children[0].textContent, "◷ REC");
  assert.equal(bars[1].children[0]["data-scheduled"], "true");
  assert.equal(nodes.get("program-dialog").open, true);
  response = responseFor([{ ...current, recording: false }, { ...next, scheduled_recording: false }]);
  await card._refreshBrowseRecordings();
  assert.equal(icon.hidden, true);
  assert.doesNotMatch(bars[0]["aria-label"], /Wird aufgenommen/);
  assert.equal(bars[1].children[0].hidden, true);
  response = responseFor([{ ...current, recording: null, scheduled_recording: null }, { ...next, recording: null, scheduled_recording: null }], true);
  await card._refreshBrowseRecordings();
  assert.equal(icon.hidden, true);
  assert.match(nodes.get("browse-recording-message").textContent, /veraltet/);
  response = responseFor([{ ...current, recording: true, scheduled_recording: false },
    { ...next, recording: false, scheduled_recording: true }]);
  await card._refreshBrowseRecordings();
  assert.equal(icon.hidden, false);
  response = responseFor([{ ...current, recording: true, scheduled_recording: false }]);
  await card._refreshBrowseRecordings();
  assert.equal(bars[1].children[0].hidden, true);
  assert.match(nodes.get("browse-recording-message").textContent, /nicht aktualisiert/);
  response = new Error("offline");
  await card._refreshBrowseRecordings();
  assert.equal(icon.hidden, true);
  assert.equal(bars[1].children[0].hidden, true);
  assert.match(nodes.get("browse-recording-message").textContent, /nicht aktualisiert/);
});

test("a scheduled badge switches to recording only after recording begins", () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card._hass = { language: "de", config: { time_zone: "UTC" } };
  const now = Date.now() / 1000;
  const event = { id: 1, title: "Program", begin_timestamp: now + 60,
    end_timestamp: now + 3600, recording: false, scheduled_recording: true };
  card._timeline.render([{ service: { name: "Station" }, events: [event] }], now, now + 7200, false, false);
  const bar = descendants(nodes.get("browse-events"), (node) => node.className?.startsWith("program-bar") && node.type === "button")[0];
  assert.equal(bar.children[0].textContent, "◷ REC");
  event.begin_timestamp = now - 1;
  card._timeline.updateNow();
  assert.equal(bar.children[0].hidden, true);
  event.recording = true;
  card._timeline.updateRecordings();
  assert.equal(bar.children[0].textContent, "● REC");
  assert.match(bar["aria-label"], /Wird aufgenommen/);
});

test("scheduled recording refresh uses the selected future six-hour window", async () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  const start = Math.ceil(Date.now() / 7200000) * 7200 + 7200;
  const event = { id: 1, sref: "s:", title: "Future", begin_timestamp: start + 10800,
    end_timestamp: start + 14400, recording: false, scheduled_recording: true };
  const row = { service: { name: "Station" }, events: [event] };
  let request;
  card._hass = { config: { time_zone: "UTC" }, async callWS(message) {
    request = message;
    return { programs: [{ events: [{ ...event, scheduled_recording: false }] }], timers_stale: false };
  } };
  card._browseRequestedStart = String(start);
  card._browsePrograms = [row];
  card._browseLoaded = true;
  nodes.get("browse-bouquet").value = "bouquet:";
  card._timeline.render([row], start, start + 21600, false, false);
  await card._refreshBrowseRecordings();
  assert.equal(request.start_timestamp, start);
  assert.equal(event.scheduled_recording, false);
  assert.equal(descendants(nodes.get("browse-events"), (node) => node.className === "program-recording")[0].hidden, true);
});

test("recording refresh follows card lifecycle and ignores obsolete responses", async () => {
  let interval;
  let cancelled;
  const browser = {
    confirm() { return true; },
    setInterval(callback, delay) { interval = { callback, delay }; return 23; },
    clearInterval(id) { cancelled = id; },
  };
  const { card, nodes } = loadCard(browser);
  card.setConfig({ entry_id: "entry" });
  let finish;
  card._hass = { config: { time_zone: "UTC" }, callWS: () => new Promise((resolve) => { finish = resolve; }) };
  const event = { id: 1, sref: "s:", title: "Live", begin_timestamp: 100, end_timestamp: 200, recording: false };
  card._browsePrograms = [{ service: { name: "Station" }, events: [event] }];
  card._browseLoaded = true;
  card._loaded = true;
  nodes.get("browse-bouquet").value = "bouquet:";
  card.connectedCallback();
  assert.equal(interval.delay, 60000);
  const pending = card._refreshBrowseRecordings();
  card._clearBrowse();
  finish({ programs: [{ events: [{ ...event, recording: true, scheduled_recording: false }] }], timers_stale: false });
  await pending;
  assert.equal(event.recording, false);
  card.disconnectedCallback();
  assert.equal(cancelled, 23);
});

test("timeline clips bars and keeps off-screen and short events accessible through details", () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card._hass = { config: { time_zone: "UTC" } };
  const current = { title: "Long", begin_timestamp: 0, end_timestamp: 9000, timer_status: "active" };
  const next = { title: "Later", begin_timestamp: 9000, end_timestamp: 10000, timer_status: "active" };
  card._timeline.render([{ service: { name: "Station" }, current, next, next_status: "candidate" }], 100, 7300, false, false);
  const row = nodes.get("browse-events").children[0];
  const bars = descendants(row, (node) => node.className === "program-bar");
  assert.equal(bars.length, 1);
  assert.equal(bars[0].style.left, "0%");
  assert.equal(bars[0].style.width, "100%");
  row.children[0].children[0].listeners.click({ preventDefault() {} });
  assert.equal(descendants(nodes.get("program-dialog-body"), (node) => node.textContent === "Later").length, 1);
});

test("timeline reuses its clock formatter and updates it when the time zone changes", () => {
  const calls = [];
  const intl = { DateTimeFormat: function(locale, options) {
    calls.push(options.timeZone);
    return new Intl.DateTimeFormat(locale, options);
  } };
  const { card, nodes } = loadCard(undefined, intl);
  card.setConfig({ entry_id: "entry" });
  card._hass = { config: { time_zone: "UTC" } };
  const start = Date.parse("2026-12-03T11:00:00Z") / 1000;
  card._timeline.render([], start, start + 8 * 3600, false, false);
  card._timeline.render([], start, start + 8 * 3600, false, false);
  assert.deepEqual(calls, ["UTC"]);
  assert.equal(nodes.get("browse-axis").children[0].textContent, "11:00");
  card._hass = { config: { time_zone: "Europe/Berlin" } };
  card._timeline.render([], start, start + 8 * 3600, false, false);
  assert.deepEqual(calls, ["UTC", "Europe/Berlin"]);
  assert.equal(nodes.get("browse-axis").children[0].textContent, "12:00");
});

test("timeline shows the current-time marker only within the selected window", () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card._hass = { language: "en", config: { time_zone: "UTC" } };
  const now = Date.now() / 1000;
  card._timeline.render([{ service: { name: "Station" }, current: null, next: null }], now - 3600, now + 3600, false, false);
  const marker = descendants(nodes.get("browse-events"), (node) => node.className === "timeline-now")[0];
  assert.equal(marker.hidden, false);
  assert.ok(parseFloat(marker.style.left) >= 50 && parseFloat(marker.style.left) < 51);
  card._timeline.start = now + 100;
  card._timeline.end = now + 7300;
  card._timeline.updateNow();
  assert.equal(marker.hidden, true);
});

test("timeline highlights only events on air and updates when time advances", () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card._hass = { language: "en", config: { time_zone: "UTC" } };
  const now = Date.now() / 1000;
  const events = [
    { id: 1, title: "First", begin_timestamp: now - 60, end_timestamp: now + 60 },
    { id: 2, title: "Second", begin_timestamp: now + 60, end_timestamp: now + 120 },
  ];
  const row = { service: { name: "Station" }, current: events[0], next: events[1],
    current_status: "available", next_status: "candidate", events };
  card._timeline.render([row], now - 60, now + 180, false, false);
  const bars = descendants(nodes.get("browse-events"), (node) => node.type === "button" && node.className?.startsWith("program-bar"));
  assert.equal(bars[0]["data-current"], "true");
  assert.equal(bars[1]["data-current"], "false");
  events[0].end_timestamp = now - 1;
  events[1].begin_timestamp = now - 1;
  card._timeline.updateNow();
  assert.equal(bars[0]["data-current"], "false");
  assert.equal(bars[1]["data-current"], "true");
  assert.match(bars[1]["aria-label"], /Current/);

  const future = { id: 3, title: "Tomorrow", begin_timestamp: now + 86400, end_timestamp: now + 90000 };
  card._timeline.render([{ service: { name: "Station" }, current: future, current_status: "available",
    next: null, next_status: "incomplete", events: [future] }], now + 86400, now + 93600, false, false);
  const futureBar = descendants(nodes.get("browse-events"), (node) => node.type === "button" && node.className?.startsWith("program-bar"))[0];
  assert.equal(futureBar["data-current"], "false");
  assert.doesNotMatch(futureBar["aria-label"], /Current/);
  futureBar.listeners.click();
  assert.notEqual(nodes.get("program-dialog-body").children[0].children[0].textContent, "Current");
});

test("failed list rendering removes partial results and write controls", async () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  const event = { id: 1, sref: "s:", title: "Program", begin_timestamp: 100, end_timestamp: 200, timer_status: "none" };
  card._hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/epg/search")) return {
        timer_create_available: true, events: [event, { ...event, begin_timestamp: NaN }],
      };
      if (message.type.endsWith("/timers/list")) return {
        management_available: true, total: 2, timers: [
          { title: "Timer", begin: 100, end: 200, repeat: 0, enabled: true, action_token: "token" },
          { title: "Invalid", begin: NaN, end: 200, repeat: 0 },
        ],
      };
      if (message.type.endsWith("/recordings/list")) return {
        total: 2, recordings: [
          { title: "Recording", recording_time: 100, action: "delete", action_token: "token" },
          { title: "Invalid", recording_time: NaN },
        ],
      };
      if (message.type.endsWith("/autotimer/list")) return {
        management_available: true, rules: [
          { name: "Rule", match: "Test", criteria: {}, filters: [], token: "token" },
          { name: "Invalid", criteria: null, filters: [] },
        ],
      };
      throw new Error("Unexpected request");
    },
  };
  card._node("query").value = "Program";
  await card._search();
  assert.equal(nodes.get("events").children.length, 0);
  assert.match(nodes.get("epg-message").textContent, /failed/);
  await card._loadTimers(0);
  assert.equal(nodes.get("timers").children.length, 0);
  assert.equal(nodes.get("manual-open").hidden, true);
  await card._loadRecordings(0);
  assert.equal(nodes.get("recordings").children.length, 0);
  await card._autoTimer.load();
  assert.equal(nodes.get("auto-rules").children.length, 0);
  assert.equal(nodes.get("auto-create").hidden, true);
  assert.equal(nodes.get("auto-create-section").hidden, true);
});

test("failed program rendering removes partial timeline and disables filters", async () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  const event = { title: "Program", begin_timestamp: 100, end_timestamp: 200, timer_status: "none" };
  card._hass = {
    config: { time_zone: "UTC" },
    async callWS() {
      return {
        start: 100, end: 7300, timer_create_available: true, programs: [
          { service: { ref: "one", name: "One" }, current: event, next: null },
          { service: { ref: "two", name: "Two" }, current: { ...event, begin_timestamp: NaN }, next: null },
        ],
      };
    },
  };
  nodes.get("browse-bouquet").value = "bouquet";
  card._populateBrowseDates();
  await card._browse();
  assert.equal(nodes.get("browse-events").children.length, 0);
  assert.equal(nodes.get("browse-axis").children.length, 0);
  assert.equal(nodes.get("browse-filter").disabled, true);
  assert.equal(nodes.get("browse-service").disabled, true);
  assert.match(nodes.get("browse-message").textContent, /Could not load/);
});

test("calendar choices use HA local dates, future two-hour slots and DST folds", () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card._hass = { language: "de", config: { time_zone: "Europe/Berlin" } };
  const beforeSpring = Date.parse("2026-03-28T22:15:00Z");
  card._populateBrowseDates(beforeSpring);
  assert.equal(nodes.get("browse-window").value, "2026-03-28");
  assert.deepEqual(nodes.get("browse-hours").children.map((option) => option.value), ["now"]);
  nodes.get("browse-window").value = "2026-03-29";
  card._populateBrowseTimes(beforeSpring);
  const spring = nodes.get("browse-hours").children;
  assert.equal(spring.length, 11);
  assert.equal(spring.some((option) => option.textContent === "02:00"), false);
  assert.equal(spring[0].textContent, "00:00");
  assert.equal(spring[1].textContent, "04:00");
  assert.equal(new Date(Number(spring[1].value) * 1000).toISOString(), "2026-03-29T02:00:00.000Z");
  const beforeAutumn = Date.parse("2026-10-24T12:00:00Z");
  card._populateBrowseDates(beforeAutumn);
  nodes.get("browse-window").value = "2026-10-25";
  card._populateBrowseTimes(beforeAutumn);
  const folds = nodes.get("browse-hours").children.filter((option) => option.textContent.startsWith("02:00"));
  assert.equal(folds.length, 2);
  assert.notEqual(folds[0].textContent, folds[1].textContent);
  assert.equal(Number(folds[1].value) - Number(folds[0].value), 3600);
});

test("six-hour timeline renders and opens every observed event and warns about overlaps", () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card._hass = { config: { time_zone: "UTC" } };
  const events = [
    { id: 1, title: "First", begin_timestamp: 100, end_timestamp: 7300, timer_status: "none" },
    { id: 2, title: "Second", begin_timestamp: 7300, end_timestamp: 14500, timer_status: "none" },
    { id: 3, title: "Third", begin_timestamp: 14000, end_timestamp: 21700, timer_status: "none" },
  ];
  card._timeline.render([{ service: { name: "Station" }, current: events[0], next: events[1],
    current_status: "available", next_status: "candidate", events }], 100, 21700, true, false);
  const row = nodes.get("browse-events").children[0];
  const bars = descendants(row, (node) => node.className?.startsWith("program-bar") && node.type === "button");
  assert.equal(bars.length, 3);
  bars[2].listeners.click();
  assert.equal(descendants(nodes.get("program-dialog-body"), (node) => node.textContent === "Third").length, 1);
  assert.equal(descendants(nodes.get("program-dialog-body"), (node) => node.type === "button").length, 1);
  row.children[0].children[0].listeners.click({ preventDefault() {} });
  assert.match(nodes.get("program-dialog-body").children[0].textContent, /ambiguous/);
  assert.equal(descendants(nodes.get("program-dialog-body"), (node) => node.textContent === "Third").length, 1);
});

test("switching bouquets ignores a late current-program response", async () => {
  const { card, nodes } = loadCard();
  let finishFirst;
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [{ ref: "first:", name: "First" }, { ref: "second:", name: "Second" }] };
      if (message.type.endsWith("/epg/services")) return { services: [] };
      if (message.type.endsWith("/epg/current")) {
        if (message.bouquet === "first:") await new Promise((resolve) => { finishFirst = resolve; });
        return {
          start: 100, end: 7300, timers_stale: false, timer_create_available: false,
          programs: [{ service: { ref: message.bouquet, name: message.bouquet }, current: null, current_status: "incomplete", next: null, next_status: "incomplete" }],
        };
      }
      if (message.type.endsWith("/timers/list")) return { timers: [], total: 0 };
      if (message.type.endsWith("/recordings/list")) return { recordings: [], total: 0 };
      return { folders: [], rules: [] };
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  nodes.get("browse-bouquet").value = "second:";
  nodes.get("browse-bouquet").listeners.change();
  await new Promise((resolve) => setImmediate(resolve));
  finishFirst();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(nodes.get("browse-events").children[0].children[0].children[0].textContent, "second:");
});

test("combined timer control never offers creation for stale or unavailable states", () => {
  const { card } = loadCard();
  card._hass = { config: { time_zone: "UTC" } };
  const event = { title: "Program", timer_status: "none" };
  const eligible = card._timerControl(event, true, "Program", false);
  assert.equal(eligible.type, "button");
  assert.equal(eligible.textContent, "Create timer");
  assert.match(eligible["aria-label"], /Create timer: Program/);
  card._timerBusy = true;
  assert.equal(card._timerControl(event, true, "Program", false).disabled, true);
  for (const [status, available, stale, label] of [
    ["none", false, false, "No timer"],
    ["none", true, true, "Timer status unknown"],
    ["active", true, false, "Timer active"],
    ["disabled", true, false, "Timer disabled"],
    ["unknown", true, false, "Timer status unknown"],
  ]) {
    const control = card._timerControl({ ...event, timer_status: status }, available, "Program", stale);
    assert.notEqual(control.type, "button");
    assert.equal(control.textContent, label);
  }
});

test("EPG timer creation remains busy until refreshed results are loaded", async () => {
  const { card, nodes } = loadCard();
  let finishWrite;
  let writes = 0;
  let created = false;
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/timers/list")) return { timers: [], total: 0 };
      if (message.type.endsWith("/recordings/list")) return { recordings: [], total: 0 };
      if (message.type.endsWith("/timer/create")) {
        writes += 1;
        await new Promise((resolve) => { finishWrite = resolve; });
        created = true;
        return { outcome: "created" };
      }
      if (message.type.endsWith("/epg/search")) return {
        timers_stale: false, timer_create_available: true,
        events: [{ id: 1, sref: "s:", title: "Test", begin_timestamp: 100, end_timestamp: 200, timer_status: created ? "active" : "none", timer_create_available: true }],
      };
      return { folders: [], rules: [] };
    },
  };
  nodes.get("query").value = "Test";
  await card._search();
  const button = descendants(nodes.get("events"), (node) => node.type === "button")[0];
  const pending = button.listeners.click();
  assert.equal(button.disabled, true);
  await button.listeners.click();
  assert.equal(writes, 1);
  finishWrite();
  await pending;
  assert.equal(card._timerBusy, false);
  assert.equal(descendants(nodes.get("events"), (node) => node.textContent === "Timer active").length, 1);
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

test("native playback uses the selected recording and never claims pause is verified", async () => {
  const calls = [];
  const { card } = loadCard({ confirm() { throw new Error("Playback must not show a confirmation"); } });
  card._config = { entry_id: "entry" };
  card._hass = { language: "en", config: { time_zone: "UTC" }, async callWS(message) {
    calls.push(message);
    return {
      outcome: message.action === "start" ? "selected" : "command_sent",
      same_recording: message.action !== "stop",
    };
  } };
  card._recordingActionButtons = [];
  const row = { recording: {
    title: "Test", service: "Station", recording_time: 100,
    playback_token: "opaque", playback_active: false,
  }, stale: false, folderId: "folder" };
  const desktop = new Element("div");
  const mobile = new Element("div");
  card._renderRecordingDetail(desktop, row);
  card._renderRecordingDetail(mobile, row);
  const find = (root, label) => descendants(root, (item) => item["aria-label"] === label)[0];
  const start = find(desktop, "Play on TV");
  assert.match(start.innerHTML, /<svg/);
  assert.equal(start.title, "Play on TV");
  assert.equal(start.hidden, false);
  await start.listeners.click();
  assert.equal(calls[0].action, "start");
  assert.equal(calls[0].confirm, true);
  assert.equal(calls[0].token, "opaque");
  assert.equal(calls[0].folder_id, "folder");
  assert.equal(start.hidden, true);
  assert.equal(find(mobile, "Pause").hidden, false);
  await find(mobile, "Pause").listeners.click();
  assert.equal(calls[1].action, "pause");
  assert.match(descendants(desktop, (item) => item["role"] === "status")[0].textContent, /Command sent.*check/i);
  assert.equal(card._node("action-notice").textContent, "");
  assert.match(find(mobile, "Resume").innerHTML, /<svg/);
  assert.match(find(desktop, "Stop playback").innerHTML, /<svg/);
  await find(desktop, "Stop playback").listeners.click();
  assert.equal(calls[2].action, "stop");
  assert.equal(start.hidden, false);
  assert.equal(find(mobile, "Pause").hidden, true);
});

test("unverified native playback disables the controls and warns the user", async () => {
  const { card } = loadCard({ confirm() { return true; } });
  card._config = { entry_id: "entry" };
  card._hass = { language: "en", config: { time_zone: "UTC" }, async callWS() {
    throw Object.assign(new Error("uncertain"), { code: "playback_uncertain" });
  } };
  card._recordingActionButtons = [];
  const panel = new Element("div");
  card._renderRecordingDetail(panel, { recording: {
    title: "Test", service: "Station", recording_time: 100,
    playback_token: "opaque", playback_active: false,
  }, stale: false, folderId: "" });
  const start = descendants(panel, (item) => item["aria-label"] === "Play on TV")[0];
  await start.listeners.click();
  assert.equal(start.disabled, true);
  assert.match(descendants(panel, (item) => item["role"] === "status")[0].textContent, /not verified/i);
  assert.match(card._node("action-notice").textContent, /not verified/i);
});

test("standalone recording stop confirms retention and sends its own token", async () => {
  const confirmations = [];
  const calls = [];
  const { card } = loadCard({ confirm(text) { confirmations.push(text); return true; } });
  card._config = { entry_id: "entry" };
  card._hass = { language: "en", config: { time_zone: "UTC" }, async callWS(message) {
    calls.push(message);
    return { outcome: "stopped" };
  } };
  card._recordingActionButtons = [];
  card._loadRecordings = async () => {};
  card._loadTimers = async () => {};
  card._loadStatus = async () => {};
  const panel = new Element("div");
  card._renderRecordingDetail(panel, { recording: {
    title: "Test", service: "Station", recording_time: 100, stop_token: "stop-token",
  }, stale: false, folderId: "" });
  const button = descendants(panel, (item) => item.textContent === "Stop recording")[0];
  assert.ok(button);
  await button.listeners.click();
  assert.match(confirmations[0], /file will be retained/);
  assert.equal(calls[0].action, "stop");
  assert.equal(calls[0].token, "stop-token");
  assert.match(card._node("recording-action-message").textContent, /file was retained/i);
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
  const row = descendants(nodes.get("recordings"), (child) => child.className === "recording-row")[0];
  row.listeners.click();
  const button = descendants(nodes.get("recording-detail"), (child) => child.className === "danger")[0];
  assert.equal(visibleText(button), "Stop and delete");
  assertDeleteIcon(button);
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

test("recording rows group by local date and show one selected detail panel", async () => {
  const { card, nodes } = loadCard();
  const recordings = [
    { title: "First", service: "One", recording_time: Date.parse("2026-01-02T00:20:00Z") / 1000,
      length: "169:59", description: "First line\nMore details", action: "delete", action_token: "opaque" },
    { title: "Second", service: "One", recording_time: Date.parse("2026-01-01T23:30:00Z") / 1000 },
    { title: "Unknown", service: null, recording_time: null },
  ];
  card.setConfig({ entry_id: "entry" });
  card.hass = { language: "en", config: { time_zone: "Europe/Berlin" }, async callWS(message) {
    if (message.type.endsWith("/status")) return { stale: false };
    if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
    if (message.type.endsWith("/timers/list")) return { timers: [], total: 0 };
    if (message.type.endsWith("/recordings/list")) return { recordings, total: recordings.length };
    return { folders: [], rules: [] };
  } };
  await new Promise((resolve) => setImmediate(resolve));
  const list = nodes.get("recordings");
  const groups = descendants(list, (item) => item.className === "recording-day");
  assert.equal(groups.length, 2);
  assert.match(groups[0].textContent, /January 2, 2026/);
  const rows = descendants(list, (item) => item.className === "recording-row");
  assert.equal(descendants(rows[0], (item) => item.className === "recording-preview")[0].textContent, "First line");
  assert.match(descendants(rows[0], (item) => item.className === "recording-meta")[0].textContent, /2:49:59/);
  assert.match(nodes.get("recording-detail").children[0].textContent, /Select a recording/);
  rows[0].listeners.click();
  assert.equal(rows[0]["aria-pressed"], "true");
  assert.equal(nodes.get("recording-detail").hidden, false);
  assert.equal(descendants(nodes.get("recording-detail"), (item) => item.className === "detail-description")[0].children[1].textContent, "First line\nMore details");
  assert.equal(descendants(list, (item) => item.className === "recording-detail recording-inline-detail")[0].hidden, false);
  rows[1].listeners.click();
  assert.equal(rows[0]["aria-pressed"], "false");
  assert.equal(rows[1]["aria-pressed"], "true");
  assert.equal(descendants(nodes.get("recording-detail"), (item) => item.className === "danger").length, 0);
  rows[1].listeners.click();
  assert.match(nodes.get("recording-detail").children[0].textContent, /Select a recording/);
  nodes.get("recording-sort").value = "title";
  await card._loadRecordings(0);
  assert.equal(descendants(list, (item) => item.className === "recording-day").length, 0);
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
  descendants(nodes.get("recordings"), (node) => node.className === "recording-row")[0].listeners.click();
  assert.equal(descendants(nodes.get("recording-detail"), (node) => node.className === "danger").length, 0);
});

test("finished recording deletion is in the details and retains its distinct confirmation", async () => {
  let approved = false;
  let stale = false;
  let token = "recording-token";
  const confirmations = [];
  const calls = [];
  const { card, nodes } = loadCard({ confirm(text) { confirmations.push(text); return approved; } });
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      calls.push(message);
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/timers/list")) return { timers: [], total: 0 };
      if (message.type.endsWith("/recordings/list")) return {
        stale, total: 1,
        recordings: [{ title: "Test", service: "Station", recording_time: 100, description: "Description", action: "delete", action_token: token }],
      };
      return { folders: [], rules: [] };
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  const row = descendants(nodes.get("recordings"), (child) => child.className === "recording-row")[0];
  row.listeners.click();
  const detail = nodes.get("recording-detail");
  const button = descendants(detail, (child) => child.className === "danger")[0];
  assert.equal(visibleText(button), "Delete recording");
  assertDeleteIcon(button);
  assert.equal(descendants(detail, (child) => child.className === "detail-description")[0].children[1].textContent, "Description");
  await button.listeners.click();
  assert.equal(calls.filter((call) => call.type.endsWith("/recordings/manage")).length, 0);
  assert.match(confirmations[0], /Delete recording.*Test.*Station.*companion files.*permanent/);
  approved = true;
  await button.listeners.click();
  const request = calls.find((call) => call.type.endsWith("/recordings/manage"));
  assert.equal(request.action, "delete");
  assert.equal(request.token, "recording-token");
  assert.equal(request.confirm, true);
  stale = true;
  await card._loadRecordings(0);
  descendants(nodes.get("recordings"), (child) => child.className === "recording-row")[0].listeners.click();
  assert.equal(descendants(nodes.get("recording-detail"), (child) => child.className === "danger").length, 0);
  stale = false;
  token = null;
  await card._loadRecordings(0);
  descendants(nodes.get("recordings"), (child) => child.className === "recording-row")[0].listeners.click();
  assert.equal(descendants(nodes.get("recording-detail"), (child) => child.className === "danger").length, 0);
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
  assert.equal(descendants(nodes.get("recordings"), (child) => child.tagName === "strong")[0].textContent, "<img src=x>");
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

test("clearing a search invalidates an in-flight response and removes old results", async () => {
  const { card, nodes } = loadCard();
  let resolveSearch;
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/epg/search")) return new Promise((resolve) => { resolveSearch = resolve; });
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/timers/list")) return { stale: false, total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      return { folders: [], rules: [] };
    },
  };
  nodes.get("query").value = "News";
  const pending = card._search();
  nodes.get("events").append(new Element());
  nodes.get("query").value = " ";
  await card._search();
  assert.equal(nodes.get("events").children.length, 0);
  resolveSearch({ timers_stale: false, timer_create_available: false, events: [{
    id: 1, title: "Old result", sname: "Channel", begin_timestamp: 100, end_timestamp: 200, timer_status: "none",
  }] });
  await pending;
  assert.equal(nodes.get("events").children.length, 0);
  assert.equal(nodes.get("epg-message").textContent, "Enter a search term.");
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
  assert.match(card.shadowRoot.innerHTML, /Datum/);
  assert.equal(nodes.get("browse-window").children.length, 7);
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
      return { timers_stale: false, timer_create_available: true, events: [{ ...event, timer_status: created ? "active" : "none", timer_create_available: true }] };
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
        return { timers_stale: stale, timer_create_available: available, events: [{ id: 1, title: "Test", begin_timestamp: 1, end_timestamp: 2, timer_status: status, timer_create_available: true }] };
      },
    };
    nodes.get("query").value = "Test";
    await card._search();
    assert.ok(nodes.get("events").children[0].children.every((child) => child.type !== "button"));
  }
});

test("card requires per-event TV verification before offering timer creation", async () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/timers/list")) return { stale: false, total: 0, timers: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      return {
        timers_stale: false,
        timer_create_available: true,
        events: [{
          id: 1, title: "Radio program", begin_timestamp: 1, end_timestamp: 2,
          timer_status: "none", timer_create_available: false,
        }],
      };
    },
  };
  nodes.get("query").value = "Radio";
  await card._search();
  assert.ok(nodes.get("events").children[0].children.every((child) => child.type !== "button"));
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
      return { timers_stale: false, timer_create_available: true, events: [{ id: 1, sref: "service:", title: "Test", begin_timestamp: 1, end_timestamp: 2, timer_status: "none", timer_create_available: true }] };
    },
  };
  nodes.get("query").value = "Test";
  await card._search();
  await nodes.get("events").children[0].children.at(-1).listeners.click();
  assert.match(nodes.get("timer-message").textContent, /matching timer.*uncertain/i);
  const control = nodes.get("events").children[0].children.at(-1);
  assert.notEqual(control.type, "button");
  assert.equal(control.textContent, "Timer status unknown");
  assert.match(control.title, /check the receiver/i);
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
  assert.equal(nodes.get("timers").children[0].children[0].children[1].children[0].textContent, "<b>Test</b>");
  const badge = descendants(nodes.get("timers"), (node) => node.className === "collection-status-badge")[0];
  assert.equal(visibleText(badge), "Timer disabled. Timer data is stale.");
  assert.equal(badge["data-state"], "unknown");
  assert.equal(badge.title, "Timer disabled · Timer data is stale.");
  assert.match(badge.children[0].innerHTML, /M9\.5 9a2\.5/);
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
    assert.match(item.children[0].children[1].children[1].textContent, new RegExp(labels[Math.min(index, 5)]));
    assert.equal(descendants(item._detailsBody, (child) => child.type === "button").length, 0);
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
    assert.equal(row.children[0].children[1].children[0].textContent, "<Timer>");
    const badge = descendants(row, (node) => node.className === "collection-status-badge")[0];
    assert.equal(badge["data-state"], state);
    assert.equal(badge.title, ["Timer enabled", "Timer disabled", "Timer status unknown"][index]);
    assert.equal(badge.children[0]["aria-hidden"], "true");
    assert.match(badge.children[0].innerHTML, [/m8 12 3 3 5-6/, /M10 8v8m4-8v8/, /M9\.5 9a2\.5/][index]);
    const metadata = row.children[0].children[1].children[1].textContent;
    assert.match(metadata, /Station/);
    assert.match(metadata, /Repeats on: Monday/);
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
      if (message.type.endsWith("/epg/current")) return {
        start: 100, end: 7300, timers_stale: false, timer_create_available: false,
        programs: [
          { service: { ref: "s1:", name: "One" }, current: { id: 1, sref: "s1:", title: "First", begin_timestamp: 100, end_timestamp: 200, timer_status: "none" }, current_status: "available", next: null, next_status: "incomplete" },
          { service: { ref: "s2:", name: "Two" }, current: { id: 2, sref: "s2:", title: "Second", longdesc: "Wetter und Nachrichten", begin_timestamp: 200, end_timestamp: 300, timer_status: "none" }, current_status: "available", next: null, next_status: "incomplete" },
          { service: { ref: "s3:", name: "Three" }, current: null, current_status: "incomplete", next: null, next_status: "incomplete" },
        ],
      };
      return { timers_stale: false, timer_create_available: false, events: [] };
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(nodes.get("browse-bouquet").value, "bouquet:");
  assert.equal(nodes.get("browse-filter").disabled, false);
  assert.equal(nodes.get("browse-window").children.length, 7);
  nodes.get("browse-window").value = nodes.get("browse-window").children[2].value;
  nodes.get("browse-window").listeners.change();
  nodes.get("browse-hours").value = nodes.get("browse-hours").children[2].value;
  const selectedStart = Number(nodes.get("browse-hours").value);
  await card._browse();
  const requests = calls.filter((call) => call.type.endsWith("/epg/current"));
  assert.equal(requests.length, 2);
  assert.equal(requests[1].start_timestamp, selectedStart);
  assert.equal(nodes.get("browse-events").children.length, 3);
  assert.equal(nodes.get("browse-filter").disabled, false);
  nodes.get("browse-service").value = "s2:";
  nodes.get("browse-service").listeners.change();
  assert.equal(nodes.get("browse-events").children.length, 1);
  assert.equal(nodes.get("browse-events").children[0].children[0].children[0].textContent, "Two");
  nodes.get("browse-filter").value = " WETTER ";
  nodes.get("browse-filter").listeners.input();
  assert.equal(nodes.get("browse-events").children.length, 1);
  nodes.get("browse-filter").value = "first";
  nodes.get("browse-filter").listeners.input();
  assert.equal(nodes.get("browse-events").children.length, 0);
  assert.match(nodes.get("browse-message").textContent, /match this filter/);
  nodes.get("browse-service").value = "";
  nodes.get("browse-service").listeners.change();
  assert.equal(nodes.get("browse-events").children[0].children[0].children[0].textContent, "One");
  card._browsePrograms[0].events = [card._browsePrograms[0].current,
    { id: 4, title: "Later exclusive", begin_timestamp: 300, end_timestamp: 400, timer_status: "none" }];
  nodes.get("browse-filter").value = "exclusive";
  nodes.get("browse-filter").listeners.input();
  assert.equal(nodes.get("browse-events").children.length, 1);
  assert.equal(nodes.get("browse-events").children[0].children[0].children[0].textContent, "One");
  nodes.get("browse-filter").value = "";
  nodes.get("browse-filter").listeners.input();
  assert.equal(nodes.get("browse-events").children.length, 3);
  assert.equal(calls.filter((call) => call.type.endsWith("/epg/current")).length, 2);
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
      if (message.type.endsWith("/epg/current")) return new Promise((resolve) => { resolveBrowse = resolve; });
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  nodes.get("browse-hours").value = "2";
  nodes.get("browse-hours").listeners.change();
  resolveBrowse({
    start: 100, end: 7300, timers_stale: false, timer_create_available: false,
    programs: [{ service: { ref: "s:", name: "Old" }, current: null, next: null }],
  });
  await new Promise((resolve) => setImmediate(resolve));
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
  assert.equal(descendants(first, (node) => node.tagName === "summary")[0].textContent, "Details");
  assert.equal(descendants(first._detailsBody, (node) => node.tagName === "p")[0].textContent, "Short\n\n<img src=x onerror=alert(1)>");
  assert.equal(descendants(second._detailsBody, (node) => node.tagName === "p")[0].textContent, "Same description");
  assert.equal(descendants(first, (node) => node.tagName === "details")[0].open, false);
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
      if (message.type.endsWith("/epg/current")) return {
        start: 100, end: 7300, timers_stale: false, timer_create_available: true,
        programs: [{
          service: { ref: "service:", name: "Station" },
          current: { id: 1, sref: "service:", title: "Test", begin_timestamp: 100, end_timestamp: 200, timer_status: created ? "active" : "none" },
          current_status: "available", next: null, next_status: "incomplete",
        }],
      };
      return { timers_stale: false, timer_create_available: true, events: [] };
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  descendants(nodes.get("browse-events"), (node) => node.className === "program-bar")[0].listeners.click();
  await descendants(nodes.get("program-dialog-body"), (node) => node.type === "button")[0].listeners.click();
  assert.equal(calls.find((call) => call.type.endsWith("/timer/create")).query, "Test");
  assert.equal(calls.filter((call) => call.type.endsWith("/epg/current")).length, 2);
  descendants(nodes.get("browse-events"), (node) => node.className === "program-bar")[0].listeners.click();
  assert.equal(descendants(nodes.get("program-dialog-body"), (node) => node.textContent === "Timer active").length, 1);
});

test("EPG removal requires a safe timer and confirms its actual identity", async () => {
  const confirmations = [];
  let confirmed = false;
  const { card } = loadCard({ confirm(message) { confirmations.push(message); return confirmed; } });
  const requests = [];
  card._config = { entry_id: "entry" };
  card._hass = { language: "en", config: { time_zone: "UTC" }, async callWS(request) {
    requests.push(request);
    return { outcome: "deleted" };
  } };
  card._loadTimers = async () => {};
  const start = Math.floor(Date.now() / 1000) + 3600;
  const event = {
    id: 42, sref: "service:", title: "Movie", begin_timestamp: start, end_timestamp: start + 3600,
    timer_status: "active", timer_delete_token: "a".repeat(64),
    timer_delete_details: { name: "Actual timer", begin: start - 300, end: start + 3900 },
  };
  const button = card._timerControl(event, false, "Movie", false, "Station");
  assert.equal(button.textContent, "Remove timer");
  assert.equal(card._timerControl(event, false, "Movie", true).tagName, "span");
  assert.equal(card._timerControl({ ...event, timer_delete_token: "invalid" }, false, "Movie", false).tagName, "span");
  assert.equal(card._timerControl({ ...event, timer_status: "disabled" }, false, "Movie", false).tagName, "button");
  await button.listeners.click();
  assert.equal(requests.length, 0);
  assert.match(confirmations[0], /Actual timer/);
  assert.match(confirmations[0], /Station/);
  assert.match(confirmations[0], /Other programs/);
  confirmed = true;
  await button.listeners.click();
  assert.equal(requests.length, 1);
  assert.deepEqual(JSON.parse(JSON.stringify(requests[0])), {
    type: "vuplus_manager/timer/manage", entry_id: "entry", action: "delete", token: "a".repeat(64),
    confirm: true, epg_event: { sref: "service:", id: 42, begin_timestamp: start, end_timestamp: start + 3600 },
  });
});

test("EPG removal refuses expired events and blocks uncertain retries", async () => {
  const { card } = loadCard();
  card._config = { entry_id: "entry" };
  let requests = 0;
  card._hass = { language: "en", config: { time_zone: "UTC" }, async callWS() {
    requests += 1;
    throw new Error("Connection lost");
  } };
  card._loadTimers = async () => {};
  const start = Math.floor(Date.now() / 1000) + 3600;
  const event = { id: 42, sref: "service:", title: "Movie", begin_timestamp: start, end_timestamp: start + 3600,
    timer_status: "active", timer_delete_token: "a".repeat(64),
    timer_delete_details: { name: "Timer", begin: start, end: start + 3600 } };
  await card._deleteEpgTimer({ ...event, begin_timestamp: start - 7200 }, "Station");
  assert.equal(requests, 0);
  await card._deleteEpgTimer(event, "Station");
  assert.equal(requests, 1);
  assert.equal(card._timerControl(event, false, "Movie", false).tagName, "span");
  await card._deleteEpgTimer(event, "Station");
  assert.equal(requests, 1);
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
  const row = nodes.get("timers").children[0];
  const actions = descendants(row._detailsBody, (child) => child.type === "button");
  assert.deepEqual(actions.map(visibleText).sort(), ["Delete", "Enable"]);
  const header = row._headerActions;
  assert.deepEqual(header.children.map(visibleText), ["Delete"]);
  assertDeleteIcon(header.children[0]);
  assert.equal(row._detailsBody.children[0].textContent, "Enable");
  await actions.find((button) => button.textContent === "Enable").listeners.click();
  const request = calls.find((call) => call.type.endsWith("/timer/manage"));
  assert.equal(request.action, "toggle");
  assert.equal(request.token, token);
  assert.equal(request.confirm, true);
  assert.equal(nodes.get("timer-action-message").textContent, "Timer updated and verified.");
  stale = true;
  await card._loadTimers(0);
  assert.equal(nodes.get("manual-form").hidden, true);
  assert.equal(descendants(nodes.get("timers").children[0]._detailsBody, (child) => child.type === "button").length, 0);
});

test("card explains why a recurring timer cannot be toggled", async () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/timers/list")) return {
        stale: false, management_available: true, total: 1,
        timers: [{
          title: "Recurring", service: "Station", begin: 100, end: 200, enabled: false, repeat: 1,
          toggle_unavailable_reason: "recurring",
        }],
      };
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  const row = nodes.get("timers").children[0];
  assert.equal(descendants(row._detailsBody, (child) => child.type === "button").length, 0);
  assert.equal(row._detailsBody.children[0].textContent,
    "Recurring timers cannot be enabled or disabled here.");
});

test("card explains why an unverified edit profile is unavailable", async () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/timers/list")) return {
        stale: false, edit_available: true, total: 1,
        timers: [{
          title: "Unknown profile", service: "Station", begin: 100, end: 200, enabled: false, repeat: 2,
          edit_unavailable_reason: "recurrence",
        }],
      };
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  const row = nodes.get("timers").children[0];
  assert.equal(descendants(row, (child) => child.textContent === "Rename").length, 0);
  assert.equal(row._detailsBody.children[0].textContent,
    "This recurrence pattern has not been verified for editing.");
});

test("card explains an ambiguous or unresolved timer edit", async () => {
  const { card, nodes } = loadCard();
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/recordings/list")) return { stale: false, total: 0, recordings: [] };
      if (message.type.endsWith("/timers/list")) return {
        stale: false, edit_available: true, total: 1,
        timers: [{
          title: "Ambiguous timer", service: "Station", begin: 100, end: 200, enabled: false, repeat: 0,
          edit_unavailable_reason: "uncertain",
        }],
      };
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  const row = nodes.get("timers").children[0];
  assert.equal(row._detailsBody.children[0].textContent,
    "This timer is ambiguous or has an unresolved edit result. Check the receiver.");
});

test("card offers guarded detail deletion for an eligible EPG timer", async () => {
  let approved = false;
  const confirmations = [];
  const { card, nodes } = loadCard({ confirm(text) { confirmations.push(text); return approved; } });
  const calls = [];
  let stale = false;
  let token = "delete-token";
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
        timers: [{ title: "Test", service: "Station", begin: 100, end: 200, enabled: true, repeat: 0, delete_token: token }],
      };
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  const row = nodes.get("timers").children[0];
  const actions = descendants(row._detailsBody, (child) => child.type === "button");
  assert.deepEqual(actions.map(visibleText), ["Delete"]);
  const header = row._headerActions;
  assertDeleteIcon(header.children[0]);
  await actions[0].listeners.click();
  assert.equal(calls.filter((call) => call.type.endsWith("/timer/manage")).length, 0);
  assert.match(confirmations[0], /Delete.*Test/);
  card._timerBusy = true;
  await card._loadTimers(0);
  const busyButton = descendants(nodes.get("timers").children[0]._detailsBody, (child) => child.type === "button")[0];
  assert.equal(busyButton.disabled, true);
  approved = true;
  await busyButton.listeners.click();
  assert.equal(calls.filter((call) => call.type.endsWith("/timer/manage")).length, 0);
  card._timerBusy = false;
  await actions[0].listeners.click();
  const request = calls.find((call) => call.type.endsWith("/timer/manage"));
  assert.equal(request.action, "delete");
  assert.equal(request.token, "delete-token");
  assert.equal(request.confirm, true);
  stale = true;
  await card._loadTimers(0);
  assert.equal(descendants(nodes.get("timers").children[0]._detailsBody, (child) => child.type === "button").length, 0);
  stale = false;
  token = null;
  await card._loadTimers(0);
  assert.equal(descendants(nodes.get("timers").children[0]._detailsBody, (child) => child.type === "button").length, 0);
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
  input.value = "Nicht unterstützt é";
  await button.listeners.click();
  assert.match(nodes.get("timer-action-message").textContent, /ASCII/);
  input.value = "Großer Preis";
  await button.listeners.click();
  const request = calls.find((call) => call.type.endsWith("/timer/rename"));
  assert.equal(request.name, "Großer Preis");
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

test("card offers only the verified one-minute timer shift in the Home Assistant time zone", async () => {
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
        timers: [{
          title: "Test", service: "Station", begin: 4102444800, end: 4102448400, enabled, repeat: 0,
          edit_token: "edit-token", reschedule_allowed: false,
          reschedule_unavailable_reason: "one_minute_only", shift_minute_allowed: true,
        }],
      };
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  const item = nodes.get("timers").children[0];
  const inputs = descendants(item, (node) => node.type === "datetime-local");
  assert.equal(inputs.length, 0);
  assert.equal(descendants(item, (child) => child.textContent === "Only a verified one-minute forward shift is available for this profile.").length, 1);
  const button = descendants(item, (child) => child.textContent === "Shift one minute later")[0];
  await button.listeners.click();
  assert.equal(calls.some((call) => call.type.endsWith("/timer/reschedule")), false);
  confirmed = true;
  await button.listeners.click();
  const request = calls.find((call) => call.type.endsWith("/timer/reschedule"));
  assert.equal(request.begin, "2100-01-01T01:01");
  assert.equal(request.end, "2100-01-01T02:01");
  assert.equal(request.token, "edit-token");
  assert.equal(request.confirm, true);
  enabled = true;
  await card._loadTimers(0);
  await descendants(nodes.get("timers"), (child) => child.textContent === "Shift one minute later")[0].listeners.click();
  const activeRequest = calls.filter((call) => call.type.endsWith("/timer/reschedule")).at(-1);
  assert.equal(activeRequest.begin, "2100-01-01T01:01");
});

test("card limits extended profiles to ASCII rename without time controls", async () => {
  const { card, nodes } = loadCard({ confirm() { return true; } });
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
        stale: false, edit_available: true, reschedule_available: true, total: 1,
        timers: [{ title: "Test", service: "Station", begin: 4102444800, end: 4102448400,
          enabled: false, repeat: 1, edit_token: "edit-token", reschedule_allowed: false, rename_ascii_only: true }],
      };
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  const item = nodes.get("timers").children[0];
  assert.equal(descendants(item, (node) => node.type === "datetime-local").length, 0);
  const label = descendants(item, (node) => node.tagName === "label" && node.children.some((child) => child.type === "text"))[0];
  assert.match(label.textContent, /ASCII only/);
  const input = label.children[0];
  const button = descendants(item, (node) => node.textContent === "Rename")[0];
  input.value = "Größer";
  await button.listeners.click();
  assert.match(nodes.get("timer-action-message").textContent, /ASCII only/);
  assert.equal(calls.some((call) => call.type.endsWith("/timer/rename")), false);
  input.value = "New name";
  await button.listeners.click();
  assert.equal(calls.find((call) => call.type.endsWith("/timer/rename")).name, "New name");
});

test("card offers a confirmed one-minute shift for eligible extended profiles", async () => {
  let confirmed = false;
  const { card, nodes } = loadCard({ confirm() { return confirmed; } });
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
        stale: false, edit_available: true, reschedule_available: true, total: 1,
        timers: [{ title: "Test", service: "Station", begin: 4102747200, end: 4102750800,
          enabled: false, repeat: 1, edit_token: "edit-token", reschedule_allowed: false,
          shift_minute_allowed: true, rename_ascii_only: true }],
      };
      return {};
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  const item = nodes.get("timers").children[0];
  assert.equal(descendants(item, (node) => node.type === "datetime-local").length, 0);
  const button = descendants(item, (node) => node.textContent === "Shift one minute later")[0];
  await button.listeners.click();
  assert.equal(calls.some((call) => call.type.endsWith("/timer/reschedule")), false);
  confirmed = true;
  await button.listeners.click();
  const request = calls.find((call) => call.type.endsWith("/timer/reschedule"));
  assert.equal(request.begin, "2100-01-04T12:01");
  assert.equal(request.end, "2100-01-04T13:01");
  assert.equal(request.token, "edit-token");
  assert.equal(request.confirm, true);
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

test("recording filters open and close without changing results or selections", async () => {
  const { card, nodes } = loadCard();
  const calls = [];
  card.setConfig({ entry_id: "entry" });
  assert.match(card.shadowRoot.innerHTML, /<button type="button" id="recording-filters-toggle"[^>]*aria-controls="recordings-form"/);
  assert.match(card.shadowRoot.innerHTML, /<form id="recordings-form" hidden>/);
  assert.doesNotMatch(card.shadowRoot.innerHTML, /id="recording-service"/);
  const button = nodes.get("recording-filters-toggle");
  const form = nodes.get("recordings-form");
  assert.equal(form.hidden, true);
  assert.equal(button["aria-expanded"], "false");
  card.hass = {
    language: "en",
    config: { time_zone: "UTC" },
    async callWS(message) {
      calls.push(message);
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/epg/bouquets")) return { bouquets: [] };
      if (message.type.endsWith("/timers/list")) return { stale: false, total: 0, timers: [] };
      if (message.type.endsWith("/autotimer/list")) return { rules: [], management_available: false };
      if (message.type.endsWith("/recordings/folders")) return { folders: [{ id: "opaque", name: "Archive" }] };
      if (message.type.endsWith("/recordings/list")) return {
        stale: false, total: 1, services: ["Station"],
        recordings: [{ title: "Test", service: "Station", recording_time: 100 }],
      };
      throw new Error("Unexpected request");
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  button.listeners.click();
  assert.equal(form.hidden, false);
  assert.equal(button["aria-expanded"], "true");
  nodes.get("recording-folder").value = "opaque";
  nodes.get("recording-query").value = "Series";
  nodes.get("recording-sort").value = "title";
  const results = nodes.get("recordings").children;
  const callCount = calls.length;
  button.listeners.click();
  assert.equal(form.hidden, true);
  assert.equal(button["aria-expanded"], "false");
  assert.equal(nodes.get("recordings").children, results);
  assert.equal(calls.length, callCount);
  button.listeners.click();
  assert.equal(form.hidden, false);
  assert.deepEqual(
    ["recording-folder", "recording-query", "recording-sort"].map((id) => nodes.get(id).value),
    ["opaque", "Series", "title"],
  );
  card.hass = { ...card._hass, language: "de" };
  assert.equal(nodes.get("recordings-form").hidden, false);
  assert.equal(nodes.get("recording-filters-toggle")["aria-expanded"], "true");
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
  assert.equal(nodes.get("recording-filters-active").hidden, true);
  assert.equal(nodes.get("recording-folder").children[1].textContent, "<Archive>");
  nodes.get("recording-folder").value = "opaque";
  await nodes.get("recording-folder").listeners.change();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(nodes.get("recording-filters-active").hidden, false);
  nodes.get("recording-query").value = " Series ";
  nodes.get("recording-sort").value = "title";
  await card._loadRecordings(50);
  const request = calls.filter((call) => call.type.endsWith("/recordings/list")).at(-1);
  assert.equal(request.folder_id, "opaque");
  assert.equal(request.query, "Series");
  assert.equal("service" in request, false);
  assert.equal(request.sort, "title");
  assert.equal(request.offset, 50);
  assert.equal(nodes.get("recording-filters-active").hidden, false);
  assert.equal(nodes.get("recording-filters-toggle")["aria-label"], "Filters or sorting active");
  await nodes.get("recording-sort").listeners.change();
  assert.equal(calls.filter((call) => call.type.endsWith("/recordings/list")).at(-1).offset, 0);
  assert.equal(calls.some((call) => "dirname" in call), false);
  nodes.get("recording-folder").value = "";
  nodes.get("recording-query").value = "";
  nodes.get("recording-sort").value = "date_desc";
  await card._loadRecordings(0);
  assert.equal(nodes.get("recording-filters-active").hidden, true);
  assert.equal(nodes.get("recording-filters-toggle")["aria-label"], "Filters");
  nodes.get("recording-query").value = "Series";
  await card._loadRecordings(0);
  assert.equal(nodes.get("recording-filters-active").hidden, false);
  nodes.get("recording-query").value = "";
  nodes.get("recording-sort").value = "date_asc";
  await card._loadRecordings(0);
  assert.equal(nodes.get("recording-filters-active").hidden, false);
});

test("recording folder failures stay visible without switching to the default snapshot", async () => {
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
      if (message.type.endsWith("/recordings/folders")) {
        if (message.folder_id) throw { code: "folders_error" };
        return { folders: [{ id: "opaque", name: "Archive" }] };
      }
      if (message.type.endsWith("/recordings/list")) {
        return { stale: false, total: 0, services: [], recordings: [] };
      }
      throw new Error("Unexpected request");
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  const select = nodes.get("recording-folder");
  select.value = "opaque";
  await select.listeners.change();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(select.value, "opaque");
  assert.match(nodes.get("recording-folders-message").textContent, /folder navigation unavailable/i);
  assert.match(nodes.get("recordings-message").textContent, /no recordings found/i);
  assert.equal(calls.filter((call) => call.type.endsWith("/recordings/list")).at(-1).folder_id, "opaque");
});

test("AutoTimer displays active-rule warnings and confirms disabled-rule actions", async () => {
  let confirmed = false;
  const { card, nodes } = loadCard({ confirm() { return confirmed; } });
  const calls = [];
  const rules = [
    {
      id: "1", name: "<Active>", match: "<script>", enabled: true, criteria: {},
      time_range: { status: "unknown" },
      channel_filters: [
        { kind: "service", status: "unresolved", name: null },
        { kind: "service", status: "lookup_unavailable", name: null },
        { kind: "service", status: "missing_reference", name: null },
      ],
      filters: [], has_other_settings: true,
    },
    { id: "2", name: "Disabled", match: "Series", enabled: false, token: "rule-token", edit_available: true, delete_available: true, criteria: { searchType: "partial" }, time_range: { status: "none" }, channel_filters: [], filters: [] },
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
  assert.equal(active.children[0].children[1].children[0].textContent, "<Active>");
  const activeBadge = active.children[0].children[2];
  assert.match(visibleText(activeBadge), /automatic recordings/);
  assert.equal(activeBadge.title, "Enabled (automatic recordings)");
  assert.equal(activeBadge.children[0]["aria-hidden"], "true");
  assert.match(activeBadge.children[0].innerHTML, /m8 12 3 3 5-6/);
  assert.match(active.children[0].children[1].children[1].textContent, /<script>/);
  assert.match(active._detailsBody.children[0].textContent, /Time range unknown/);
  assert.match(active._detailsBody.children[0].textContent, /Unknown or unresolved/);
  assert.match(active._detailsBody.children[0].textContent, /Name lookup unavailable/);
  assert.match(active._detailsBody.children[0].textContent, /Filter reference missing/);
  assert.equal(active.children.length, 2);
  const disabled = nodes.get("auto-rules").children[1];
  const disabledBadge = disabled.children[0].children[2];
  assert.equal(visibleText(disabledBadge), "Disabled");
  assert.equal(disabledBadge.title, "Disabled");
  assert.equal(disabledBadge.children[0]["aria-hidden"], "true");
  assert.match(disabledBadge.children[0].innerHTML, /M10 8v8m4-8v8/);
  assert.match(disabled._detailsBody.children[0].textContent, /Any time/);
  assert.match(disabled._detailsBody.children[0].textContent, /No channel or bouquet filters/);
  assert.equal(disabled._detailsBody.children.length, 5);
  assert.equal(visibleText(disabled._detailsBody.children[4]), "Delete");
  assertDeleteIcon(disabled._detailsBody.children[4]);
  const nameLabel = disabled._detailsBody.children[1];
  const matchLabel = disabled._detailsBody.children[2];
  assert.equal(nameLabel.textContent, "Rule name (ASCII)");
  assert.equal(matchLabel.textContent, "Match text (ASCII)");
  assert.equal(nameLabel.children[0]["aria-describedby"], nameLabel.children[1].id);
  assert.equal(matchLabel.children[0]["aria-describedby"], matchLabel.children[1].id);
  assert.match(nameLabel.children[1].textContent, /name.*display the rule/i);
  assert.match(matchLabel.children[1].textContent, /searches the EPG/i);
  nameLabel.children[0].value = "Renamed";
  matchLabel.children[0].value = "New search";
  await disabled._detailsBody.children[3].listeners.click();
  assert.equal(calls.filter((call) => call.type.endsWith("/autotimer/manage")).length, 0);
  confirmed = true;
  await disabled._detailsBody.children[3].listeners.click();
  const request = calls.find((call) => call.type.endsWith("/autotimer/manage"));
  assert.equal(request.action, "edit");
  assert.equal(request.name, "Renamed");
  assert.equal(request.match, "New search");
  assert.equal(request.token, "rule-token");
  assert.equal(request.confirm, true);
  assert.equal("enabled" in request, false);
});

test("timer and AutoTimer selections preserve drafts across rows, tabs and card widths", async () => {
  let resize;
  let observed;
  const browser = {
    confirm() { return false; },
    ResizeObserver: class {
      constructor(callback) { resize = callback; }
      observe(node) { observed = node; }
      disconnect() {}
    },
  };
  const { card, nodes } = loadCard(browser);
  card.clientWidth = 1000;
  card._connectCollectionResize();
  assert.equal(observed, card);
  card.setConfig({ entry_id: "entry" });
  card.hass = {
    config: { time_zone: "UTC" },
    async callWS(message) {
      if (message.type.endsWith("/status")) return { stale: false };
      if (message.type.endsWith("/timers/list")) return {
        stale: false, edit_available: true, total: 2,
        timers: ["First", "Second"].map((title) => ({
          title, service: "Station", begin: 100, end: 200, enabled: true, repeat: 0, edit_token: title,
        })),
      };
      if (message.type.endsWith("/recordings/list")) return { total: 0, recordings: [] };
      if (message.type.endsWith("/autotimer/list")) return {
        rules: ["One", "Two"].map((name) => ({
          id: name, name, match: "Series", enabled: false, token: name, edit_available: true,
          criteria: {}, filters: [], time_range: { status: "none" }, channel_filters: [],
        })),
      };
      return { bouquets: [], folders: [] };
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  for (const listId of ["timers", "auto-rules"]) {
    const [first, second] = nodes.get(listId).children;
    const selectFirst = first.children[0];
    const panel = first.children[1];
    const input = descendants(first._detailsBody, (node) => node.tagName === "input")[0];
    assert.equal(nodes.get(`${listId}-detail`).hidden, false);
    selectFirst.listeners.click();
    assert.equal(selectFirst["aria-expanded"], "true");
    assert.equal(panel.parentNode, nodes.get(`${listId}-detail`));
    input.value = `Draft ${listId}`;
    card.shadowRoot.activeElement = input;
    card.clientWidth = 400;
    resize();
    assert.equal(panel.parentNode, first);
    assert.equal(input.value, `Draft ${listId}`);
    assert.equal(input.focused, true);
    assert.equal(nodes.get(`${listId}-detail`).hidden, true);
    second.children[0].listeners.click();
    assert.equal(panel.hidden, true);
    selectFirst.listeners.click();
    assert.equal(panel.hidden, false);
    assert.equal(input.value, `Draft ${listId}`);
    card._layout.select("epg");
    card._layout.select(listId === "timers" ? "timers" : "autotimer");
    assert.equal(input.value, `Draft ${listId}`);
    card.clientWidth = 1000;
    resize();
    assert.equal(panel.parentNode, nodes.get(`${listId}-detail`));
    assert.equal(input.value, `Draft ${listId}`);
    selectFirst.listeners.click();
    assert.equal(panel.hidden, true);
    assert.equal(selectFirst["aria-expanded"], "false");
  }
  await card._loadTimers(0);
  assert.equal(nodes.get("timers-detail").children.length, 1);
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

test("AutoTimer confirms active creation and status changes using server capabilities", async () => {
  const confirmations = [];
  let confirmed = false;
  const { card, nodes } = loadCard({ confirm(text) { confirmations.push(text); return confirmed; } });
  const calls = [];
  const rule = {
    name: "Enabled", match: "Series", enabled: true, token: "token",
    edit_available: true, toggle_available: true, delete_available: false,
    criteria: {}, filters: [], channel_filters: [], time_range: { status: "none" },
  };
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
      if (message.type.endsWith("/autotimer/list")) return {
        rules: [rule], management_available: false, active_create_available: true,
        activation_available: true, risk_acknowledged: true, compatible: true,
      };
      if (message.type.endsWith("/autotimer/manage")) return { outcome: message.action };
      throw new Error("Unexpected request");
    },
  };
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(nodes.get("auto-active").checked, true);
  assert.equal(nodes.get("auto-active").disabled, true);
  const body = nodes.get("auto-rules").children[0]._detailsBody;
  assert.equal(body.children[4].textContent, "Disable");
  await body.children[4].listeners.click();
  assert.equal(calls.filter((call) => call.type.endsWith("/autotimer/manage")).length, 0);
  assert.match(confirmations.at(-1), /Disable rule/);
  confirmed = true;
  await body.children[4].listeners.click();
  assert.equal(calls.find((call) => call.type.endsWith("/autotimer/manage")).action, "toggle");
  card._node("auto-name").value = "New";
  card._node("auto-match").value = "Match";
  nodes.get("auto-create").listeners.submit({ preventDefault() {} });
  await new Promise((resolve) => setImmediate(resolve));
  const create = calls.filter((call) => call.type.endsWith("/autotimer/manage")).at(-1);
  assert.equal(create.action, "create");
  assert.equal(create.enabled, true);
  assert.match(confirmations.at(-1), /Create enabled/);
});
