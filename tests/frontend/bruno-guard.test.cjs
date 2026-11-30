const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

function loadGuard(filename) {
  const source = readFileSync(join(__dirname, "../../bruno/timer-write", filename), "utf8");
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
