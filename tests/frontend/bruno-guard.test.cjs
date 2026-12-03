const assert = require("node:assert/strict");
const { readFileSync, readdirSync } = require("node:fs");
const { join } = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

function loadGuard(filename, collection = "timer-write") {
  const source = readFileSync(join(__dirname, "../../bruno", collection, filename), "utf8");
  return source.match(/script:pre-request \{\n([\s\S]*?)\n\}/)[1];
}

function runGuard(script, requestVars, runtimeVars = {}) {
  const bru = {
    runner: { skipRequest() {} },
    getRequestVar: (key) => requestVars[key],
    setVar: (key, value) => { runtimeVars[key] = value; },
  };
  vm.runInNewContext(script, { bru });
  return runtimeVars;
}

const createGuard = loadGuard("01 - Create isolated EPG test timer.bru");
const deleteGuard = loadGuard("02 - Delete isolated test timer.bru");

test("receiver-specific request variables and confirmations start empty", () => {
  for (const collection of ["read-only", "timer-write"]) {
    const directory = join(__dirname, "../../bruno", collection);
    for (const file of readdirSync(directory).filter((name) => name.endsWith(".bru"))) {
      const source = readFileSync(join(directory, file), "utf8");
      const vars = source.match(/vars:pre-request \{\n([\s\S]*?)\n\}/);
      if (!vars) continue;
      assert.doesNotMatch(
        vars[1],
        /^[ \t]*(?:browse_(?:service|bouquet)_ref|test_\w+|confirm(?:_create|_delete)?):[ \t]*\S.*$/m,
        `${collection}/${file} has a prefilled request variable`,
      );
    }
  }
});

test("requires explicit request confirmation and valid test identity", () => {
  assert.throws(() => runGuard(createGuard, {}), /confirm_create/);
  assert.throws(
    () => runGuard(createGuard, { confirm_create: "CREATE_ONE_TEST_TIMER", test_service_ref: "test:", test_event_id: "bad" }),
    /numeric event ID/,
  );
});

test("pins the validated request identity over existing runtime variables", () => {
  const runtime = runGuard(
    createGuard,
    { confirm_create: "CREATE_ONE_TEST_TIMER", test_service_ref: "test:", test_event_id: "83" },
    { test_service_ref: "other:", test_event_id: "99" },
  );
  assert.deepEqual(runtime, { test_service_ref: "test:", test_event_id: "83" });
});

test("delete requires confirmation and a valid time range", () => {
  assert.throws(() => runGuard(deleteGuard, {}), /confirm_delete/);
  assert.throws(
    () => runGuard(deleteGuard, { confirm_delete: "DELETE_ONLY_TEST_TIMER", test_service_ref: "test:", test_timer_begin: "200", test_timer_end: "100" }),
    /exact begin\/end timestamps/,
  );
});

test("delete pins the validated test timer identity", () => {
  const runtime = runGuard(
    deleteGuard,
    { confirm_delete: "DELETE_ONLY_TEST_TIMER", test_service_ref: "test:", test_timer_begin: "100", test_timer_end: "200" },
    { test_service_ref: "other:", test_timer_begin: "300", test_timer_end: "400" },
  );
  assert.deepEqual(runtime, { test_service_ref: "test:", test_timer_begin: "100", test_timer_end: "200" });
});

test("read-only EPG probes require and pin a selected receiver reference", () => {
  const serviceGuard = loadGuard("09 - Service EPG.bru", "read-only");
  const bouquetGuard = loadGuard("10 - Bouquet EPG window.bru", "read-only");
  assert.throws(() => runGuard(serviceGuard, {}), /browse_service_ref/);
  assert.throws(() => runGuard(bouquetGuard, {}), /browse_bouquet_ref/);
  assert.equal(runGuard(serviceGuard, { browse_service_ref: "service:" }, { browse_service_ref: "other:" }).browse_service_ref, "service:");
  const bouquet = runGuard(bouquetGuard, { browse_bouquet_ref: "bouquet:" }, { browse_bouquet_ref: "other:" });
  assert.equal(bouquet.browse_bouquet_ref, "bouquet:");
  assert.match(bouquet.browse_start, /^\d+$/);
  const serviceListGuard = loadGuard("11 - Bouquet services.bru", "read-only");
  const futureGuard = loadGuard("12 - Future bouquet EPG.bru", "read-only");
  assert.throws(() => runGuard(serviceListGuard, {}), /browse_bouquet_ref/);
  assert.throws(() => runGuard(futureGuard, {}), /browse_bouquet_ref/);
  const future = runGuard(futureGuard, { browse_bouquet_ref: "bouquet:" });
  assert.equal(future.browse_bouquet_ref, "bouquet:");
  assert.ok(Number(future.browse_start) - Number(bouquet.browse_start) >= 86400);
  const twoDayGuard = loadGuard("15 - EPG window in 48 hours.bru", "read-only");
  assert.throws(() => runGuard(twoDayGuard, {}), /browse_bouquet_ref/);
  const before = Math.floor(Date.now() / 1000) + 2 * 86400;
  const twoDay = runGuard(twoDayGuard, { browse_bouquet_ref: "bouquet:" }, { browse_bouquet_ref: "other:", browse_start: "1" });
  const after = Math.floor(Date.now() / 1000) + 2 * 86400;
  assert.equal(twoDay.browse_bouquet_ref, "bouquet:");
  assert.ok(Number(twoDay.browse_start) >= before && Number(twoDay.browse_start) <= after);
});

test("48-hour EPG probe checks overlap and accepts an empty response", () => {
  const source = readFileSync(join(__dirname, "../../bruno/read-only/15 - EPG window in 48 hours.bru"), "utf8");
  const script = source.match(/tests \{\n([\s\S]*?)\n\}/)[1];
  function check(events) {
    const cases = new Map();
    vm.runInNewContext(script, {
      res: { status: 200, body: { events } },
      bru: { getVar: () => "1000" },
      test: (name, callback) => cases.set(name, callback),
      expect: (actual) => ({ to: { equal: (expected) => assert.equal(actual, expected) } }),
    });
    cases.get("Any returned events overlap the requested two-hour window")();
  }
  check([]);
  check([{ begin_timestamp: 900, duration_sec: 101 }, { begin_timestamp: 8199, duration_sec: 60 }]);
  assert.throws(() => check([{ begin_timestamp: 900, duration_sec: 100 }]));
  assert.throws(() => check([{ begin_timestamp: 8200, duration_sec: 60 }]));
  assert.throws(() => check([{ begin_timestamp: 1000, duration_sec: "bad" }]));
});

test("manual timer write probes reject missing confirmation and unsafe identities", () => {
  const start = String(Math.floor(Date.now() / 1000) + 7 * 86400);
  const end = String(Number(start) + 600);
  const names = [
    ["03 - Create manual timer.bru", "CREATE_MANUAL_TEST"],
    ["05 - Toggle manual timer.bru", "TOGGLE_MANUAL_TEST"],
    ["06 - Create recurring timer.bru", "CREATE_RECURRING_TEST"],
    ["07 - Delete test timer.bru", "DELETE_PHASE3_TEST"],
  ];
  for (const [file, confirm] of names) {
    const guard = loadGuard(file);
    const vars = { confirm, test_service_ref: "service:", test_begin: start, test_end: end, test_name: "VU-MANAGER-TEST-123" };
    assert.throws(() => runGuard(guard, { ...vars, confirm: "" }), /confirm/);
    assert.throws(() => runGuard(guard, { ...vars, test_name: "Production" }), /test timer/);
    assert.throws(() => runGuard(guard, { ...vars, test_begin: "100", test_end: "200" }), /test timer/);
    const runtime = runGuard(guard, vars, { test_service_ref: "wrong:" });
    assert.equal(runtime.test_service_ref, "service:");
    assert.equal(runtime.test_begin, start);
    assert.equal(runtime.test_end, end);
  }
});

test("property-preserving edit probe requires isolated identity and pins the validated values", () => {
  const file = "08 - Edit timer with preserved properties.bru";
  const source = readFileSync(join(__dirname, "../../bruno/timer-write", file), "utf8");
  const guard = loadGuard(file);
  const begin = String(Math.floor(Date.now() / 1000) + 7 * 86400);
  const end = String(Number(begin) + 300);
  const vars = {
    confirm: "EDIT_PRESERVATION_TEST", test_service_ref: "service:",
    test_begin: begin, test_end: end, test_name: "VU-MANAGER-TEST-EDIT2",
  };
  assert.throws(() => runGuard(guard, { ...vars, confirm: "" }), /confirm/);
  assert.throws(() => runGuard(guard, { ...vars, test_name: "Production" }), /test timer/);
  assert.throws(() => runGuard(guard, { ...vars, test_begin: "100", test_end: "200" }), /test timer/);
  const runtime = runGuard(guard, vars, { test_service_ref: "other:", edited_name: "Production" });
  assert.equal(runtime.test_service_ref, "service:");
  assert.equal(runtime.test_begin, begin);
  assert.equal(runtime.test_end, end);
  assert.equal(runtime.edited_name, "VU-MANAGER-TEST-EDIT2-EDITED");
  for (const param of [
    "description: VU-MANAGER-DESCRIPTION-TEST", "disabled: 1", "justplay: 0",
    "afterevent: 3", "repeated: 0", "vpsplugin_enabled: 0",
    "vpsplugin_overwrite: 0", "vpsplugin_time: -1",
  ]) assert.ok(source.includes(param), `Missing candidate parameter ${param}`);
});

test("VPS edit probe requires confirmation, isolated identity and pinned VPS settings", () => {
  const file = "09 - Edit timer with VPS enabled.bru";
  const source = readFileSync(join(__dirname, "../../bruno/timer-write", file), "utf8");
  const guard = loadGuard(file);
  const begin = String(Math.floor(Date.now() / 1000) + 7 * 86400);
  const end = String(Number(begin) + 300);
  const vars = {
    confirm: "EDIT_VPS_PRESERVATION_TEST", test_service_ref: "service:",
    test_begin: begin, test_end: end, test_name: "VU-MANAGER-TEST-VPS",
  };
  assert.throws(() => runGuard(guard, { ...vars, confirm: "" }), /confirm/);
  assert.throws(() => runGuard(guard, { ...vars, test_name: "Production" }), /test timer/);
  assert.throws(() => runGuard(guard, { ...vars, test_begin: "100", test_end: "200" }), /test timer/);
  assert.throws(() => runGuard(guard, { ...vars, test_end: String(Number(begin) + 1801) }), /test timer/);
  const runtime = runGuard(guard, vars, { test_service_ref: "other:", edited_name: "Production" });
  assert.equal(runtime.test_service_ref, "service:");
  assert.equal(runtime.test_begin, begin);
  assert.equal(runtime.test_end, end);
  assert.equal(runtime.edited_name, "VU-MANAGER-TEST-VPS-EDITED");
  for (const param of [
    "description: VU-MANAGER-DESCRIPTION-TEST", "disabled: 1", "justplay: 0",
    "afterevent: 3", "repeated: 0", "vpsplugin_enabled: 1",
    "vpsplugin_overwrite: 1", "vpsplugin_time: -1",
  ]) assert.ok(source.includes(param), `Missing candidate parameter ${param}`);
  assert.match(source, /vars:pre-request \{\s*test_service_ref:\s*\n\s*test_begin:\s*\n\s*test_end:\s*\n\s*test_name:\s*\n\s*confirm:\s*\n\}/);
});

test("time edit probe requires an isolated timer and pins a one-minute shift", () => {
  const file = "10 - Edit isolated timer time.bru";
  const source = readFileSync(join(__dirname, "../../bruno/timer-write", file), "utf8");
  const guard = loadGuard(file);
  const begin = String(Math.floor(Date.now() / 1000) + 7 * 86400);
  const end = String(Number(begin) + 480);
  const vars = {
    confirm: "EDIT_TIMER_TIME_TEST", test_service_ref: "service:",
    test_begin: begin, test_end: end, test_name: "VU-MANAGER-TEST-VPS",
  };
  assert.throws(() => runGuard(guard, { ...vars, confirm: "" }), /confirm/);
  assert.throws(() => runGuard(guard, { ...vars, test_name: "Production" }), /test timer/);
  assert.throws(() => runGuard(guard, { ...vars, test_begin: "100", test_end: "200" }), /test timer/);
  assert.throws(() => runGuard(guard, { ...vars, test_end: String(Number(begin) + 1801) }), /test timer/);
  const runtime = runGuard(guard, vars, { test_service_ref: "other:", edited_begin: "100", edited_end: "200" });
  assert.equal(runtime.test_service_ref, "service:");
  assert.equal(runtime.test_begin, begin);
  assert.equal(runtime.test_end, end);
  assert.equal(runtime.test_name, vars.test_name);
  assert.equal(runtime.edited_begin, String(Number(begin) + 60));
  assert.equal(runtime.edited_end, String(Number(end) + 60));
  for (const param of [
    "begin: {{edited_begin}}", "end: {{edited_end}}", "beginOld: {{test_begin}}",
    "endOld: {{test_end}}", "name: {{test_name}}", "disabled: 1", "repeated: 0",
    "description: VU-MANAGER-DESCRIPTION-TEST", "vpsplugin_enabled: 0",
    "vpsplugin_overwrite: 0", "vpsplugin_time: -1",
  ]) assert.ok(source.includes(param), `Missing candidate parameter ${param}`);
  assert.match(source, /vars:pre-request \{\s*test_service_ref:\s*\n\s*test_begin:\s*\n\s*test_end:\s*\n\s*test_name:\s*\n\s*confirm:\s*\n\}/);
});

test("active timer edit probe requires confirmation and pins the isolated identity", () => {
  const file = "11 - Edit active isolated timer.bru";
  const source = readFileSync(join(__dirname, "../../bruno/timer-write", file), "utf8");
  const guard = loadGuard(file);
  const begin = String(Math.floor(Date.now() / 1000) + 7 * 86400);
  const end = String(Number(begin) + 300);
  const vars = {
    confirm: "EDIT_ACTIVE_TIMER_TEST", test_service_ref: "service:",
    test_begin: begin, test_end: end, test_name: "VU-MANAGER-TEST-ACTIVE",
  };
  assert.throws(() => runGuard(guard, { ...vars, confirm: "" }), /confirm/);
  assert.throws(() => runGuard(guard, { ...vars, test_name: "Production" }), /test timer/);
  assert.throws(() => runGuard(guard, { ...vars, test_begin: "100", test_end: "200" }), /test timer/);
  assert.throws(() => runGuard(guard, { ...vars, test_end: String(Number(begin) + 1801) }), /test timer/);
  const runtime = runGuard(guard, vars, { test_service_ref: "other:", edited_name: "Production" });
  assert.equal(runtime.test_service_ref, "service:");
  assert.equal(runtime.test_begin, begin);
  assert.equal(runtime.test_end, end);
  assert.equal(runtime.edited_name, `${vars.test_name}-EDITED`);
  for (const param of [
    "description: VU-MANAGER-DESCRIPTION-TEST", "disabled: 0", "justplay: 0",
    "afterevent: 3", "repeated: 0", "vpsplugin_enabled: 0",
    "vpsplugin_overwrite: 0", "vpsplugin_time: -1",
  ]) assert.ok(source.includes(param), `Missing candidate parameter ${param}`);
  assert.match(source, /vars:pre-request \{\s*test_service_ref:\s*\n\s*test_begin:\s*\n\s*test_end:\s*\n\s*test_name:\s*\n\s*confirm:\s*\n\}/);
});
