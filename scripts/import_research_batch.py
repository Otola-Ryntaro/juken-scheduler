#!/usr/bin/env python3
"""Validate one research JSON and write review files; never modify application data."""

import argparse
import copy
import csv
import json
import re
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data/all_schools.json"
SCHEMA_PATH = ROOT / "schemas/research-batch.schema.json"
CORE_FIELDS = (
    "date", "slot", "label", "subjects", "application_deadline",
    "application_deadline_time", "result_date", "result_datetime",
    "enrollment_deadline", "enrollment_deadline_time",
)
TIME_FIELDS = ("reception_closes", "assembly_time", "start_time", "end_time")


def read_json(path):
    def no_duplicate_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    def no_nonfinite(value):
        raise ValueError(f"Invalid JSON number: {value}")

    return json.loads(Path(path).read_text(encoding="utf-8-sig"),
                      object_pairs_hook=no_duplicate_keys, parse_constant=no_nonfinite)


def schema_errors(value, schema=None):
    """Check the JSON Schema vocabulary used by our v1 schema, using only stdlib."""
    schema = schema or read_json(SCHEMA_PATH)
    errors = []
    types = {
        "null": lambda v: v is None,
        "boolean": lambda v: isinstance(v, bool),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        "string": lambda v: isinstance(v, str),
        "object": lambda v: isinstance(v, dict),
        "array": lambda v: isinstance(v, list),
    }

    def walk(v, rule, path):
        if "$ref" in rule:
            target = schema
            for part in rule["$ref"].removeprefix("#/").split("/"):
                target = target[part]
            walk(v, target, path)
        expected = rule.get("type", [])
        expected = [expected] if isinstance(expected, str) else expected
        if expected and not any(types[t](v) for t in expected):
            errors.append(f"{path}: expected {'/'.join(expected)}")
            return
        if "const" in rule and v != rule["const"]:
            errors.append(f"{path}: expected {rule['const']!r}")
        if "enum" in rule and v not in rule["enum"]:
            errors.append(f"{path}: value is outside enum")
        if isinstance(v, dict):
            for key in rule.get("required", []):
                if key not in v:
                    errors.append(f"{path}.{key}: required")
            if len(v) < rule.get("minProperties", 0):
                errors.append(f"{path}: too few properties")
            properties = rule.get("properties", {})
            for key, item in v.items():
                if key in properties:
                    walk(item, properties[key], f"{path}.{key}")
                elif rule.get("additionalProperties") is False:
                    errors.append(f"{path}.{key}: unknown property")
        if isinstance(v, list):
            if len(v) < rule.get("minItems", 0):
                errors.append(f"{path}: too few items")
            if rule.get("uniqueItems") and len({json.dumps(x, sort_keys=True) for x in v}) != len(v):
                errors.append(f"{path}: duplicate items")
            if "items" in rule:
                for i, item in enumerate(v):
                    walk(item, rule["items"], f"{path}[{i}]")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            if v < rule.get("minimum", v) or v > rule.get("maximum", v):
                errors.append(f"{path}: number outside allowed range")
        if isinstance(v, str):
            if len(v) < rule.get("minLength", 0):
                errors.append(f"{path}: empty string; use null for unknown")
            if "pattern" in rule and not re.search(rule["pattern"], v):
                errors.append(f"{path}: invalid format")
            try:
                if rule.get("format") == "date":
                    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
                        raise ValueError()
                    date.fromisoformat(v)
                elif rule.get("format") == "date-time":
                    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})", v):
                        raise ValueError()
                    if datetime.fromisoformat(v.replace("Z", "+00:00")).tzinfo is None:
                        raise ValueError()
                elif rule.get("format") == "uri":
                    url = urlparse(v)
                    if url.scheme not in {"http", "https"} or not url.netloc or any(c.isspace() for c in v):
                        raise ValueError()
            except ValueError:
                errors.append(f"{path}: invalid {rule['format']}")

    walk(value, schema, "batch")
    return errors


def index_master(master):
    return {(s["school_id"], e["exam_id"]): e
            for s in master["schools"] for e in s["exams"]}


def flatten(values, prefix=""):
    result = {}
    for key, value in values.items():
        field = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            result.update(flatten(value, field))
        else:
            result[field] = value
    return result


def get_field(record, field):
    for part in field.split("."):
        if not isinstance(record, dict):
            return None
        record = record.get(part)
    return record


def set_field(record, field, value):
    parts = field.split(".")
    for part in parts[:-1]:
        if not isinstance(record.get(part), dict):
            record[part] = {}
        record = record[part]
    record[parts[-1]] = value


def local_datetime(value):
    # App date/times are Japan local time; optional +09:00 is accepted.
    return datetime.fromisoformat(value).replace(tzinfo=None) if value else None


def order_errors(values, year):
    errors = []
    exam_day = values.get("date")
    if exam_day and date.fromisoformat(exam_day).year != year:
        errors.append("date: exam date must match admission_year")
    for field in ("application_deadline", "result_date", "enrollment_deadline"):
        if values.get(field) and date.fromisoformat(values[field]).year not in {year - 1, year}:
            errors.append(f"{field}: date is outside the admission year and preceding year")
    for left, right in (("application_deadline", "date"), ("date", "result_date"),
                        ("result_date", "enrollment_deadline")):
        if values.get(left) and values.get(right) and values[left] > values[right]:
            errors.append(f"{left}/{right}: dates are out of order")
    for field in ("result_datetime", "costs.defer_until"):
        value = get_field(values, field)
        if value:
            try:
                dt = local_datetime(value)
                if dt.year not in {year - 1, year}:
                    errors.append(f"{field}: datetime has the wrong year")
                if field == "result_datetime" and values.get("result_date") and dt.date().isoformat() != values["result_date"]:
                    errors.append("result_datetime/result_date: date mismatch")
            except ValueError:
                errors.append(f"{field}: invalid calendar datetime")
    for left, right in (("assembly_time", "start_time"), ("reception_closes", "start_time"),
                        ("start_time", "end_time")):
        if values.get(left) and values.get(right) and values[left] > values[right]:
            errors.append(f"{left}/{right}: times are out of order")
    result = values.get("result_datetime")
    try:
        if exam_day and values.get("start_time") and values.get("application_deadline") and values.get("application_deadline_time"):
            if local_datetime(values["application_deadline"] + "T" + values["application_deadline_time"]) > local_datetime(exam_day + "T" + values["start_time"]):
                errors.append("application_deadline_time/start_time: application closes after exam starts")
        if result and exam_day and values.get("end_time") and local_datetime(result) < local_datetime(exam_day + "T" + values["end_time"]):
            errors.append("result_datetime/end_time: result precedes exam end")
        if result and values.get("enrollment_deadline") and values.get("enrollment_deadline_time"):
            if local_datetime(result) > local_datetime(values["enrollment_deadline"] + "T" + values["enrollment_deadline_time"]):
                errors.append("result_datetime/enrollment_deadline_time: enrollment closes before result")
    except ValueError:
        pass  # Invalid datetime is reported above.
    return errors


def validate_batch(batch, current, baseline=None):
    errors = schema_errors(batch)
    if errors:
        return errors
    year = batch["admission_year"]
    if current.get("meta", {}).get("year") != year:
        errors.append("admission_year: does not match current application data")
    if baseline and baseline.get("meta", {}).get("year") != year:
        errors.append("admission_year: does not match baseline application data")
    start = datetime.fromisoformat(batch["started_at"].replace("Z", "+00:00"))
    finish = datetime.fromisoformat(batch["finished_at"].replace("Z", "+00:00"))
    if finish < start:
        errors.append("finished_at: precedes started_at")
    schools = {s["school_id"] for s in current["schools"]}
    supplied = [s["school_id"] for s in batch["schools"]]
    if len(supplied) != len(set(supplied)):
        errors.append("schools: duplicate school_id")
    for sid in supplied:
        if sid not in schools:
            errors.append(f"{sid}: unknown school_id")
    existing = index_master(current)
    definitions = read_json(SCHEMA_PATH)["$defs"]
    known_fields = set(definitions["values"]["properties"])
    known_fields.update("costs." + field for field in definitions["costs"]["properties"])
    seen = set()
    for row in batch["exams"]:
        key = row["school_id"], row["exam_id"]
        label = ":".join(key)
        if key in seen:
            errors.append(f"{label}: duplicate exam row")
        seen.add(key)
        if key not in existing:
            errors.append(f"{label}: school_id/exam_id does not exist in current data")
        if key[0] not in supplied:
            errors.append(f"{label}: school is missing from schools")
        conditions = [v["condition"] for v in row.get("variants", [])]
        if len(conditions) != len(set(conditions)):
            errors.append(f"{label}: duplicate variant condition")
        for record in [row] + row.get("variants", []):
            errors.extend(f"{label}: {error}" for error in order_errors(record["values"], year))
            deadlines = record["values"].get("additional_deadlines") or []
            ids = [d["id"] for d in deadlines]
            if len(ids) != len(set(ids)):
                errors.append(f"{label}: duplicate additional_deadlines id")
            known_ids = set(ids) | {d["id"] for d in existing.get(key, {}).get("additional_deadlines", []) or []}
            for field in record["unconfirmed_fields"]:
                parts = field.split(".")
                deadline_field = (len(parts) in {2, 3} and parts[0] == "additional_deadlines"
                                  and parts[1] in known_ids and (len(parts) == 2 or parts[2] in {"date", "time"}))
                if field not in known_fields and not deadline_field:
                    errors.append(f"{label}: unknown unconfirmed field {field}")
            for deadline in deadlines:
                if deadline["date"] and date.fromisoformat(deadline["date"]).year not in {year - 1, year}:
                    errors.append(f"{label}: additional deadline has the wrong year")
            for source in [record] + deadlines:
                if source.get("checked_at") and datetime.fromisoformat(source["checked_at"].replace("Z", "+00:00")) > finish:
                    errors.append(f"{label}: checked_at is after finished_at")
    for school in batch["schools"]:
        for event in school["events_summary"]:
            if event["checked_at"] and datetime.fromisoformat(event["checked_at"].replace("Z", "+00:00")) > finish:
                errors.append(f"{school['school_id']}: event checked_at is after finished_at")
    for note in batch["check_notes"]:
        if note["school_id"] not in supplied:
            errors.append(f"{note['school_id']}: check note school is missing from schools")
    return errors


def has_evidence(record):
    return all(isinstance(record.get(field), str) and record[field].strip()
               for field in ("source_url", "source_locator", "checked_at"))


def is_blocked(field, unconfirmed):
    return any(field == other or field.startswith(other + ".") for other in unconfirmed)


def review_batch(batch, current, baseline):
    """Return proposals and notes. baseline=None deliberately holds all value changes."""
    errors = validate_batch(batch, current, baseline)
    if errors:
        raise ValueError("\n".join(errors))
    notes = [dict(note, status=note.get("status", "unconfirmed")) for note in batch["check_notes"]]
    current_index = index_master(current)
    base_index = index_master(baseline) if baseline else {}
    value_fields = set(read_json(SCHEMA_PATH)["$defs"]["values"]["properties"])
    patches = []

    def note(sid, eid, field, reason, status="unconfirmed", url=None):
        notes.append(dict(school_id=sid, exam_id=eid, field=field,
                          status=status, reason=reason, source_url=url))

    for school in batch["schools"]:
        sid = school["school_id"]
        for field, limit in (("elapsed_minutes", 20), ("events_elapsed_minutes", 2)):
            if school[field] > limit:
                note(sid, None, field, f"Recorded {school[field]} minutes; timebox is {limit}. Keep actual duration.", "warning")
        supplied = {r["exam_id"] for r in batch["exams"] if r["school_id"] == sid}
        for school_id, eid in current_index:
            if school_id == sid and eid not in supplied:
                note(sid, eid, "exam_id", "Existing round was not included; research remains partial.")
    minutes = (datetime.fromisoformat(batch["finished_at"].replace("Z", "+00:00")) -
               datetime.fromisoformat(batch["started_at"].replace("Z", "+00:00"))).total_seconds() / 60
    if minutes > 90:
        note("", None, "finished_at", f"Batch took {minutes:g} minutes; pilot timebox is 90.", "warning")

    for row in batch["exams"]:
        sid, eid = row["school_id"], row["exam_id"]
        key = sid, eid
        old = current_index[key]
        base = base_index.get(key)
        values = flatten(row["values"])
        unconfirmed = set(row["unconfirmed_fields"])
        unconfirmed.update(n["field"] for n in batch["check_notes"]
                           if n["school_id"] == sid and n["exam_id"] in {None, eid}
                           and n.get("status", "unconfirmed") != "warning"
                           and n["field"].split(".")[0] in value_fields)
        unconfirmed.update(field for field, value in values.items() if value is None)
        changes, confirmed = [], set()
        for variant in row.get("variants", []):
            differing = [field for field, value in flatten(variant["values"]).items()
                         if value != values.get(field)]
            unconfirmed.update(differing)
            note(sid, eid, "variants", "Conditional values retained in the review view; select the condition before applying affected fields.", "warning", variant["source_url"])
        source_ok = has_evidence(row)
        if base is None:
            note(sid, eid, "baseline_git_sha", "Baseline unavailable or exam absent in baseline; all value changes held.", "warning")
        if not source_ok:
            note(sid, eid, "source_url", "Source URL, locator and checked_at are required to confirm any field.")

        for field, value in values.items():
            if field == "additional_deadlines" and value is not None:
                continue
            if value is None or is_blocked(field, unconfirmed) or not source_ok or base is None:
                unconfirmed.add(field)
                continue
            before = get_field(old, field)
            if before != get_field(base, field) and before != value:
                unconfirmed.add(field)
                note(sid, eid, field, "Current value changed since baseline; candidate held for review.", "conflict", row["source_url"])
            else:
                confirmed.add(field)
                if before != value:
                    changes.append(dict(field=field, before=before, after=value,
                                        source_url=row["source_url"], source_locator=row["source_locator"], checked_at=row["checked_at"]))

        incoming = row["values"].get("additional_deadlines")
        if incoming is not None:
            before = old.get("additional_deadlines") or []
            merged = copy.deepcopy(before)
            by_id = {d["id"]: d for d in merged}
            deadline_confirmed = set()
            for deadline in incoming:
                prefix = "additional_deadlines." + deadline["id"]
                eligible = source_ok and base is not None and has_evidence(deadline) and deadline["status"] == "confirmed"
                eligible = eligible and not is_blocked("additional_deadlines", unconfirmed)
                for field in ("date", "time"):
                    path = prefix + "." + field
                    if eligible and deadline[field] is not None and not is_blocked(path, unconfirmed):
                        deadline_confirmed.add(path)
                    else:
                        unconfirmed.add(path)
                if not eligible:
                    note(sid, eid, prefix, "Additional deadline lacks evidence, is unresolved, or is blocked; existing data retained.", deadline["status"] if deadline["status"] != "confirmed" else "unconfirmed", deadline["source_url"])
                    continue
                target = by_id.get(deadline["id"])
                if target is None:
                    target = {"id": deadline["id"]}
                    by_id[deadline["id"]] = target
                    merged.append(target)
                for field, value in deadline.items():
                    if value is not None and not is_blocked(prefix + "." + field, unconfirmed):
                        target[field] = value
                target.setdefault("date", None)
                target.setdefault("time", None)
                target.setdefault("condition", None)
            if base is not None and before != (base.get("additional_deadlines") or []) and before != merged:
                unconfirmed.update(deadline_confirmed)
                note(sid, eid, "additional_deadlines", "Current list changed since baseline; list update and verification held.", "conflict", row["source_url"])
            else:
                confirmed.update(deadline_confirmed)
                if before != merged:
                    changes.append(dict(field="additional_deadlines", before=old.get("additional_deadlines"), after=merged,
                                        source_url=row["source_url"], source_locator=row["source_locator"], checked_at=row["checked_at"]))

        # Check the proposed values together with retained application values.
        # A null research value must not hide a contradiction introduced by a patch.
        effective = copy.deepcopy(old)
        for change in changes:
            set_field(effective, change["field"], change["after"])
        conflicts = order_errors(effective, batch["admission_year"])
        if conflicts:
            related = set()
            groups = (
                {"application_deadline", "application_deadline_time", "date", "start_time"},
                {"date", "result_date", "result_datetime", "end_time"},
                {"result_date", "result_datetime", "enrollment_deadline", "enrollment_deadline_time"},
                set(TIME_FIELDS),
            )
            for conflict in conflicts:
                fields = set(conflict.split(":", 1)[0].split("/"))
                related.update(fields)
                for group in groups:
                    if fields <= group:
                        related.update(group)
                note(sid, eid, "/".join(sorted(fields)), "Candidate plus retained values: " + conflict, "conflict", row["source_url"])
            unconfirmed.update(related)
            confirmed.difference_update(related)
            changes = [change for change in changes if change["field"] not in related]
        for field in sorted(unconfirmed):
            note(sid, eid, field, "Unconfirmed; retain the existing value without treating it as verified.", url=row["source_url"])
        verification = dict(admission_year=batch["admission_year"], source_url=row["source_url"],
                            checked_at=row["checked_at"], fields=sorted(confirmed - unconfirmed),
                            unconfirmed_fields=sorted(unconfirmed))
        patches.append(dict(school_id=sid, exam_id=eid, changes=changes, research_verification=verification))
    proposal = {key: batch[key] for key in ("schema_version", "request_id", "request_version", "run_id", "admission_year", "baseline_git_sha")}
    proposal.update(status="review_required", patches=patches)
    return proposal, notes


def write_views(batch, proposal, notes, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = {s["school_id"]: s["school_name"] for s in batch["schools"]}

    def write_csv(filename, columns, rows):
        with (out_dir / filename).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow({key: json.dumps(value, ensure_ascii=False, separators=(",", ":"))
                                 if isinstance(value, (list, dict, bool)) else value
                                 for key, value in row.items()})

    overview = []
    for school in batch["schools"]:
        row = dict(school, admission_year=batch["admission_year"])
        row["exam_count"] = sum(e["school_id"] == school["school_id"] for e in batch["exams"])
        row["check_note_count"] = sum(n["school_id"] == school["school_id"] for n in notes)
        overview.append(row)
    write_csv("schools_overview.csv", ["school_id", "school_name", "official_url", "admission_year",
              "elapsed_minutes", "events_elapsed_minutes", "exam_count", "events_summary", "check_note_count"], overview)
    exam_rows = [dict(flatten(row["values"]), school_id=row["school_id"], school_name=names[row["school_id"]],
                     exam_id=row["exam_id"], admission_year=batch["admission_year"], source_url=row["source_url"],
                     source_locator=row["source_locator"], checked_at=row["checked_at"],
                     unconfirmed_fields=proposal["patches"][i]["research_verification"]["unconfirmed_fields"],
                     variants=row.get("variants", [])) for i, row in enumerate(batch["exams"])]
    optional = sorted({key for row in exam_rows for key in row} - set(CORE_FIELDS) -
                      {"school_id", "school_name", "exam_id", "admission_year", "source_url", "source_locator", "checked_at", "unconfirmed_fields", "variants"})
    write_csv(f"exams_{batch['admission_year']}.csv", ["school_id", "school_name", "exam_id", "admission_year", *CORE_FIELDS, *optional,
              "source_url", "source_locator", "checked_at", "unconfirmed_fields", "variants"], exam_rows)
    write_csv("check_notes.csv", ["school_id", "school_name", "exam_id", "field", "status", "reason", "source_url"],
              [dict(n, school_name=names.get(n["school_id"], "")) for n in notes])
    (out_dir / "proposed-patches.json").write_text(json.dumps(proposal, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def make_template(current, school_ids, baseline_sha, request_id="JUKEN-RESEARCH-003", request_version=1):
    now = datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")
    schools = {s["school_id"]: s for s in current["schools"]}
    result = dict(schema_version="1.0", request_id=request_id, request_version=request_version,
                  run_id="template-not-researched", admission_year=current["meta"]["year"], baseline_git_sha=baseline_sha,
                  started_at=now, finished_at=now, schools=[], exams=[], check_notes=[])
    for sid in school_ids:
        if sid not in schools:
            raise ValueError(f"Unknown school_id: {sid}")
        school = schools[sid]
        result["schools"].append(dict(school_id=sid, school_name=school["name"], official_url=None,
                                      elapsed_minutes=0, events_elapsed_minutes=0, events_summary=[]))
        result["check_notes"].append(dict(school_id=sid, exam_id=None, field="research", source_url=None,
                                         reason="未調査テンプレート。公式資料を開き、実測時間と確認日時を記録する。"))
        for exam in school["exams"]:
            fields = (*CORE_FIELDS, *TIME_FIELDS, "venue_note")
            result["exams"].append(dict(school_id=sid, exam_id=exam["exam_id"], values=dict.fromkeys(fields),
                                        source_url=None, source_locator=None, checked_at=None, unconfirmed_fields=list(fields)))
    return result


def load_baseline(sha):
    if not sha:
        return None
    try:
        result = subprocess.run(["git", "show", f"{sha}:data/all_schools.json"], cwd=ROOT,
                                check=True, capture_output=True, text=True)
        return json.loads(result.stdout)
    except (subprocess.CalledProcessError, json.JSONDecodeError):
        return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", nargs="?", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="directory for review outputs")
    parser.add_argument("--data", type=Path, default=DATA_PATH, help="current application data for comparison")
    parser.add_argument("--template", nargs="+", metavar="SCHOOL_ID", help="write an unresearched template for existing rounds")
    parser.add_argument("--baseline-sha", help="fixed baseline for --template; default current HEAD")
    parser.add_argument("--request-id", default="JUKEN-RESEARCH-003")
    parser.add_argument("--request-version", type=int, default=1)
    args = parser.parse_args(argv)
    try:
        current = read_json(args.data)
        if args.template:
            if args.batch:
                parser.error("batch and --template are mutually exclusive")
            sha = args.baseline_sha or subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
            batch = make_template(current, args.template, sha, args.request_id, args.request_version)
            errors = validate_batch(batch, current)
            if errors:
                raise ValueError("\n".join(errors))
            args.out.mkdir(parents=True, exist_ok=True)
            path = args.out / "research-batch.json"
            if path.resolve() == args.data.resolve():
                raise ValueError("Output must not replace application data")
            path.write_text(json.dumps(batch, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"Unresearched template: {path} ({len(batch['schools'])} schools, {len(batch['exams'])} existing rounds)")
            return 0
        if not args.batch:
            parser.error("provide a batch JSON or --template SCHOOL_ID ...")
        batch = read_json(args.batch)
        errors = schema_errors(batch)
        if errors:
            raise ValueError("\n".join(errors))
        proposal, notes = review_batch(batch, current, load_baseline(batch["baseline_git_sha"]))
        outputs = {args.out / name for name in ("schools_overview.csv", f"exams_{batch['admission_year']}.csv", "check_notes.csv", "proposed-patches.json")}
        if any(path.resolve() in {args.data.resolve(), args.batch.resolve()} for path in outputs):
            raise ValueError("Output must not replace input or application data")
        write_views(batch, proposal, notes, args.out)
        count = sum(len(p["changes"]) for p in proposal["patches"])
        print(f"Validated {len(batch['schools'])} schools / {len(batch['exams'])} rounds; {count} proposed value changes, {len(notes)} check notes.")
        print(f"Review files: {args.out}. No application data written.")
        return 0
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
