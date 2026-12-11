const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { execFileSync } = require("node:child_process");
const { buildCalendar } = require("../scripts/ui/calendar.js");

const MODULE = path.resolve(__dirname, "../scripts/ui/calendar.js");
const NOW = "2026-12-11T12:00:00Z";
const VERIFIED_FIELDS = ["date", "assembly_time", "start_time", "end_time", "application_deadline", "application_deadline_time", "result_date", "result_datetime", "enrollment_deadline", "enrollment_deadline_time"];

function fixture() {
  const school = { school_id: "s15", name: "テスト女子校", station: "学校最寄駅", admissions_source: { year: 2027, url: "https://school.example/admissions/" } };
  const exam = {
    exam_id: "15-1", label: "第1回", date: "2027-02-01", slot: "AM", subjects: "国語・算数", provisional: false,
    assembly_time: "08:20", start_time: "09:00", end_time: "12:10",
    application_deadline: "2027-01-31", application_deadline_time: "23:00",
    result_date: "2027-02-01", result_datetime: "2027-02-01T18:00",
    enrollment_deadline: "2027-02-06", enrollment_deadline_time: "15:00",
    costs: { defer_note: "延納は申請・一部納入が条件。", defer_until: "2027-02-10T12:00" },
    research_verification: {
      admission_year: 2027, source_url: "https://school.example/2027.pdf", checked_at: "2026-12-11T09:00:00+09:00",
      fields: VERIFIED_FIELDS.slice(), unconfirmed_fields: []
    }
  };
  return { entries: [{ key: "s15:15-1", result: "pending", branchRule: "always" }], examByKey: { "s15:15-1": { school, exam } }, admissionYear: 2027, now: NOW };
}

function examOf(options) { return options.examByKey["s15:15-1"].exam; }
function eventOf(result, kind) { return result.events.find(event => event.kind === kind); }

// Small independent reader of the emitted RFC 5545 components. It unfolds
// physical lines before parsing, preserves parameters, and separates VALARM
// from VEVENT properties. Assertions below inspect parsed dates and alarms,
// rather than trusting buildCalendar's parallel events metadata.
function readCalendar(ics) {
  assert.equal(ics.replace(/\r\n/g, "").includes("\n"), false, "all line endings must be CRLF");
  const logical = ics.replace(/\r\n[ \t]/g, "").split("\r\n").filter(Boolean);
  const stack = [];
  let calendar;
  for (const line of logical) {
    const colon = line.indexOf(":");
    assert.ok(colon > 0, "every logical line has a property name and value");
    const header = line.slice(0, colon).split(";");
    const name = header[0];
    const value = line.slice(colon + 1);
    if (name === "BEGIN") {
      const component = { type: value, properties: [], children: [] };
      if (stack.length) stack.at(-1).children.push(component);
      else { assert.equal(calendar, undefined); calendar = component; }
      stack.push(component);
    } else if (name === "END") {
      assert.equal(stack.at(-1)?.type, value);
      stack.pop();
    } else {
      assert.ok(stack.length);
      stack.at(-1).properties.push({ name, parameters: header.slice(1), value });
    }
  }
  assert.equal(stack.length, 0);
  assert.equal(calendar.type, "VCALENDAR");
  return calendar;
}

function property(component, name) { return component.properties.find(item => item.name === name); }
function textValue(component, name) { return property(component, name)?.value.replace(/\\([nN,;\\])/g, (_all, escaped) => /[nN]/.test(escaped) ? "\n" : escaped); }
function parsedEvent(result, kind) {
  const event = eventOf(result, kind);
  return readCalendar(result.ics).children.find(item => property(item, "UID").value === event.uid);
}

test("trusted milestones parse as exact Japan instants, with relative DISPLAY alarms and no invented duration", () => {
  const options = fixture();
  const result = buildCalendar(options);
  const parsed = readCalendar(result.ics);
  assert.equal(parsed.children.length, 4);
  assert.equal(property(parsed, "VERSION").value, "2.0");
  assert.equal(property(parsedEvent(result, "exam"), "DTSTART").value, "20270131T232000Z");
  assert.equal(property(parsedEvent(result, "exam"), "DTEND").value, "20270201T031000Z");
  assert.equal(property(parsedEvent(result, "application"), "DTSTART").value, "20270131T140000Z");
  assert.equal(property(parsedEvent(result, "result"), "DTSTART").value, "20270201T090000Z");
  assert.equal(property(parsedEvent(result, "enrollment"), "DTSTART").value, "20270206T060000Z");
  for (const component of parsed.children) {
    assert.equal(component.type, "VEVENT");
    assert.equal(property(component, "CLASS").value, "PRIVATE");
    assert.equal(component.children.length, 1);
    assert.equal(component.children[0].type, "VALARM");
    assert.equal(property(component.children[0], "ACTION").value, "DISPLAY");
    assert.equal(property(component.children[0], "TRIGGER").value, "-PT1440M");
    assert.ok(textValue(component.children[0], "DESCRIPTION"));
    if (component !== parsedEvent(result, "exam") && !textValue(component, "SUMMARY").includes("受験・集合")) assert.equal(property(component, "DTEND"), undefined);
  }
  delete examOf(options).end_time;
  const withoutEnd = buildCalendar(options);
  assert.equal(property(parsedEvent(withoutEnd, "exam"), "DTEND"), undefined);
  assert.match(eventOf(withoutEnd, "exam").description, /終了時刻は未確認/);
});

test("legacy flags and school-wide source summaries never authorize alarms; unknown exam times stay all-day references", () => {
  const options = fixture();
  const exam = examOf(options);
  delete exam.research_verification;
  const result = buildCalendar(options);
  assert.equal(result.events.length, 1);
  const event = eventOf(result, "exam");
  assert.equal(event.allDay, true);
  assert.equal(event.verified, false);
  assert.match(event.summary, /AM.*参考・時刻未確認/);
  assert.equal(result.excluded.filter(item => item.code === "unverified_date").length, 3);
  assert.doesNotMatch(result.ics, /BEGIN:VALARM/);
  const component = parsedEvent(result, "exam");
  assert.deepEqual(property(component, "DTSTART").parameters, ["VALUE=DATE"]);
  assert.equal(property(component, "DTSTART").value, "20270201");
  assert.equal(property(component, "DTEND").value, "20270202", "all-day end is exclusive");
});

test("only confirmed dates become date-only deadline records; time, partial metadata and provisional records do not get alarms", () => {
  const options = fixture();
  const exam = examOf(options);
  exam.research_verification.fields = ["date", "application_deadline", "result_date", "enrollment_deadline"];
  let result = buildCalendar(options);
  assert.equal(result.events.length, 4);
  assert.ok(result.events.every(event => event.allDay && event.dateVerified && !event.timeVerified && event.alarmMinutes === null));
  assert.doesNotMatch(result.ics, /BEGIN:VALARM/);
  assert.match(eventOf(result, "application").summary, /時刻未確認/);
  exam.research_verification.fields = VERIFIED_FIELDS.slice();
  exam.provisional = true;
  result = buildCalendar(options);
  assert.equal(result.events.length, 1);
  assert.equal(eventOf(result, "exam").verified, false);
  assert.doesNotMatch(result.ics, /BEGIN:VALARM/);
  exam.provisional = false;
  exam.research_verification.source_url = "";
  result = buildCalendar(options);
  assert.equal(result.events.length, 1);
  assert.doesNotMatch(result.ics, /BEGIN:VALARM/);
});

test("field-level exclusions override confirmation and reception closing never becomes assembly", () => {
  const options = fixture();
  const exam = examOf(options);
  exam.slot = "PM";
  exam.start_time = null;
  exam.assembly_time = null;
  exam.pm_assembly_time = "14:40";
  exam.reception_closes = "14:40";
  exam.research_verification.fields.push("pm_assembly_time", "reception_closes");
  exam.research_verification.unconfirmed_fields = ["pm_assembly_time", "assembly_time", "application_deadline_time"];
  let result = buildCalendar(options);
  assert.equal(eventOf(result, "exam").allDay, true);
  assert.match(eventOf(result, "exam").description, /受付締切: 14:40（集合時刻とは別）/);
  assert.doesNotMatch(eventOf(result, "exam").description, /集合: 14:40/);
  assert.equal(eventOf(result, "application").allDay, true);
  exam.research_verification.unconfirmed_fields = [];
  exam.end_time = "16:00";
  result = buildCalendar(options);
  assert.equal(eventOf(result, "exam").start, "2027-02-01T05:40:00.000Z");
  assert.match(eventOf(result, "exam").summary, /受験・集合/);
  exam.assembly_time = "14:20";
  result = buildCalendar(options);
  assert.equal(eventOf(result, "exam").allDay, true);
  assert.match(eventOf(result, "exam").description, /時刻同士に矛盾/);
});

test("invalid dates and ambiguous times are rejected instead of normalized or guessed", () => {
  const options = fixture();
  const exam = examOf(options);
  exam.date = "2027-02-29";
  exam.application_deadline_time = "24:00";
  exam.enrollment_deadline = "2027-02-30";
  let result = buildCalendar(options);
  assert.equal(eventOf(result, "exam"), undefined);
  assert.equal(eventOf(result, "enrollment"), undefined);
  assert.equal(result.events.length, 0, "an invalid parent exam must not generate trusted reminders");
  assert.doesNotMatch(result.ics, /20270302/);
  exam.date = "2027-02-01";
  exam.assembly_time = "08:10〜08:30";
  exam.start_time = null;
  result = buildCalendar(options);
  assert.equal(eventOf(result, "exam").allDay, true);
  assert.equal(eventOf(result, "application").allDay, true);
  exam.date = "2028-02-29";
  options.admissionYear = 2028;
  exam.research_verification.admission_year = 2028;
  result = buildCalendar(options);
  assert.equal(eventOf(result, "exam").start, "2028-02-29");
  assert.equal(eventOf(result, "exam").end, "2028-03-01");
});

test("admission year trust is strict, but a preceding December deadline belongs to the same admission cycle", () => {
  const options = fixture();
  const exam = examOf(options);
  exam.application_deadline = "2026-12-31";
  let result = buildCalendar(options);
  assert.equal(eventOf(result, "application").start, "2026-12-31T14:00:00.000Z");
  assert.equal(eventOf(result, "application").alarmMinutes, 1440);
  exam.research_verification.admission_year = 2026;
  result = buildCalendar(options);
  assert.equal(result.events.length, 1);
  assert.doesNotMatch(result.ics, /BEGIN:VALARM/);
  exam.research_verification.admission_year = 2027;
  exam.application_deadline = "2025-12-31";
  exam.date = "2026-02-01";
  result = buildCalendar(options);
  assert.equal(eventOf(result, "application"), undefined);
  assert.equal(eventOf(result, "exam"), undefined);
  assert.ok(result.excluded.some(item => item.code === "invalid_or_out_of_cycle_date"));
});

test("a future or missing evidence timestamp cannot confer trust; fractional ISO evidence timestamps work", () => {
  const options = fixture();
  const exam = examOf(options);
  for (const checked of [null, "2026-12-12", "2026-02-30", "2026-12-11T09:00:00"]) {
    exam.research_verification.checked_at = checked;
    const result = buildCalendar(options);
    assert.equal(result.events.length, 1, String(checked));
    assert.doesNotMatch(result.ics, /BEGIN:VALARM/);
  }
  exam.research_verification.checked_at = "2026-12-11T09:00:00.123456+09:00";
  assert.equal(buildCalendar(options).events.filter(event => event.alarmMinutes !== null).length, 4);
});

test("past records remain visible but past event times and elapsed reminder triggers never receive VALARM", () => {
  const options = fixture();
  options.now = "2027-02-01T01:00:00Z";
  const result = buildCalendar(options);
  assert.equal(result.events.length, 4);
  assert.equal(eventOf(result, "application").alarmMinutes, null);
  assert.equal(eventOf(result, "exam").alarmMinutes, null);
  assert.equal(eventOf(result, "result").alarmMinutes, null);
  assert.match(eventOf(result, "result").alarmReason, /事前通知の時刻が経過済み/);
  assert.equal(eventOf(result, "enrollment").alarmMinutes, 1440);
  assert.equal(readCalendar(result.ics).children.flatMap(component => component.children).length, 1);
  options.reminderMinutes = 60;
  assert.equal(eventOf(buildCalendar(options), "result").alarmMinutes, 60);
});

test("conflicting result dates and impossible same-day chronology cannot produce deadline events or alarms", () => {
  let options = fixture();
  examOf(options).result_date = "2027-02-02";
  let result = buildCalendar(options);
  assert.equal(eventOf(result, "result"), undefined);
  assert.ok(result.excluded.some(item => item.kind === "result" && item.code === "conflicting_date"));
  options = fixture();
  const exam = examOf(options);
  exam.application_deadline = "2027-02-01";
  exam.application_deadline_time = "10:00";
  exam.result_datetime = "2027-02-01T08:00";
  exam.enrollment_deadline = "2027-02-01";
  exam.enrollment_deadline_time = "07:00";
  result = buildCalendar(options);
  assert.equal(result.events.length, 1);
  assert.equal(result.excluded.filter(item => item.code === "conflicting_time").length, 3);
});

test("UTF-8 folding, TEXT escaping, and component injection survive an independent parse", () => {
  const options = fixture();
  const special = "学校,分校;南\\北\r\nBEGIN:VEVENT\n" + "桜🌸".repeat(35) + "\u0000\uD800";
  options.examByKey["s15:15-1"].school.name = special;
  examOf(options).venue = "校舎,A;教室\\3\n2階";
  examOf(options).research_verification.fields.push("venue");
  const result = buildCalendar(options);
  for (const physical of result.ics.split("\r\n")) {
    assert.ok(Buffer.byteLength(physical, "utf8") <= 75, "physical lines are at most 75 octets");
    assert.equal(Buffer.from(physical, "utf8").toString("utf8"), physical, "folds do not split Unicode code points");
  }
  const parsed = readCalendar(result.ics);
  assert.equal(parsed.children.length, 4, "untrusted text cannot create components");
  assert.equal(textValue(parsedEvent(result, "exam"), "SUMMARY"), eventOf(result, "exam").summary);
  assert.equal(textValue(parsedEvent(result, "exam"), "DESCRIPTION"), eventOf(result, "exam").description);
  assert.equal(textValue(parsedEvent(result, "exam"), "LOCATION"), "校舎,A;教室\\3\n2階");
  assert.match(eventOf(result, "exam").summary, /\uFFFD/);
});

test("UIDs are deduplicated and stable across reordered plans, changed dates, and reminder changes; snapshots have update timestamps", () => {
  const options = fixture();
  options.entries.push({ ...options.entries[0] });
  const before = buildCalendar(options);
  assert.equal(before.events.length, 4);
  assert.equal(new Set(before.events.map(event => event.uid)).size, 4);
  examOf(options).enrollment_deadline = "2027-02-07";
  options.reminderMinutes = 60;
  options.now = "2026-12-12T12:00:00Z";
  options.entries.reverse();
  const after = buildCalendar(options);
  for (const event of before.events) assert.equal(eventOf(after, event.kind).uid, event.uid);
  assert.notEqual(eventOf(before, "enrollment").start, eventOf(after, "enrollment").start);
  assert.equal(property(parsedEvent(before, "enrollment"), "LAST-MODIFIED").value, "20261211T120000Z");
  assert.equal(property(parsedEvent(after, "enrollment"), "LAST-MODIFIED").value, "20261212T120000Z");
  assert.match(after.warnings.join("\n"), /自動同期されず/);
});

test("skipped, unknown, contradictory duplicate entries and failed enrollment do not create misleading records", () => {
  const options = fixture();
  options.entries[0].result = "skip";
  let result = buildCalendar(options);
  assert.equal(result.events.length, 0);
  assert.equal(result.excluded[0].code, "skipped");
  options.entries = [{ key: "missing" }];
  result = buildCalendar(options);
  assert.equal(result.excluded[0].code, "unknown_exam");
  options.entries = [{ key: "s15:15-1", result: "pending" }, { key: "s15:15-1", result: "skip" }];
  result = buildCalendar(options);
  assert.equal(result.events.length, 0);
  assert.equal(result.excluded[0].code, "conflicting_entry");
  options.entries = [{ key: "s15:15-1", result: "fail" }];
  assert.equal(eventOf(buildCalendar(options), "enrollment"), undefined);
});

test("additional deadlines need granular per-item evidence, keep conditions, and never replace the normal enrollment deadline", () => {
  const options = fixture();
  const exam = examOf(options);
  options.entries[0].branchRule = "if_prev_fail";
  exam.venue = null;
  exam.venue_note = "学校以外の会場を選ぶ場合があります。受験票を確認。";
  exam.additional_deadlines = [{
    id: "defer_payment", label: "延納後残額納入", date: "2027-02-10", time: "12:00", condition: "所定の申請と一次金納入が済んでいる場合", note: "振込手続完了時点",
    status: "confirmed", source_url: "https://school.example/2027-fees.pdf", source_locator: "p.5 延納欄", checked_at: "2026-12-11T09:00:00+09:00"
  }];
  exam.research_verification.fields.push("additional_deadlines.defer_payment.date", "additional_deadlines.defer_payment.time");
  let result = buildCalendar(options);
  assert.equal(result.events.length, 5);
  assert.equal(eventOf(result, "additional:defer_payment").start, "2027-02-10T03:00:00.000Z");
  assert.match(eventOf(result, "additional:defer_payment").summary, /条件あり/);
  assert.match(eventOf(result, "additional:defer_payment").description, /一次金納入/);
  assert.match(eventOf(result, "exam").description, /前の受験が不合格の場合/);
  assert.match(eventOf(result, "exam").description, /試験会場: 未確認/);
  assert.equal(property(parsedEvent(result, "exam"), "LOCATION"), undefined);
  assert.equal(eventOf(result, "enrollment").start, "2027-02-06T06:00:00.000Z");
  exam.research_verification.unconfirmed_fields = ["additional_deadlines.defer_payment.time"];
  result = buildCalendar(options);
  assert.equal(eventOf(result, "additional:defer_payment").allDay, true);
  exam.research_verification.unconfirmed_fields = ["additional_deadlines"];
  assert.equal(eventOf(buildCalendar(options), "additional:defer_payment"), undefined);
  exam.research_verification.unconfirmed_fields = [];
  exam.additional_deadlines[0].status = "conflict";
  assert.equal(eventOf(buildCalendar(options), "additional:defer_payment"), undefined);
});

test("user notification choices never bypass evidence and no-notification choices omit VALARM", () => {
  const options = fixture();
  for (const value of [null, false, "none", -1, 2.5, "invalid"]) {
    options.reminderMinutes = value;
    const result = buildCalendar(options);
    assert.equal(result.events.length, 4);
    assert.doesNotMatch(result.ics, /BEGIN:VALARM/, String(value));
  }
  options.reminderMinutes = "60";
  assert.equal(eventOf(buildCalendar(options), "exam").alarmMinutes, 60);
  options.reminderMinutes = 0;
  assert.match(buildCalendar(options).ics, /TRIGGER:PT0M\r\n/);
  delete examOf(options).research_verification;
  assert.doesNotMatch(buildCalendar(options).ics, /BEGIN:VALARM/);
});

test("browser module runs offline without DOM/storage and produces the same calendar in different OS timezones", () => {
  const browser = { window: {}, fetch() { throw new Error("network must not be used"); } };
  Object.defineProperty(browser, "localStorage", { get() { throw new Error("storage must not be used"); } });
  vm.runInNewContext(fs.readFileSync(MODULE, "utf8"), browser);
  assert.equal(typeof browser.window.JukenCalendar.buildCalendar, "function");
  assert.equal(browser.window.JukenCalendar.buildCalendar(fixture()).ics, buildCalendar(fixture()).ics);
  const script = "const {buildCalendar}=require(process.argv[1]); process.stdout.write(buildCalendar(JSON.parse(process.argv[2])).ics);";
  const calendars = ["UTC", "Asia/Tokyo", "America/Los_Angeles"].map(TZ => execFileSync(process.execPath, ["-e", script, MODULE, JSON.stringify(fixture())], { env: { ...process.env, TZ }, encoding: "utf8" }));
  assert.equal(calendars[0], calendars[1]);
  assert.equal(calendars[1], calendars[2]);
  assert.throws(() => buildCalendar({ ...fixture(), now: "2026-12-11T12:00:00" }), /タイムゾーン/);
});
