const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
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
});

test("manual timer write probes reject missing confirmation and unsafe identities", () => {
  const start = String(Math.floor(Date.now() / 1000) + 7 * 86400);
  const end = String(Number(start) + 600);
  const names = [
    ["03 - Create manual timer.bru", "CREATE_MANUAL_TEST"],
    ["04 - Edit manual timer.bru", "EDIT_MANUAL_TEST"],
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
