const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const html = fs.readFileSync(process.env.JUKEN_TEST_HTML || path.resolve(__dirname, "../index.html"), "utf8");
const packaged = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(match => match[1]).join("\n");
const startup = /      loadState\(\);\s+bindEvents\(\);\s+renderAll\(\);/;

function openPage({ width = 1300, storage = new Map(), year = 2027 } = {}) {
  const elements = new Map();
  const blobs = [];
  const downloads = [];
  const classes = () => {
    const values = new Set();
    return { add(value) { values.add(value); }, remove(value) { values.delete(value); },
      toggle(value, show) { show ? values.add(value) : values.delete(value); }, contains(value) { return values.has(value); } };
  };
  function element(id) {
    if (!elements.has(id)) {
      const handlers = {};
      elements.set(id, { value: "", innerHTML: "", textContent: "", style: {}, classList: classes(), options: [],
        addEventListener(event, callback) { handlers[event] = callback; },
        click() { if (this.download) downloads.push({ href: this.href, name: this.download }); handlers.click?.({ target: this }); },
        change(value) { this.value = value; handlers.change?.({ target: this }); },
        add(option) { this.options.push(option); }, appendChild() {}, getAttribute() {}, setAttribute() {}, focus() {} });
    }
    return elements.get(id);
  }
  class PageURL extends URL {
    static createObjectURL(blob) { blobs.push(blob); return "blob:test-" + blobs.length; }
    static revokeObjectURL() {}
  }
  class FixedDate extends Date {
    constructor(...args) { super(...(args.length ? args : ["2027-01-15T00:00:00Z"])); }
    static now() { return Date.parse("2027-01-15T00:00:00Z"); }
  }
  const page = { URL: PageURL, Blob, Date: FixedDate, atob, btoa, setTimeout() {}, innerWidth: width,
    Option: class { constructor(text, value) { this.text = text; this.value = value; } },
    location: new URL("https://example.test/"), history: { replaceState() {} }, navigator: {},
    localStorage: { getItem(key) { return storage.get(key) || null; }, setItem(key, value) { storage.set(key, value); } },
    document: { getElementById: element, createElement: element, querySelectorAll() { return []; }, body: { appendChild() {}, removeChild() {} } },
    addEventListener() {}, print() {} };
  page.window = page;
  let source = packaged;
  if (year !== 2027) {
    const masterLine = source.match(/const MASTER_DATA = ([^\n]+);/);
    const master = JSON.parse(masterLine[1].replace(/2027-/g, year + "-"));
    master.meta.year = year;
    source = source.replace(masterLine[0], "const MASTER_DATA = " + JSON.stringify(master) + ";");
  }
  assert.match(source, startup);
  source = source.replace(startup, match => match + "\nwindow.inspectPlanner = { getState: () => state, EXAM_BY_KEY, getCalendarSnapshot, normalizeSavedState };");
  vm.runInNewContext(source, page);
  return { page, element, storage, blobs, downloads, model: page.inspectPlanner };
}

function fixture(app, suffix, date = "2027-02-01", slot = "AM") {
  const key = "fixture:" + suffix;
  app.model.EXAM_BY_KEY[key] = {
    key, school: { school_id: "fixture", name: "確認用" + suffix, funding: "私立", prefecture: "東京", type: "共学校" },
    exam: { exam_id: suffix, label: "第1回", date, slot, start_time: slot === "AM" ? "09:00" : "14:00",
      end_time: slot === "AM" ? "11:00" : "16:00", hensachi_yotsuya80: 50, fee_jpy: 20000,
      application_deadline: "2027-01-31", application_deadline_time: "15:00", result_date: date,
      result_datetime: date + "T18:00", enrollment_deadline: "2027-02-10", enrollment_deadline_time: "15:00",
      research_verification: { admission_year: 2027, source_url: "https://example.test/official.pdf", checked_at: "2026-12-10",
        fields: ["date", "start_time", "end_time", "application_deadline", "application_deadline_time", "result_date", "result_datetime", "enrollment_deadline", "enrollment_deadline_time"], unconfirmed_fields: ["assembly_time", "venue_note"] } }
  };
  return { key, priority: 1, role: "本命", branchRule: "always", result: "pending" };
}

test("calendar export follows the selected plan, reminder choice and skipped records", async () => {
  const app = openPage();
  const state = app.model.getState();
  state.patterns[0].entries = [fixture(app, "A"), fixture(app, "skip")];
  state.patterns[1].entries = [fixture(app, "B")];
  app.page.switchActivePattern("A");
  app.page.updateEntryField("fixture:skip", "result", "skip");
  app.element("calendarReminder").change("60");
  assert.match(app.element("calendarCounts").textContent, /書き出し 4件・通知設定 4件・日時要確認 0件/);
  assert.match(app.element("upcomingAgenda").innerHTML, /確認用A/);
  assert.doesNotMatch(app.element("upcomingAgenda").innerHTML, /確認用B|確認用skip/);
  app.element("btnExportCalendar").click();
  const ics = await app.blobs[0].text();
  assert.equal(app.downloads[0].name, "juken-2027-A.ics");
  assert.match(ics, /確認用A/);
  assert.doesNotMatch(ics, /確認用B|確認用skip/);
  assert.match(ics, /TRIGGER:-PT60M/);
  app.page.switchActivePattern("B");
  app.element("calendarReminder").change("none");
  app.element("btnExportCalendar").click();
  assert.match(await app.blobs[1].text(), /確認用B/);
  assert.doesNotMatch(await app.blobs[1].text(), /BEGIN:VALARM/);
  assert.equal(app.downloads[1].name, "juken-2027-B.ics");
});

test("phone date selection is a single day, with Jan 15 through Feb 28 available", () => {
  const app = openPage({ width: 390 });
  const picker = app.element("boardDate");
  assert.equal(picker.value, "2027-02-01");
  assert.equal(picker.options[1].value, "2027-01-15");
  assert.equal(picker.options.at(-1).value, "2027-02-28");
  assert.match(app.element("febBoardTbody").innerHTML, /data-slot-date="2027-02-01" data-slot-time="AM"/);
  assert.doesNotMatch(app.element("febBoardTbody").innerHTML, /data-slot-date="2027-02-02"/);
  picker.change("2027-02-05");
  assert.equal(app.model.getState().filters.exactDate, "2027-02-05");
  app.page.targetSlot("2027-02-05", "PM");
  assert.equal(app.model.getState().mobileSub, "finder");
  assert.equal(app.model.getState().filters.exactSlot, "PM");
  picker.change("2027-01-99");
  assert.equal(app.model.getState().boardDate, "2027-02-05");
});

test("Feb 5 stays exact and later selected exams appear in their own strip", () => {
  const app = openPage();
  app.model.getState().patterns[0].entries = [fixture(app, "fifth", "2027-02-05"), fixture(app, "sixth", "2027-02-06")];
  app.page.switchActivePattern("A");
  assert.match(app.element("febBoardTbody").innerHTML, /data-exam-key="fixture:fifth"/);
  assert.doesNotMatch(app.element("febBoardTbody").innerHTML, /data-exam-key="fixture:sixth"/);
  assert.match(app.element("laterBoardGrid").innerHTML, /data-exam-key="fixture:sixth"/);
});

test("reminder and date choices survive local reload; unsupported values cannot become alarms", () => {
  const app = openPage();
  app.element("boardDate").change("2027-02-04");
  app.element("calendarReminder").change("120");
  const restored = openPage({ storage: app.storage });
  assert.equal(restored.element("boardDate").value, "2027-02-04");
  assert.equal(restored.element("calendarReminder").value, "120");
  const invalid = JSON.parse([...app.storage.values()][0]);
  invalid.calendarReminder = -5;
  invalid.boardDate = "2027-01-99";
  const normalized = restored.model.normalizeSavedState(invalid, false);
  assert.equal(normalized.calendarReminder, 1440);
  assert.equal(normalized.boardDate, "");
  assert.match(restored.element("familySaveState").textContent, /このブラウザに保存済み/);
});

test("field status and transfer/print views distinguish unconfirmed assembly from reviewed start times", () => {
  const app = openPage();
  app.page.openSchoolDetail("s01", "01-1");
  const details = app.element("schoolDrawerBody").innerHTML;
  assert.match(details, /<dt>集合<\/dt><dd><span class="field-state-unconfirmed">未確認/);
  assert.match(details, /<dt>会場<\/dt><dd><span class="field-state-unconfirmed">未確認/);
  assert.match(details, /要項照合前/);
  assert.doesNotMatch(details, /field-state">公式確認/);
  app.page.openSchoolDetail("s16", "16-p");
  const reviewed = app.element("schoolDrawerBody").innerHTML;
  assert.match(reviewed, /<dt>開始<\/dt><dd>15:00<span class="field-state">公式確認/);
  assert.match(reviewed, /<dt>集合<\/dt><dd>14:40<span class="field-state field-state-unconfirmed">要項照合前/);
  app.model.getState().patterns[0].entries = ["s15:15-1", "s16:16-p"].map(key => ({ key, priority: 1, result: "pending" }));
  app.page.switchActivePattern("A");
  assert.match(app.element("diagnosisList").innerHTML, /集合時刻未確認/);
  assert.doesNotMatch(app.element("diagnosisList").innerHTML, /14:40/);
  app.element("btnPrint").click();
  assert.match(app.element("printSheet").innerHTML, /集合時刻未確認/);
  assert.doesNotMatch(app.element("printSheet").innerHTML, /14:40/);
});

test("board dates and weekdays follow the dataset admission year", () => {
  const app = openPage({ year: 2028 });
  assert.equal(app.element("boardDate").options[1].value, "2028-01-15");
  assert.match(app.element("febBoardThead").innerHTML, /2\/1<\/span><span[^>]*>火<\/span>/);
  assert.match(app.element("febBoardTbody").innerHTML, /data-slot-date="2028-02-05"/);
});
