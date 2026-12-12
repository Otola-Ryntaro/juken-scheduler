const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

function decisionModel() {
  const html = fs.readFileSync(path.join(__dirname, "../index.html"), "utf8");
  const app = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(match => match[1]).join("\n");
  // Inspect the actual packaged application logic with no DOM or external dependencies.
  const startup = /      loadState\(\);\s+bindEvents\(\);\s+renderAll\(\);/;
  assert.match(app, startup);
  const context = { window: {}, document: { getElementById: () => ({}) } };
  vm.runInNewContext(app.replace(startup, "Object.assign(window, { EXAM_BY_KEY, state, calcPortfolioStats, getFilteredExamRecords, calcPatternFees, evalPostApplicationStatus });"), context);
  return context.window;
}

test("filing windows use known Japan times, priority and mail requirements", () => {
  const model = decisionModel();
  const before = { key: "test:before", priority: 1 };
  const next = { key: "test:next", priority: 2 };
  const previousExam = { date: "2027-02-01", slot: "AM", result_datetime: "2027-02-01T14:00" };
  const nextExam = { date: "2027-02-02", slot: "AM", application_deadline: "2027-02-01" };
  const school = { name: "テスト校", funding: "私立" };
  model.EXAM_BY_KEY[before.key] = { exam: previousExam, school };
  model.EXAM_BY_KEY[next.key] = { exam: nextExam, school };
  const status = () => model.evalPostApplicationStatus(next, [before, next]).code;
  for (const [time, expected] of [["14:29", "pre"], ["14:30", "tight"], ["15:29", "tight"], ["15:30", "ok"]]) {
    nextExam.application_deadline_time = time;
    assert.equal(status(), expected);
  }
  nextExam.mail_required = true;
  assert.equal(status(), "pre");
  nextExam.mail_required = false;
  nextExam.provisional = true;
  assert.equal(status(), "unknown");
  nextExam.provisional = false;
  delete previousExam.result_datetime;
  previousExam.result_date = "2027-02-01";
  assert.equal(status(), "unknown");
  delete nextExam.application_deadline_time;
  assert.equal(status(), "unknown");
});

test("school data and search distinguish English qualification rounds and single-round charges", () => {
  const model = decisionModel();
  model.state.filters.tags = ["eiken"];
  const records = model.getFilteredExamRecords(false);
  assert.deepEqual(Array.from(records.filter(r => r.school.name === "三輪田学園"), r => r.exam.exam_id), ["16-1", "16-2"]);
  const total = key => model.calcPatternFees([{ key, priority: 1 }]).totalDiscounted;
  assert.equal(total("s15:15-p"), 10000);
  assert.equal(total("s15:15-1"), 23000);
  assert.equal(model.EXAM_BY_KEY["s15:15-1"].exam.costs.enrollment_payment_jpy, 297000);
});

test("the plan counts days once and omits skipped entries", () => {
  const model = decisionModel();
  const plan = { entries: [
    { key: "s15:15-2", priority: 1 }, { key: "s15:15-p", priority: 2 },
    { key: "s15:15-3", priority: 3, result: "skip" }
  ] };
  const stats = model.calcPortfolioStats(plan);
  assert.equal(stats.examDays, 1);
  assert.equal(stats.totalEntries, 2);
  assert.equal(stats.uniqueSchools, 1);
  assert.equal(stats.topCount, 2);
});
