const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const html = fs.readFileSync(path.resolve(__dirname, "../index.html"), "utf8");
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]).join("\n");

// Exercise the generated application's normal event handlers without a network or browser dependency.
function openPage(url = "https://example.test/planner/", storage = new Map(), acceptImport = false) {
  const elements = new Map();
  const visited = new URL(url);
  let clipboard;
  function element(id) {
    if (!elements.has(id)) {
      const listeners = {};
      elements.set(id, {
        style: {}, classList: { add() {}, remove() {}, toggle() {} }, innerHTML: "", value: "",
        addEventListener(event, cb) { listeners[event] = cb; },
        click() { listeners.click?.({ target: this }); },
        upload(data) { listeners.change({ target: { files: [data] } }); },
        getAttribute(key) { return key === "data-scen" ? id : null; },
        setAttribute() {}, appendChild() {}, add() {}
      });
    }
    return elements.get(id);
  }
  const scenarios = ["reset", "win_main", "retry_feb2", "safe_mode"].map(element);
  const page = {
    URL, atob, btoa, FileReader: class { readAsText(text) { this.onload({ target: { result: text } }); } }, Option: class {}, setTimeout() {}, innerWidth: 1300, location: visited,
    confirm() { return acceptImport; },
    history: { replaceState(_state, _title, value) { visited.href = new URL(value, visited).href; } },
    navigator: { clipboard: { writeText(value) { clipboard = value; return Promise.resolve(); } } },
    localStorage: { getItem(key) { return storage.get(key) || null; }, setItem(key, value) { storage.set(key, value); } },
    document: { getElementById: element, createElement: element, querySelectorAll(css) { return css === ".scen-btn" ? scenarios : []; } },
    addEventListener() {}
  };
  page.window = page;
  vm.runInNewContext(scripts, page);
  return { page, element, storage, copied: () => clipboard };
}

test("a shared snapshot survives on the recipient; later local edits survive reload on both sides", () => {
  const sender = openPage();
  const initial = sender.element("inputMyDev").value;
  sender.element("btnShareUrl").click();
  assert.equal(sender.page.location.hash, "");
  assert.match(sender.copied(), /#plan=/);
  sender.element("btnDevPlus").click();
  assert.equal(Number(openPage(sender.page.location.href, sender.storage).element("inputMyDev").value), Number(initial) + 0.5);

  const receiver = openPage(sender.copied());
  assert.equal(receiver.element("inputMyDev").value, initial);
  receiver.element("btnDevPlus").click();
  assert.equal(receiver.page.location.hash, "");
  const reopened = openPage(receiver.page.location.href, receiver.storage);
  assert.equal(Number(reopened.element("inputMyDev").value), Number(initial) + 0.5);
});

test("opening a shared snapshot cannot silently replace a family's existing plans", () => {
  const donor = openPage();
  donor.element("btnShareUrl").click();
  const receiver = openPage();
  receiver.element("btnDevPlus").click();
  const localValue = Number(receiver.element("inputMyDev").value);
  const retained = openPage(donor.copied(), receiver.storage);
  assert.equal(Number(retained.element("inputMyDev").value), localValue);
  assert.equal(retained.page.location.hash, "");
  const imported = openPage(donor.copied(), receiver.storage, true);
  assert.equal(Number(imported.element("inputMyDev").value), localValue - 0.5);
  assert.equal(imported.page.location.hash, "");
  assert.equal(Number(openPage(imported.page.location.href, receiver.storage).element("inputMyDev").value), localValue - 0.5);
});

test("scenarios show a preview without overwriting registered results", () => {
  const { page, element, storage } = openPage();
  page.switchMainView("branch");
  page.updateEntryField("c29:c29-1", "result", "fail");
  const before = [...storage.values()];
  const gantt = element("ganttContainer").innerHTML;
  element("win_main").click();
  assert.match(element("scenarioStatus").textContent, /仮の合否/);
  assert.notEqual(element("ganttContainer").innerHTML, gantt);
  assert.deepEqual([...storage.values()], before);
  element("reset").click();
  assert.equal(element("ganttContainer").innerHTML, gantt);
});

test("same-slot options and late morning exams get warnings; known SFC stage reaches the checklist", () => {
  const { page, element } = openPage();
  page.toggleExamInPattern("s01:01-1");
  assert.match(element("diagnosisList").innerHTML, /2\/1 AM 枠重複/);
  assert.match(element("diagnosisList").innerHTML, /午前校の終了・午後集合を要確認/);
  page.toggleExamInPattern("c20:c20-1");
  page.switchMainView("branch");
  assert.match(element("actionTimeline").innerHTML, /2\/4 時刻要確認/);
  assert.match(element("actionTimeline").innerHTML, /慶應SFC 2次（通過時）/);
});


test("invalid imports preserve all records; a partial legacy filter can be restored and undone", () => {
  const { page, element, storage } = openPage();
  element("btnDevPlus").click();
  const original = [...storage.values()][0];
  const source = JSON.parse(original);
  const file = element("inputJsonFile");
  file.upload('{"patterns":[]}');
  assert.equal([...storage.values()][0], original);
  const wrongYear = structuredClone(source);
  wrongYear.patterns[0].entries[0].key = "not-in-this-year";
  file.upload(JSON.stringify(wrongYear));
  assert.equal([...storage.values()][0], original);
  source.filters = { prefs: ["東京"] };
  source.myDev = 48;
  source.checkedTodos = null;
  source.moshi = "old-label";
  file.upload(JSON.stringify(source));
  assert.equal(Number(element("inputMyDev").value), 48);
  const imported = JSON.parse([...storage.values()][0]);
  assert.deepEqual(imported.filters.slots, ["AM", "PM"]);
  assert.deepEqual(imported.checkedTodos, {});
  assert.equal(imported.moshi, "yotsuya");
  page.performUndo();
  assert.deepEqual(JSON.parse([...storage.values()][0]), JSON.parse(original));
});

test("broken saved JSON falls back to a valid legacy plan; invalid shared data leaves it untouched", () => {
  const storage = new Map();
  const original = openPage();
  original.element("btnDevPlus").click();
  const raw = [...original.storage.values()][0];
  storage.set("juken_scheduler_2027_v8_state", '{"patterns":[null,null,null]}');
  storage.set("juken_scheduler_2027_v7_state", raw);
  const url = "https://example.test/planner/#plan=" + Buffer.from('{"p":[null,null,null]}').toString("base64");
  const recovered = openPage(url, storage);
  assert.equal(Number(recovered.element("inputMyDev").value), JSON.parse(raw).myDev);
  assert.equal(storage.get("juken_scheduler_2027_v7_state"), raw);
});
