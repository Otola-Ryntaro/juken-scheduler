const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const html = fs.readFileSync(process.env.JUKEN_TEST_HTML || path.resolve(__dirname, "../index.html"), "utf8");
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(match => match[1]).join("\n");
const startup = /      loadState\(\);\s+bindEvents\(\);\s+renderAll\(\);/;
const key = "juken_scheduler_2027_v8_state";
const oldIds = {
  s39: ["39-1", "39-3", "39-4"],
  c94: ["c94-1", "c94-2", "c94-3", "c94-4", "c94-5", "c94-6"],
  c80: ["c80-2", "c80-3", "c80-4"],
  s72: ["72-2", "72-3", "s72-x4", "s72-x5"]
};
const oldKeys = Object.entries(oldIds).flatMap(([sid, ids]) => ids.map(id => sid + ":" + id));
const clone = value => JSON.parse(JSON.stringify(value));

function fixtureMaster() {
  const match = scripts.match(/const MASTER_DATA = ([^\n]+);/);
  const master = JSON.parse(match[1]);
  for (const [sid, ids] of Object.entries(oldIds)) {
    const school = master.schools.find(s => s.school_id === sid);
    assert.ok(school);
    for (const id of ids) {
      const exam = school.exams.find(e => e.exam_id === id);
      assert.ok(exam, "saved legacy identity remains in the catalog: " + sid + ":" + id);
      Object.assign(exam, { lifecycle_status: "legacy_unresolved", label: "旧候補_" + id,
        replacement_exam_ids: ["fixture-official", "fixture-unknown"], legacy_reason: "公式の回次との対応を確認できません。" });
    }
    for (const [id, fee, score] of [["fixture-official", 20000, 50], ["fixture-unknown", null, null]]) {
      school.exams.push({ exam_id: id, lifecycle_status: "active", label: "公式候補_" + id,
        date: "2027-02-02", slot: "PM", subjects: "2科", hensachi_yotsuya80: score,
        application_deadline: "2027-02-01", application_deadline_time: "23:59",
        result_date: "2027-02-02", result_datetime: "2027-02-02T21:00+09:00",
        enrollment_deadline: "2027-02-03", enrollment_deadline_time: "15:00",
        start_time: "14:00", assembly_time: "13:30", end_time: "16:00", fee_jpy: fee,
        costs: { defer_available: true, defer_until: "2027-02-10T16:00+09:00", defer_deposit_jpy: 0 },
        research_verification: { admission_year: 2027, checked_at: "2026-12-11T22:00+09:00", source_url: "https://example.test/official.pdf",
          fields: ["date", "assembly_time", "start_time", "end_time", "application_deadline", "application_deadline_time", "result_date", "result_datetime", "enrollment_deadline", "enrollment_deadline_time"],
          unconfirmed_fields: ["costs.defer_available", "costs.defer_until", "costs.defer_deposit_jpy", ...(fee === null ? ["fee_jpy"] : [])] }
      });
    }
  }
  return scripts.replace(match[0], "const MASTER_DATA = " + JSON.stringify(master) + ";");
}

function savedState(entries = oldKeys.map((oldKey, i) => ({ key: oldKey, priority: i % 8 + 1, role: "希望" + i,
  branchRule: "always", result: i % 2 ? "fail" : "pass", memo: "元メモ " + i }))) {
  return { gender: "all", myDev: 50, activePatternId: "A", patterns: [
    { id: "A", name: "保存済みA", memo: "家庭の案メモ", entries },
    { id: "B", name: "B", entries: [] }, { id: "C", name: "C", entries: [] }
  ] };
}

function openPage({ storage = new Map(), url = "https://example.test/", acceptImport = true } = {}) {
  const elements = new Map();
  const visited = new URL(url);
  let clipboard;
  function element(id) {
    if (!elements.has(id)) {
      const handlers = {};
      const classes = new Set();
      elements.set(id, { value: "", innerHTML: "", textContent: "", style: {},
        classList: { add(x) { classes.add(x); }, remove(x) { classes.delete(x); },
          toggle(x, active) { active ? classes.add(x) : classes.delete(x); }, contains(x) { return classes.has(x); } },
        addEventListener(event, fn) { handlers[event] = fn; },
        click() { handlers.click?.({ target: this }); },
        upload(text) { handlers.change({ target: { files: [text] } }); },
        add() {}, appendChild() {}, setAttribute() {}, getAttribute() {}, focus() {} });
    }
    return elements.get(id);
  }
  class FixedDate extends Date {
    constructor(...args) { super(...(args.length ? args : ["2027-01-15T00:00:00Z"])); }
    static now() { return Date.parse("2027-01-15T00:00:00Z"); }
  }
  const page = { Date: FixedDate, URL, Blob, atob, btoa, innerWidth: 1300, location: visited, Option: class {}, setTimeout() {},
    confirm() { return acceptImport; },
    FileReader: class { readAsText(text) { this.onload({ target: { result: text } }); } },
    history: { replaceState(_a, _b, value) { visited.href = new URL(value, visited).href; } },
    navigator: { clipboard: { writeText(value) { clipboard = value; return Promise.resolve(); } } },
    localStorage: { getItem(k) { return storage.get(k) || null; }, setItem(k, value) { storage.set(k, value); } },
    document: { getElementById: element, querySelectorAll() { return []; }, createElement: element }, addEventListener() {} };
  page.window = page;
  vm.runInNewContext(fixtureMaster().replace(startup, startupText => startupText +
    "\nwindow.inspectLegacy = { getState: () => state, EXAM_BY_KEY, SCHOOLS, normalizeSavedState, calcPatternFees, calcPortfolioStats, getFilteredExamRecords, getCalendarSnapshot, runVisualSignals, fromYotsuya, getZoneInfo, hasDeferOrLongGrace, evalCandidateBadges, usableCosts };"), page);
  return { page, model: page.inspectLegacy, element, storage, copied: () => clipboard };
}

test("all sixteen old IDs retain family data through local reload while leaving schedules, decisions and ICS", () => {
  const original = savedState();
  const storage = new Map([[key, JSON.stringify(original)]]);
  const app = openPage({ storage });
  assert.deepEqual(clone(app.model.getState().patterns[0].entries), original.patterns[0].entries);
  assert.equal(app.model.getState().patterns[0].memo, "家庭の案メモ");
  for (const oldKey of oldKeys) assert.ok(app.element("legacyPlanList").innerHTML.includes("旧候補_" + oldKey.split(":")[1]));
  assert.doesNotMatch(app.element("febBoardTbody").innerHTML, /旧候補_/);
  assert.equal(app.model.calcPortfolioStats(app.model.getState().patterns[0]).totalEntries, 0);
  assert.equal(app.model.calcPatternFees(original.patterns[0].entries).totalDiscounted, 0);
  assert.equal(app.model.getFilteredExamRecords(false).some(record => oldKeys.includes(record.key)), false);
  assert.equal(app.model.runVisualSignals(app.model.getState().patterns[0]).length, 0);
  const snapshot = app.model.getCalendarSnapshot();
  assert.equal(snapshot.events.length, 0);
  assert.equal(snapshot.excluded.filter(item => item.code === "legacy_unresolved").length, 16);
  assert.doesNotMatch(snapshot.ics, /BEGIN:VEVENT|BEGIN:VALARM/);
  assert.match(snapshot.warnings.join(" "), /自動取消されない/);
  app.page.switchMainView("branch");
  assert.doesNotMatch(app.element("ganttContainer").innerHTML, /旧候補_/);
  app.page.switchMainView("cost");
  assert.doesNotMatch(app.element("costExamBreakdown").innerHTML, /旧候補_/);
  const reopened = openPage({ storage });
  assert.deepEqual(clone(reopened.model.getState().patterns[0].entries), original.patterns[0].entries);
});

test("explicit re-selection preserves the original result and memo; imported JSON and shared links retain the history", () => {
  const original = savedState([savedState().patterns[0].entries[0]]);
  const app = openPage({ storage: new Map([[key, JSON.stringify(original)]]) });
  assert.equal(app.page.replaceLegacyEntry("s39:39-1", "s39:fixture-official"), true);
  const state = clone(app.model.getState());
  const old = state.patterns[0].entries[0], added = state.patterns[0].entries[1];
  assert.deepEqual({ ...old, replacement_key: undefined }, { ...original.patterns[0].entries[0], replacement_key: undefined });
  assert.equal(old.replacement_key, "s39:fixture-official");
  assert.equal(added.priority, old.priority);
  assert.equal(added.role, old.role);
  assert.equal(added.memo, old.memo);
  assert.equal(added.result, "pending");
  assert.match(app.element("legacyPlanList").innerHTML, /選び直し済みの元記録/);
  assert.equal(app.model.getCalendarSnapshot().events.filter(e => e.key === "s39:fixture-official").length, 4);
  assert.equal(app.model.getCalendarSnapshot().events.some(e => e.key === old.key), false);
  const recipient = openPage();
  recipient.element("inputJsonFile").upload(JSON.stringify(state));
  assert.deepEqual(clone(recipient.model.getState().patterns), state.patterns);
  app.element("btnShareUrl").click();
  const shared = openPage({ url: app.copied() });
  assert.deepEqual(clone(shared.model.getState().patterns), state.patterns);
  app.page.performUndo();
  assert.deepEqual(clone(app.model.getState().patterns[0].entries), original.patterns[0].entries);
});

test("replacement cannot overwrite a selected target or silently replace a different school's exam", () => {
  const entries = savedState().patterns[0].entries.slice(0, 1);
  entries.push({ key: "s39:fixture-official", priority: 8, role: "既存の役割", result: "pass", branchRule: "always", memo: "既存の合否を守る" });
  const original = savedState(entries);
  const app = openPage({ storage: new Map([[key, JSON.stringify(original)]]) });
  const before = clone(app.model.getState());
  assert.equal(app.page.replaceLegacyEntry("s39:39-1", "s39:fixture-official"), false);
  assert.equal(app.page.replaceLegacyEntry("s39:39-1", "c80:fixture-official"), false);
  assert.deepEqual(clone(app.model.getState()), before);
  app.page.toggleExamInPattern("c94:c94-1");
  assert.deepEqual(clone(app.model.getState()), before);
});

test("unknown deviation is neither zero nor fifty and is selectable in its own matrix band", () => {
  const app = openPage({ storage: new Map([[key, JSON.stringify(savedState([]))]]) });
  for (const value of [null, undefined, ""]) for (const moshi of ["yotsuya", "nichinoken", "sapix", "shutoken"]) {
    assert.equal(app.model.fromYotsuya(value, moshi), null);
    assert.equal(app.model.getZoneInfo(50, value).code, "unknown");
  }
  app.page.toggleExamInPattern("s39:fixture-unknown");
  assert.equal(app.model.getState().patterns[0].entries[0].role, "未分類");
  assert.doesNotMatch(app.element("diagnosisList").innerHTML, /安全圏なし|安全校を追加/);
  app.page.switchMainView("matrix");
  assert.match(app.element("matrixTbody").innerHTML, /偏差値未確認/);
  assert.match(app.element("matrixTbody").innerHTML, /s39:fixture-unknown/);
  assert.doesNotMatch(app.element("matrixTbody").innerHTML, />null</);
  app.page.toggleExamInPattern("s39:fixture-official");
  const signals = app.model.runVisualSignals(app.model.getState().patterns[0]);
  assert.equal(signals.some(signal => signal.badge === "安全圏なし"), false);
  assert.ok(signals.some(signal => signal.verdict === "未確認 1枠は判定保留"));
});

test("unknown application charges are labelled and stale defer values cannot become benefits", () => {
  const app = openPage({ storage: new Map([[key, JSON.stringify(savedState([]))]]) });
  const unknown = app.model.EXAM_BY_KEY["s39:fixture-unknown"];
  assert.equal(app.model.hasDeferOrLongGrace(unknown.exam), false);
  assert.equal(app.model.usableCosts(unknown.exam).defer_available, null);
  assert.equal(unknown.exam.costs.defer_available, true); // Display logic never mutates source facts.
  assert.equal(app.model.evalCandidateBadges(unknown.school, unknown.exam, []).some(badge => /延納/.test(badge.text)), false);
  app.page.toggleExamInPattern("s39:fixture-unknown");
  const fees = app.model.calcPatternFees(app.model.getState().patterns[0].entries);
  assert.equal(fees.unknownFeeCount, 1);
  app.page.switchMainView("cost");
  assert.match(app.element("costVisualHeader").innerHTML, /金額未確認 1枠/);
  assert.match(app.element("costExamBreakdown").innerHTML, /未確認 1枠/);
  assert.match(app.element("costVisualHeader").innerHTML, /事前に用意する目安 判明分/);
  assert.match(app.element("costVisualHeader").innerHTML, /目安と割合に含みません/);
  assert.doesNotMatch(app.element("costVisualHeader").innerHTML, /NaN/);
});

test("school details display conditional times and charges without making them common alarm times", () => {
  const app = openPage({ storage: new Map([[key, JSON.stringify(savedState([]))]]) });
  const exam = app.model.EXAM_BY_KEY["s39:fixture-unknown"].exam;
  exam.end_time = null;
  exam.variants = [
    { condition: "Aを選択", values: { end_time: "15:00", fee_jpy: 5000 }, unconfirmed_fields: [] },
    { condition: "A・B両方を選択", values: { end_time: null, fee_jpy: 10000 }, unconfirmed_fields: ["end_time"] }
  ];
  exam.research_verification.unconfirmed_fields.push("end_time");
  app.page.openSchoolDetail("s39", "fixture-unknown");
  const details = app.element("schoolDrawerBody").innerHTML;
  assert.match(details, /方式による（下の条件を確認）/);
  assert.match(details, /科目・方式別の時間と受験料/);
  assert.match(details, /Aを選択.*15:00.*5,000/);
  assert.match(details, /A・B両方を選択.*終了 未確認.*10,000/);
  assert.equal(exam.end_time, null);
});

test("unknown announcement times cannot make same-day enrollment connections look safe", () => {
  const entries = [
    { key: "c80:fixture-official", priority: 1, role: "本命", result: "pending", branchRule: "always" },
    { key: "s39:fixture-official", priority: 2, role: "併願", result: "pending", branchRule: "always" }
  ];
  const app = openPage({ storage: new Map([[key, JSON.stringify(savedState(entries))]]) });
  const top = app.model.EXAM_BY_KEY["c80:fixture-official"].exam;
  top.result_datetime = null;
  top.research_verification.unconfirmed_fields.push("result_datetime");
  const backup = app.model.EXAM_BY_KEY["s39:fixture-official"].exam;
  backup.date = "2027-02-01";
  backup.enrollment_deadline = "2027-02-02";
  app.page.switchMainView("branch");
  const unknownBars = [...app.element("ganttContainer").innerHTML.matchAll(/h-1\.5 rounded-full opacity-75 ([^"]+)/g)].map(match => match[1]);
  assert.ok(unknownBars.includes("bg-[#5E6675]"));
  assert.equal(unknownBars.includes("bg-[#136844]"), false);
  top.result_datetime = "2027-02-02T14:00+09:00";
  top.research_verification.unconfirmed_fields = top.research_verification.unconfirmed_fields.filter(field => field !== "result_datetime");
  app.page.switchMainView("branch");
  const confirmedBars = [...app.element("ganttContainer").innerHTML.matchAll(/h-1\.5 rounded-full opacity-75 ([^"]+)/g)].map(match => match[1]);
  assert.ok(confirmedBars.includes("bg-[#136844]"));
});

test("unconfirmed annual tuition retained from prior batches is hidden in school and cost views", () => {
  const app = openPage({ storage: new Map([[key, JSON.stringify(savedState([]))]]) });
  for (const schoolId of ["c23", "c24"]) {
    const school = app.model.SCHOOLS.find(s => s.school_id === schoolId);
    const exam = school.exams.find(e => e.costs?.first_year_total_jpy > 0 && e.research_verification?.unconfirmed_fields?.includes("costs.first_year_total_jpy"));
    assert.ok(exam, schoolId + " retains the unconfirmed amount as source history");
    assert.equal(app.model.usableCosts(exam).first_year_total_jpy, null);
    app.page.openSchoolDetail(schoolId, exam.exam_id);
    assert.doesNotMatch(app.element("schoolDrawerBody").innerHTML, new RegExp(">¥" + exam.costs.first_year_total_jpy.toLocaleString("ja-JP") + "<"));
    app.page.toggleExamInPattern(schoolId + ":" + exam.exam_id);
  }
  app.page.switchMainView("cost");
  const tuition = app.element("costTuitionTable").innerHTML;
  assert.doesNotMatch(tuition, /108\.4万|105\.8万|105\.76万/);
  assert.equal((tuition.match(/諸費用は要項確認/g) || []).length, 2);
});
