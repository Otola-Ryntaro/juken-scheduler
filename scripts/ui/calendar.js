/* Offline iCalendar export. No network, storage, permissions, or device APIs.
 * Dates belong to the admission cycle; source confirmation is per field.
 * RFC 5545: https://www.rfc-editor.org/rfc/rfc5545.html
 */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.JukenCalendar = api;
})(typeof window !== "undefined" ? window : null, function () {
  "use strict";

  const DAY = 86400000;
  const MINUTE = 60000;
  const JAPAN_OFFSET = 9 * 60 * MINUTE;
  const own = (object, key) => Object.prototype.hasOwnProperty.call(object, key);
  const pad = value => String(value).padStart(2, "0");

  function cleanText(value) {
    // Unpaired surrogates are not valid UTF-8. Replace them before byte folding.
    let result = "";
    for (const character of String(value == null ? "" : value)) {
      const code = character.codePointAt(0);
      result += code >= 0xD800 && code <= 0xDFFF ? "\uFFFD" : character;
    }
    return result.replace(/\r\n?/g, "\n").replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g, "");
  }

  function escapeText(value) {
    return cleanText(value).replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\n/g, "\\n");
  }

  function foldLine(value) {
    const lines = [];
    let current = "";
    let bytes = 0;
    for (const character of value) {
      const code = character.codePointAt(0);
      const size = code <= 0x7F ? 1 : code <= 0x7FF ? 2 : code <= 0xFFFF ? 3 : 4;
      if (bytes + size > 75) {
        lines.push(current);
        current = " ";
        bytes = 1; // The continuation space also counts towards the limit.
      }
      current += character;
      bytes += size;
    }
    lines.push(current);
    return lines.join("\r\n");
  }

  function parseDate(value) {
    if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
    const [year, month, day] = value.split("-").map(Number);
    if (year < 2000 || year > 9998 || month < 1 || month > 12 || day < 1 || day > 31) return null;
    const ms = Date.UTC(year, month - 1, day);
    const date = new Date(ms);
    return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day
      ? { date: value, ms } : null;
  }

  function parseTime(value) {
    if (typeof value !== "string" || !/^\d{2}:\d{2}$/.test(value)) return null;
    const [hour, minute] = value.split(":").map(Number);
    return hour < 24 && minute < 60 ? { hour, minute, time: value } : null;
  }

  function japanDate(ms) {
    return new Date(ms + JAPAN_OFFSET).toISOString().slice(0, 10);
  }

  function japanTime(ms) {
    return new Date(ms + JAPAN_OFFSET).toISOString().slice(11, 16);
  }

  function japanDateTime(date, time) {
    const day = parseDate(date);
    const clock = parseTime(time);
    return day && clock ? day.ms + (clock.hour * 60 + clock.minute) * MINUTE - JAPAN_OFFSET : null;
  }

  function parseDateTime(value, requireOffset) {
    if (typeof value !== "string") return null;
    const match = /^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})(?::(\d{2})(?:\.(\d{1,9}))?)?(Z|[+-]\d{2}:\d{2})?$/.exec(value);
    if (!match || (requireOffset && !match[5])) return null;
    const day = parseDate(match[1]);
    const clock = parseTime(match[2]);
    const second = Number(match[3] || 0);
    if (!day || !clock || second > 59) return null;
    let offsetMinutes = 9 * 60; // The data contract's unsuffixed times are Japan time.
    if (match[5] === "Z") offsetMinutes = 0;
    else if (match[5]) {
      const hours = Number(match[5].slice(1, 3));
      const minutes = Number(match[5].slice(4, 6));
      if (hours > 14 || minutes > 59 || (hours === 14 && minutes !== 0)) return null;
      offsetMinutes = (hours * 60 + minutes) * (match[5][0] === "-" ? -1 : 1);
    }
    const milliseconds = Number(((match[4] || "") + "000").slice(0, 3));
    const ms = day.ms + (clock.hour * 60 + clock.minute - offsetMinutes) * MINUTE + second * 1000 + milliseconds;
    return { ms, date: japanDate(ms), time: japanTime(ms) };
  }

  function checkedTime(value) {
    const date = parseDate(value);
    if (date) return date.ms - JAPAN_OFFSET;
    const datetime = parseDateTime(value, true);
    return datetime ? datetime.ms : null;
  }

  function validSource(value) {
    // Keep evidence URLs as text; never fetch them or turn them into attendees.
    return typeof value === "string" && /^https?:\/\/[^\s/<>]+(?:\/[^\s<>]*)?$/.test(value) && !/[\u0000-\u001F\u007F]/.test(value);
  }

  function utcStamp(ms) {
    return new Date(ms).toISOString().slice(0, 19).replace(/[-:]/g, "") + "Z";
  }

  function dateStamp(date) {
    return date.replace(/-/g, "");
  }

  function uidPart(value) {
    return encodeURIComponent(cleanText(value)).replace(/[.!~*'()-]/g, character => "%" + character.charCodeAt(0).toString(16).toUpperCase());
  }

  function stableUid(year, schoolId, examId, kind) {
    return "juken-" + [year, schoolId, examId, kind].map(uidPart).join("-") + "@juken-scheduler.local";
  }

  function nonempty(value) {
    return value !== null && value !== undefined && value !== "";
  }

  function buildCalendar(options) {
    options = options || {};
    const year = Number(options.admissionYear);
    if (!Number.isInteger(year) || year < 2001 || year > 9998) throw new TypeError("入学年度を指定してください。");
    if (!Array.isArray(options.entries)) throw new TypeError("受験予定の一覧が必要です。");
    if (!options.examByKey || typeof options.examByKey !== "object") throw new TypeError("入試データが必要です。");
    let now;
    if (options.now === undefined) now = Date.now();
    else if (typeof options.now === "number") now = options.now;
    else if (typeof options.now === "string") {
      const parsed = parseDateTime(options.now, true);
      now = parsed ? parsed.ms : NaN;
    } else if (options.now && typeof options.now.getTime === "function") now = options.now.getTime();
    if (!Number.isFinite(now) || !Number.isFinite(new Date(now).getTime()) || new Date(now).getUTCFullYear() < 2000 || new Date(now).getUTCFullYear() > 9998) throw new TypeError("書き出し日時は有効な日時（文字列の場合はタイムゾーン付き）を指定してください。");

    const events = [];
    const excluded = [];
    const warnings = [];
    const warningSet = new Set();
    const warn = message => { if (!warningSet.has(message)) { warningSet.add(message); warnings.push(message); } };
    warn("通知はICSファイル内の設定です。読み込み後に端末の通知設定とテスト通知を確認してください。実機での受信は未検証です。");
    warn("このICSは書き出した時点の予定です。変更は自動同期されず、再読み込み時の更新・重複処理はカレンダーアプリにより異なります。");

    let reminder = options.reminderMinutes === undefined ? 1440 : options.reminderMinutes;
    if (reminder === null || reminder === false || reminder === "none") reminder = null;
    else {
      if (typeof reminder === "string" && /^\d+$/.test(reminder)) reminder = Number(reminder);
      if (typeof reminder !== "number" || !Number.isInteger(reminder) || reminder < 0 || reminder > 525600) {
        reminder = null;
        warn("通知間隔が不正なため、通知設定を付けずに書き出しました。");
      }
    }
    const inCycle = date => Boolean(parseDate(date)) && date >= (year - 1) + "-04-01" && date <= year + "-03-31";
    const omit = (key, kind, code, reason) => excluded.push({ key, kind, code, reason });
    const stamp = utcStamp(now);

    const uniqueEntries = new Map();
    const conflictingEntries = new Set();
    for (const entry of options.entries) {
      if (!entry || typeof entry.key !== "string" || !entry.key) {
        omit("", "exam", "invalid_entry", "入試回のキーが不正です。");
        continue;
      }
      const previous = uniqueEntries.get(entry.key);
      if (previous && ((previous.result || "pending") !== (entry.result || "pending") || (previous.branchRule || "always") !== (entry.branchRule || "always"))) {
        conflictingEntries.add(entry.key);
      } else if (!previous) uniqueEntries.set(entry.key, entry);
    }

    for (const [key, entry] of uniqueEntries) {
      if (conflictingEntries.has(key)) {
        omit(key, "exam", "conflicting_entry", "同じ入試回の受験状態・条件が重複データ内で異なるため、書き出しません。");
        continue;
      }
      if (entry.result === "skip") {
        omit(key, "exam", "skipped", "見送りの入試回です。");
        continue;
      }
      const record = own(options.examByKey, key) ? options.examByKey[key] : null;
      if (!record || !record.school || !record.exam) {
        omit(key, "exam", "unknown_exam", "この入学年度の一覧にない入試回です。");
        continue;
      }
      const school = record.school;
      const exam = record.exam;
      if (exam.lifecycle_status === "legacy_unresolved") {
        omit(key, "exam", "legacy_unresolved", "公式の入試枠を選び直す必要がある旧候補です。保存内容は保持し、予定・通知を書き出しません。");
        warn("選び直しが必要な旧候補は書き出しから除外しました。以前取り込んだ予定は自動取消されないため、取り込み先でも旧予定を確認してください。");
        continue;
      }
      if (!nonempty(school.school_id) || !nonempty(exam.exam_id)) {
        omit(key, "exam", "missing_identity", "学校ID・入試回IDがないため、安定した予定IDを作成できません。");
        continue;
      }
      const verification = exam.research_verification || {};
      const checked = checkedTime(verification.checked_at);
      const metadataValid = Number(verification.admission_year) === year && validSource(verification.source_url) && checked !== null && checked <= now;
      const fields = new Set(Array.isArray(verification.fields) ? verification.fields.filter(x => typeof x === "string") : []);
      const unconfirmed = [].concat(Array.isArray(verification.unconfirmed_fields) ? verification.unconfirmed_fields : [], Array.isArray(verification.conflicting_fields) ? verification.conflicting_fields : []);
      const blocked = field => unconfirmed.some(path => typeof path === "string" && (field === path || field.startsWith(path + ".")));
      const confirmed = field => metadataValid && exam.provisional !== true && fields.has(field) && !blocked(field);
      const label = cleanText((school.name || school.school_id) + " " + (exam.label || exam.exam_id));
      const examDay = parseDate(exam.date);
      let trustedExamStart = null;

      function commonNotes(kind, extra) {
        const notes = [year + "年度入学 / " + label, "日時は日本時間（Asia/Tokyo）。"];
        if (exam.slot === "AM" || exam.slot === "PM") notes.push("入試時間帯: " + exam.slot);
        if (exam.subjects) notes.push("科目（参考）: " + cleanText(exam.subjects));
        const branchLabels = { if_prev_fail: "前の受験が不合格の場合", skip_if_top_pass: "上位志望校に合格した場合は見送り" };
        if (entry.branchRule && entry.branchRule !== "always") notes.push("受験条件: " + (branchLabels[entry.branchRule] || cleanText(entry.branchRule)) + "（条件は自動判定しません）");
        if (entry.condition || entry.condition_note) notes.push("受験条件: " + cleanText(entry.condition || entry.condition_note));
        if (kind === "enrollment") notes.push("対象: 合格し、入学手続を行う場合。延納は要項に記載された条件の確認が必要です。");
        if (exam.mail_required) notes.push("郵送書類あり（参考情報）。Web入力・支払と郵送の必着／消印の期限は別に確認してください。");
        const costs = exam.costs || {};
        if (costs.defer_note) notes.push("延納・手続条件" + (confirmed("costs.defer_note") ? "" : "（参考）") + ": " + cleanText(costs.defer_note));
        if (costs.defer_until) notes.push("延納期限の登録情報（条件を要確認）: " + cleanText(costs.defer_until) + "。この値で通常の手続期限を置き換えていません。");
        if (exam.two_stage_note) notes.push("段階選抜の注記（参考）: " + cleanText(exam.two_stage_note));
        if (kind === "exam") {
          if (confirmed("reception_closes") && parseTime(exam.reception_closes)) notes.push("受付締切: " + exam.reception_closes + "（集合時刻とは別）");
          if (confirmed("start_time") && parseTime(exam.start_time)) notes.push("試験開始: " + exam.start_time);
          if (confirmed("assembly_time") && parseTime(exam.assembly_time)) notes.push("集合: " + exam.assembly_time);
          if (!trustedVenue()) notes.push("試験会場: 未確認。受験票・学校案内で確認してください（学校所在地とは限りません）。");
          if (exam.venue_note) notes.push("会場注記" + (confirmed("venue_note") ? "" : "（参考）") + ": " + cleanText(exam.venue_note));
        }
        if (metadataValid) notes.push("確認資料: " + verification.source_url, "資料の確認日: " + cleanText(verification.checked_at));
        else notes.push("この入学年度について、項目ごとの出典・確認日の記録がありません。");
        if (extra) notes.push(...extra.filter(Boolean).map(cleanText));
        return notes;
      }

      function trustedVenue() {
        if (typeof exam.venue === "string" && exam.venue.trim() && confirmed("venue")) return cleanText(exam.venue);
        if (exam.venue && typeof exam.venue.name === "string" && exam.venue.name.trim() && confirmed("venue.name")) return cleanText(exam.venue.name);
        return null;
      }

      function addEvent(kind, title, date, ms, dateVerified, extra, endMs) {
        const allDay = ms === null;
        const timeVerified = !allDay;
        let alarmReason = null;
        let alarmMinutes = reminder;
        if (allDay) alarmReason = dateVerified ? "時刻未確認のため通知設定なし" : "参考日程のため通知設定なし";
        else if (ms <= now) alarmReason = "経過済みの予定のため通知設定なし";
        else if (reminder === null) alarmReason = "通知なしを選択";
        else if (ms - reminder * MINUTE <= now) alarmReason = "選択した事前通知の時刻が経過済みのため通知設定なし";
        if (alarmReason) alarmMinutes = null;
        const notes = commonNotes(kind, extra);
        if (allDay) notes.push(dateVerified ? "日付のみ確認済み。開始時刻や締切時刻を終日の午前0時と解釈しないでください。" : "参考日程です。日付・時刻を最新の募集要項で確認してください。");
        else notes.push("予定日時（日本時間）: " + date + " " + japanTime(ms));
        if (alarmMinutes !== null) notes.push("このファイルの通知指定: " + alarmMinutes + "分前。端末での受信は未検証です。");
        else notes.push(alarmReason + "。カレンダー側の既定通知も確認してください。");
        const end = allDay ? new Date(parseDate(date).ms + DAY).toISOString().slice(0, 10) : (Number.isFinite(endMs) ? new Date(endMs).toISOString() : null);
        events.push({
          uid: stableUid(year, school.school_id, exam.exam_id, kind), key, kind,
          summary: label + " " + title,
          description: notes.join("\n"),
          allDay, start: allDay ? date : new Date(ms).toISOString(), end,
          verified: dateVerified && timeVerified, dateVerified, timeVerified,
          alarmMinutes, alarmReason, location: kind === "exam" ? trustedVenue() : null,
          lastModified: new Date(now).toISOString()
        });
        if (allDay) warn(label + " " + title + ": 時刻を補完せず、通知設定のない終日予定として書き出しました。");
        else if (alarmReason && reminder !== null) warn(label + " " + title + ": " + alarmReason + "。");
      }

      // A date-only reference is useful for the plan; never infer 08:30/14:30.
      if (!examDay || !inCycle(exam.date)) {
        omit(key, "exam", "invalid_or_out_of_cycle_date", "試験日が不正、または対象入学年度の期間外です。");
      } else {
        const dateVerified = confirmed("date");
        const assemblyFields = ["assembly_time"];
        if (exam.slot === "PM") assemblyFields.push("pm_assembly_time");
        if (exam.slot === "AM") assemblyFields.push("am_assembly_time");
        const assembly = assemblyFields.filter(field => confirmed(field) && parseTime(exam[field]));
        const distinctAssemblyTimes = new Set(assembly.map(field => exam[field]));
        const start = confirmed("start_time") && parseTime(exam.start_time) ? exam.start_time : null;
        let chosen = assembly.length ? exam[assembly[0]] : start;
        let clockConflict = distinctAssemblyTimes.size > 1 || (assembly.length && start && chosen > start);
        const end = confirmed("end_time") && parseTime(exam.end_time) ? exam.end_time : null;
        if (chosen && end && end <= chosen) clockConflict = true;
        if (!dateVerified || clockConflict) chosen = null;
        const slot = exam.slot === "AM" || exam.slot === "PM" ? " " + exam.slot : "";
        if (chosen) {
          trustedExamStart = japanDateTime(exam.date, chosen);
          addEvent("exam", assembly.length ? "受験・集合" : "試験開始（集合時刻未確認）", exam.date, japanDateTime(exam.date, chosen), true,
            [end ? "終了時刻: " + end : "終了時刻は未確認です。試験時間を推測して登録していません。終了・退出時刻と移動時間を確認し、次の会場への移動可否を判断してください。"], end ? japanDateTime(exam.date, end) : null);
          if (!end) warn(label + ": 終了・退出時刻が未確認です。この予定だけでは次の会場への移動可否を判断できません。");
        } else {
          addEvent("exam", "受験" + slot + (dateVerified ? "［時刻未確認］" : "［参考・時刻未確認］"), exam.date, null, dateVerified,
            [clockConflict ? "確認された時刻同士に矛盾があるため、時刻と通知設定を除外しました。" : null]);
        }
      }

      function deadline(kind, title, dateField, timeField, settings) {
        settings = settings || {};
        if (!examDay || !inCycle(exam.date)) {
          omit(key, kind, "invalid_exam_date", "対応する試験日が不正、または対象入学年度の期間外のため、" + title + "を書き出しません。");
          return;
        }
        const date = settings.date === undefined ? exam[dateField] : settings.date;
        const time = settings.time === undefined ? exam[timeField] : settings.time;
        const dateVerified = settings.dateVerified === undefined ? confirmed(dateField) : settings.dateVerified;
        const timeVerified = settings.timeVerified === undefined ? confirmed(timeField) : settings.timeVerified;
        if (!parseDate(date) || !inCycle(date)) {
          omit(key, kind, nonempty(date) ? "invalid_or_out_of_cycle_date" : "missing_date", title + "の日付が未確認、不正、または対象入学年度の期間外です。");
          return;
        }
        if (!dateVerified) {
          omit(key, kind, "unverified_date", title + "の日付について、この入学年度の項目別確認記録がないため書き出しません。");
          return;
        }
        if (settings.conflict || (kind === "application" && examDay && date > exam.date) || (kind === "result" && examDay && date < exam.date)) {
          omit(key, kind, "conflicting_date", title + "の日付が関連する試験日・登録日付と矛盾するため書き出しません。");
          return;
        }
        const parsedTime = parseTime(time);
        const ms = timeVerified && parsedTime ? (settings.ms === undefined ? japanDateTime(date, time) : settings.ms) : null;
        if (ms !== null && ((kind === "application" && trustedExamStart !== null && ms > trustedExamStart) || (kind === "result" && trustedExamStart !== null && ms < trustedExamStart) || (Number.isFinite(settings.afterMs) && ms < settings.afterMs))) {
          omit(key, kind, "conflicting_time", title + "の時刻が確認済みの試験・合格発表時刻と矛盾するため書き出しません。");
          return;
        }
        addEvent(kind, title + (ms === null ? "［時刻未確認］" : ""), date, ms, true, settings.notes);
      }

      deadline("application", "出願締切", "application_deadline", "application_deadline_time");

      const resultDatetime = parseDateTime(exam.result_datetime, false);
      const resultDate = nonempty(exam.result_date) ? exam.result_date : resultDatetime && resultDatetime.date;
      const resultConflict = Boolean(nonempty(exam.result_date) && resultDatetime && exam.result_date !== resultDatetime.date);
      const resultDateConfirmed = confirmed("result_date") || (resultDatetime && confirmed("result_datetime"));
      deadline("result", "合格発表", "result_date", "result_datetime", {
        date: resultDate, time: resultDatetime ? resultDatetime.time : null,
        dateVerified: Boolean(resultDateConfirmed), timeVerified: Boolean(resultDatetime && confirmed("result_datetime")),
        ms: resultDatetime ? resultDatetime.ms : null, conflict: resultConflict
      });

      if (entry.result === "fail") omit(key, "enrollment", "not_applicable", "不合格として登録された入試回の入学手続期限です。");
      else deadline("enrollment", "入学手続締切（合格・入学する場合）", "enrollment_deadline", "enrollment_deadline_time", {
        conflict: Boolean(parseDate(resultDate) && parseDate(exam.enrollment_deadline) && exam.enrollment_deadline < resultDate),
        afterMs: resultDatetime && confirmed("result_datetime") && !resultConflict ? resultDatetime.ms : null
      });

      if (Array.isArray(exam.additional_deadlines)) {
        const extraIds = new Set();
        const duplicateIds = new Set();
        for (const item of exam.additional_deadlines) {
          if (item && typeof item.id === "string") {
            if (extraIds.has(item.id)) duplicateIds.add(item.id);
            extraIds.add(item.id);
          }
        }
        for (const item of exam.additional_deadlines) {
          if (!item || typeof item.id !== "string" || !item.id.trim() || typeof item.label !== "string" || !item.label.trim() || duplicateIds.has(item.id)) {
            omit(key, "additional", "invalid_additional_identity", "追加期限のID・名称が不正、またはIDが重複しています。");
            continue;
          }
          const kind = "additional:" + item.id;
          const itemChecked = checkedTime(item.checked_at);
          const evidence = item.status === "confirmed" && validSource(item.source_url) && typeof item.source_locator === "string" && item.source_locator.trim() && itemChecked !== null && itemChecked <= now;
          const prefix = "additional_deadlines." + item.id;
          const notes = [];
          if (item.condition) notes.push("適用条件: " + cleanText(item.condition) + "（条件は自動判定しません）");
          if (item.note) notes.push("追加期限の注記: " + cleanText(item.note));
          if (evidence) notes.push("追加期限の確認資料: " + item.source_url, "資料中の箇所: " + cleanText(item.source_locator), "追加期限の確認日: " + item.checked_at);
          deadline(kind, cleanText(item.label) + (item.condition ? "（条件あり）" : ""), prefix + ".date", prefix + ".time", {
            date: item.date, time: item.time,
            dateVerified: Boolean(evidence && confirmed(prefix + ".date")),
            timeVerified: Boolean(evidence && confirmed(prefix + ".time")), notes
          });
        }
      }
    }

    // Aliased records must not produce duplicate UIDs. Conflicting versions of
    // one identity are both omitted rather than arbitrarily choosing one.
    const byUid = new Map();
    const conflictingUids = new Set();
    for (const event of events) {
      const old = byUid.get(event.uid);
      if (!old) byUid.set(event.uid, event);
      else if (JSON.stringify({ ...old, key: "" }) !== JSON.stringify({ ...event, key: "" })) conflictingUids.add(event.uid);
    }
    const finalEvents = [...byUid.values()].filter(event => {
      if (!conflictingUids.has(event.uid)) return true;
      omit(event.key, event.kind, "conflicting_identity", "同じ予定IDに異なる内容があるため、書き出しません。");
      return false;
    });
    finalEvents.sort((a, b) => {
      const startA = a.allDay ? japanDateTime(a.start, "00:00") : Date.parse(a.start);
      const startB = b.allDay ? japanDateTime(b.start, "00:00") : Date.parse(b.start);
      return startA - startB || (a.uid < b.uid ? -1 : a.uid > b.uid ? 1 : 0);
    });

    const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Juken Scheduler//Offline Calendar 1.0//JA", "CALSCALE:GREGORIAN", "X-WR-CALNAME:" + escapeText(year + "年度 受験予定"), "X-WR-TIMEZONE:Asia/Tokyo"];
    for (const event of finalEvents) {
      lines.push("BEGIN:VEVENT", "UID:" + event.uid, "DTSTAMP:" + stamp, "LAST-MODIFIED:" + stamp, "CLASS:PRIVATE");
      if (event.allDay) lines.push("DTSTART;VALUE=DATE:" + dateStamp(event.start), "DTEND;VALUE=DATE:" + dateStamp(event.end));
      else {
        lines.push("DTSTART:" + utcStamp(Date.parse(event.start)));
        if (event.end) lines.push("DTEND:" + utcStamp(Date.parse(event.end)));
      }
      lines.push("SUMMARY:" + escapeText(event.summary), "DESCRIPTION:" + escapeText(event.description));
      if (event.location) lines.push("LOCATION:" + escapeText(event.location));
      lines.push("TRANSP:" + (!event.allDay && event.kind === "exam" && event.end ? "OPAQUE" : "TRANSPARENT"));
      if (event.alarmMinutes !== null) {
        lines.push("BEGIN:VALARM", "TRIGGER:" + (event.alarmMinutes === 0 ? "PT0M" : "-PT" + event.alarmMinutes + "M"), "ACTION:DISPLAY", "DESCRIPTION:" + escapeText(event.summary), "END:VALARM");
      }
      lines.push("END:VEVENT");
    }
    lines.push("END:VCALENDAR");
    return { ics: lines.map(foldLine).join("\r\n") + "\r\n", events: finalEvents, excluded, warnings };
  }

  return Object.freeze({ buildCalendar });
});
