#!/usr/bin/env python3
"""Build reviewed official rounds, stable identities and cumulative views.

The default is a dry run. --apply writes only the four app data files and the
identity registry after every validation has succeeded. A source round never
inherits a score from a differently named old exam.
"""
import argparse
import copy
import csv
import difflib
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import import_research_batch as research

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "schemas/official-rounds.schema.json"
DATA_FILES = ("all_schools.json", "schools.json", "schools_boys.json", "schools_coed.json")
# One-time reviewed adoption. All later updates are governed by the saved registry.
ADOPTED = {
    ("s42", "general_select_1"): ("42-1", "4科"),
    ("s42", "tokutai_select_1"): ("42-2", "4科"),
    ("s42", "general_select_2"): ("42-3", "4科"),
    ("s39", "shiko_sakubun"): ("39-2", "official"),
    ("s39", "general_3"): ("s39-x5", "4科"),
    ("c80", "schedule_a1"): ("c80-1", "official"),
    ("s72", "general_1"): ("72-1", "4科"),
}
LEGACY = {"s39": ["39-1", "39-3", "39-4"],
          "c94": [f"c94-{i}" for i in range(1, 7)],
          "c80": ["c80-2", "c80-3", "c80-4"],
          "s72": ["72-2", "72-3", "s72-x4", "s72-x5"]}
LEGACY_REASON = "旧IDと公式の入試方式・日時の対応が未確定です。保存内容は保持し、公式の入試枠を選び直してください。"
EXAM_COLUMNS = ["school_id", "school_name", "exam_id", "admission_year",
    "date", "slot", "label", "subjects", "application_deadline", "application_deadline_time",
    "result_date", "result_datetime", "enrollment_deadline", "enrollment_deadline_time",
    "assembly_time", "costs.defer_available", "costs.defer_deposit_jpy", "costs.defer_note",
    "costs.defer_until", "costs.enrollment_payment_jpy", "costs.entrance_fee_jpy",
    "costs.facility_fee_jpy", "costs.first_year_total_jpy", "end_time", "fee_jpy",
    "reception_closes", "start_time", "venue_note", "source_url", "source_locator", "checked_at",
    "additional_deadlines", "unconfirmed_fields", "variants", "official_round_id", "lifecycle_status"]
OVERVIEW_COLUMNS = ["school_id", "school_name", "official_url", "admission_year", "elapsed_minutes",
                    "events_elapsed_minutes", "exam_count", "check_note_count", "events_summary"]
NOTE_COLUMNS = ["school_id", "school_name", "exam_id", "field", "status", "reason", "source_url"]


def dumps(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def sha256(value):
    return hashlib.sha256(dumps(value).encode()).hexdigest()


def validate_catalog(batch, master, reviewed_at=None):
    errors = research.schema_errors(batch, research.read_json(SCHEMA))
    if errors:
        raise ValueError("\n".join(errors))
    year = batch["admission_year"]
    if year != master["meta"]["year"]:
        errors.append("admission_year does not match application data")
    schools = {s["school_id"] for s in batch["schools"]}
    actual_schools = {s["school_id"] for s in master["schools"]}
    if len(schools) != len(batch["schools"]) or not schools <= actual_schools:
        errors.append("duplicate or unknown school_id")
    start = datetime.fromisoformat(batch["started_at"])
    finish = datetime.fromisoformat(batch["finished_at"])
    evidence_through = datetime.fromisoformat(reviewed_at) if reviewed_at else finish
    if evidence_through < finish:
        errors.append("reviewed_at precedes the source run finish")
    if finish < start:
        errors.append("finished_at precedes started_at")
    seen = set()
    for row in batch["official_rounds"]:
        key = row["school_id"], row["source_round_key"]
        if key in seen or key[0] not in schools:
            errors.append(f"{key}: duplicate round key or school not declared")
        seen.add(key)
        day = row["values"].get("date")
        if day and not f"{year}-01-15" <= day <= f"{year}-02-28":
            errors.append(f"{key}: exam date outside January 15–February 28")
        for variant in [row] + row.get("variants", []):
            errors.extend(f"{key}: {error}" for error in research.order_errors(variant["values"], year))
            if variant.get("checked_at") and datetime.fromisoformat(variant["checked_at"]) > evidence_through:
                errors.append(f"{key}: checked_at exceeds finished_at/reviewed_at")
            deadlines = variant["values"].get("additional_deadlines") or []
            if len({d["id"] for d in deadlines}) != len(deadlines):
                errors.append(f"{key}: duplicate additional deadline ID")
    if errors:
        raise ValueError("\n".join(errors))


def make_registry(batch, master, registry=None):
    """Append identities without inferring a match from a changed date or label."""
    registry = copy.deepcopy(registry or {"schema_version": "1.0", "rounds": [], "legacy_exams": []})
    existing = research.index_master(master)
    by_source = {(r["school_id"], r["source_round_key"]): r for r in registry["rounds"]}
    used = {(r["school_id"], e["exam_id"]) for r in registry["rounds"] for e in r["app_entries"]}
    if len(by_source) != len(registry["rounds"]):
        raise ValueError("Registry has duplicate source keys")
    for row in batch["official_rounds"]:
        sid, key = row["school_id"], row["source_round_key"]
        if (sid, key) in by_source:
            continue
        eid = sid + "-r-" + key.replace("_", "-")
        adopted = ADOPTED.get((sid, key))
        entries = [{"exam_id": adopted[0] if adopted else eid,
                    "subject_scope": adopted[1] if adopted else "official",
                    "retain_existing_score": bool(adopted)}]
        if adopted and adopted[1] == "4科":
            entries.append({"exam_id": eid + "-2k", "subject_scope": "2科", "retain_existing_score": False})
        for entry in entries:
            identity = sid, entry["exam_id"]
            if identity in used or (identity in existing and not entry["retain_existing_score"]):
                raise ValueError(f"Refusing to reuse existing app identity {identity}")
            if entry["retain_existing_score"] and identity not in existing:
                raise ValueError(f"Reviewed legacy identity is missing: {identity}")
            used.add(identity)
        record = {"school_id": sid, "source_round_key": key,
                  "official_round_id": sid + ":" + key, "app_entries": entries,
                  "created_in_run": batch["run_id"]}
        registry["rounds"].append(record)
        by_source[sid, key] = record
    declared_legacy = {(r["school_id"], r["exam_id"]) for r in registry["legacy_exams"]}
    supplied = {s["school_id"] for s in batch["schools"]}
    for sid, ids in LEGACY.items():
        if sid not in supplied:
            continue
        for eid in ids:
            if (sid, eid) not in existing:
                raise ValueError(f"Legacy record must be retained: {sid}:{eid}")
            if (sid, eid) not in declared_legacy:
                registry["legacy_exams"].append({"school_id": sid, "exam_id": eid,
                    "reason": LEGACY_REASON, "automatic_replacement": False})
    registry["rounds"].sort(key=lambda r: (r["school_id"], r["source_round_key"]))
    registry["legacy_exams"].sort(key=lambda r: (r["school_id"], r["exam_id"]))
    validate_registry(registry)
    return registry


def validate_registry(registry):
    used = set()
    parents = set()
    for row in registry["rounds"]:
        if row["official_round_id"] in parents:
            raise ValueError("Duplicate official_round_id")
        parents.add(row["official_round_id"])
        for entry in row["app_entries"]:
            key = row["school_id"], entry["exam_id"]
            if key in used:
                raise ValueError("App ID assigned to multiple official rounds")
            used.add(key)
    for item in registry["legacy_exams"]:
        if (item["school_id"], item["exam_id"]) in used:
            raise ValueError("Unresolved legacy ID cannot become an active official ID")


def scoped_row(row, scope):
    result = copy.deepcopy(row)
    if scope == "official":
        return result
    variants = [v for v in row.get("variants", []) if v["condition"].startswith(scope)]
    if len(variants) != 1 or not research.has_evidence(variants[0]):
        raise ValueError(f"{row['source_round_key']}: unambiguous evidenced {scope} variant required")
    variant = variants[0]
    for field, value in research.flatten(variant["values"]).items():
        research.set_field(result["values"], field, value)
    result["values"]["subjects"] = scope
    result["values"]["label"] = re.sub(r"（[^）]*）", "", row["values"]["label"]) + f"（{scope}）"
    resolved = {field for field, value in research.flatten(variant["values"]).items()
                if value is not None and not research.is_blocked(field, variant["unconfirmed_fields"])}
    result["unconfirmed_fields"] = sorted((set(row["unconfirmed_fields"]) - resolved) | set(variant["unconfirmed_fields"]))
    result["variants"] = [copy.deepcopy(variant)]
    return result


def exam_from_round(row, identity, year, old=None):
    scoped = scoped_row(row, identity["subject_scope"])
    values = copy.deepcopy(scoped["values"])
    unconfirmed = set(scoped["unconfirmed_fields"])
    flattened = research.flatten(values)
    unconfirmed.update(field for field, value in flattened.items() if value is None)
    for variant in scoped.get("variants", []):
        unconfirmed.update(field for field, value in research.flatten(variant["values"]).items()
                           if value != flattened.get(field))
    evidenced = research.has_evidence(scoped)
    confirmed = {field for field, value in flattened.items() if value is not None
                 and field != "additional_deadlines" and evidenced
                 and not research.is_blocked(field, unconfirmed)}
    for field, value in list(flattened.items()):
        if field != "additional_deadlines" and (not evidenced or research.is_blocked(field, unconfirmed)):
            research.set_field(values, field, None)
    for deadline in values.get("additional_deadlines") or []:
        for field in ("date", "time"):
            path = "additional_deadlines." + deadline["id"] + "." + field
            if (deadline.get(field) is not None and deadline["status"] == "confirmed"
                    and research.has_evidence(deadline) and not research.is_blocked(path, unconfirmed)):
                confirmed.add(path)
            else:
                unconfirmed.add(path)
    if not all(field in confirmed for field in ("date", "slot", "label", "subjects")):
        raise ValueError(f"{row['school_id']}:{row['source_round_key']}: identity/date not confirmed")
    exam = copy.deepcopy(old) if old and identity["retain_existing_score"] else {
        "exam_id": identity["exam_id"], "hensachi_yotsuya80": None, "eiken": None, "returnee": False}
    exam.update(values)
    exam.update(exam_id=identity["exam_id"], provisional=False, lifecycle_status="active",
                subject_scope=identity["subject_scope"], source_round_key=row["source_round_key"],
                official_round_id=row["school_id"] + ":" + row["source_round_key"],
                variants=copy.deepcopy(scoped.get("variants", [])))
    for key in ("legacy_reason", "replacement_exam_ids"):
        exam.pop(key, None)
    if not identity["retain_existing_score"]:
        exam["hensachi_yotsuya80"] = None
    exam["research_verification"] = {
        "admission_year": year, "source_url": scoped["source_url"],
        "source_locator": scoped["source_locator"], "checked_at": scoped["checked_at"],
        "fields": sorted(confirmed - unconfirmed), "unconfirmed_fields": sorted(unconfirmed)}
    return exam


def apply_prior_review(master, candidate, reviewed):
    schools = {s["school_id"]: s for s in master["schools"]}
    exams = research.index_master(master)
    def write(target, change):
        actual = research.get_field(target, change["field"])
        if actual not in (change.get("before"), change["after"]):
            raise ValueError(f"Prior reviewed field changed: {change['field']}")
        research.set_field(target, change["field"], copy.deepcopy(change["after"]))
    for row in candidate["automatic_exam_changes"]:
        for change in row["changes"]:
            write(exams[row["school_id"], row["exam_id"]], change)
    for change in candidate["manual_clears"] + candidate["verification_changes"]:
        write(exams[change["school_id"], change["exam_id"]], change)
    for row in candidate["school_changes"]:
        for change in row["changes"]:
            write(schools[row["school_id"]], change)
    for row in reviewed["exams"]:
        exam = exams[row["school_id"], row["exam_id"]]
        exam["variants"] = copy.deepcopy(row.get("variants", []))
        exam["lifecycle_status"] = "active"


def prepare(batch, originals, school_review, prior_review, prior_candidate, registry=None, reviewed_at=None):
    master = copy.deepcopy(originals["all_schools.json"])
    validate_catalog(batch, master, reviewed_at)
    registry = make_registry(batch, master, registry)
    apply_prior_review(master, prior_candidate, prior_review)
    schools = {s["school_id"]: s for s in master["schools"]}
    index = research.index_master(master)
    by_source = {(r["school_id"], r["source_round_key"]): r for r in registry["rounds"]}
    replacements = {}
    for row in batch["official_rounds"]:
        sid, key = row["school_id"], row["source_round_key"]
        for identity in by_source[sid, key]["app_entries"]:
            exam = exam_from_round(row, identity, batch["admission_year"], index.get((sid, identity["exam_id"])))
            exam.setdefault("deviation_for", "女子" if schools[sid]["type"] == "女子校" else "男子" if schools[sid]["type"] == "男子校" else "共通")
            replacements.setdefault(sid, {})[exam["exam_id"]] = exam
    for sid, incoming in replacements.items():
        existing_ids = {e["exam_id"] for e in schools[sid]["exams"]}
        schools[sid]["exams"] = [incoming.get(e["exam_id"], e) for e in schools[sid]["exams"]]
        schools[sid]["exams"].extend(incoming[eid] for eid in sorted(incoming) if eid not in existing_ids)
    index = research.index_master(master)
    for legacy in registry["legacy_exams"]:
        sid, eid = legacy["school_id"], legacy["exam_id"]
        if sid not in replacements:
            continue
        exam = index[sid, eid]
        exam.update(lifecycle_status="legacy_unresolved", legacy_reason=legacy["reason"],
                    replacement_exam_ids=sorted(replacements[sid]))
    for row in school_review["schools"]:
        schools[row["school_id"]]["official_url"] = row["official_url"]
        schools[row["school_id"]]["events_summary"] = copy.deepcopy(row["events_summary"])
    all_exams = [e for s in master["schools"] for e in s["exams"]]
    master["meta"]["counts"].update(total_exams=len(all_exams),
        active_exams=sum(e.get("lifecycle_status") != "legacy_unresolved" for e in all_exams),
        legacy_unresolved_exams=sum(e.get("lifecycle_status") == "legacy_unresolved" for e in all_exams))
    master["meta"]["official_rounds_source_run"] = batch["run_id"]
    changed_sids = {s["school_id"] for s in batch["schools"] + prior_review["schools"]}
    results = {"all_schools.json": master}
    for filename in DATA_FILES[1:]:
        data = copy.deepcopy(originals[filename])
        # Keep the historical subset's membership; only replace reviewed schools.
        data["schools"] = [copy.deepcopy(schools[s["school_id"]]) if s["school_id"] in changed_sids else s for s in data["schools"]]
        results[filename] = data
    return results, registry


def cell(value):
    if value is None:
        return ""
    if isinstance(value, (dict, list, bool)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def build_views(batch, data, school_review, prior_review):
    schools = {s["school_id"]: s for s in data["all_schools.json"]["schools"]}
    supplied = prior_review["schools"] + school_review["schools"]
    elapsed = {s["school_id"]: s["elapsed_minutes"] for s in batch["schools"]}
    names = {s["school_id"]: s["school_name"] for s in supplied}
    notes = copy.deepcopy(prior_review["check_notes"] + batch["check_notes"])
    notes += [copy.deepcopy(n) for n in school_review["check_notes"] if n["field"].startswith("events_summary")]
    exam_rows = []
    for summary in supplied:
        sid = summary["school_id"]
        for exam in schools[sid]["exams"]:
            verification = exam.get("research_verification") or {}
            held = verification.get("unconfirmed_fields", [])
            legacy = exam.get("lifecycle_status") == "legacy_unresolved"
            row = {field: research.get_field(exam, field) for field in EXAM_COLUMNS}
            row.update(school_id=sid, school_name=names[sid], admission_year=batch["admission_year"],
                source_url=verification.get("source_url"), source_locator=verification.get("source_locator"),
                checked_at=verification.get("checked_at"), unconfirmed_fields=held,
                variants=exam.get("variants", []), lifecycle_status=exam.get("lifecycle_status", "active"))
            if legacy:
                row = {key: None for key in EXAM_COLUMNS} | {"school_id": sid, "school_name": names[sid],
                    "exam_id": exam["exam_id"], "admission_year": batch["admission_year"],
                    "label": "旧候補・選び直し必要：" + exam["label"], "lifecycle_status": "legacy_unresolved",
                    "unconfirmed_fields": ["exam_identity"], "variants": []}
                reason = (f"{exam['legacy_reason']} 旧登録は{exam['date']} {exam['slot']} {exam['subjects']}。"
                          "表の日時・費用は空欄にし、旧値と家庭の保存内容は互換記録へ保持。自動転用しない。")
            else:
                reason = "未確認項目：" + "、".join(held) if held else "主要項目を確認済み。条件別情報はvariantsを参照。"
            notes.append({"school_id": sid, "exam_id": exam["exam_id"],
                          "field": "exam_identity" if legacy else "unconfirmed_fields",
                          "status": "unconfirmed" if legacy or held else "warning",
                          "reason": reason, "source_url": verification.get("source_url")})
            exam_rows.append(row)
    overview = []
    for item in supplied:
        sid = item["school_id"]
        overview.append(dict(item, admission_year=batch["admission_year"], elapsed_minutes=elapsed.get(sid, item["elapsed_minutes"]),
                             exam_count=sum(r["school_id"] == sid and r["lifecycle_status"] == "active" for r in exam_rows),
                             check_note_count=sum(n["school_id"] == sid for n in notes)))
    rows = {"schools_overview": (OVERVIEW_COLUMNS, overview),
            f"exams_{batch['admission_year']}": (EXAM_COLUMNS, exam_rows),
            "check_notes": (NOTE_COLUMNS, [dict(n, school_name=names[n["school_id"]]) for n in notes])}
    return {name: [columns] + [[cell(row.get(column)) for column in columns] for row in records]
            for name, (columns, records) in rows.items()}


def validate_result(batch, before, after, registry):
    original = before["all_schools.json"]
    result = after["all_schools.json"]
    ids = [s["school_id"] for s in result["schools"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate school ID in generated master")
    allowed = {s["school_id"] for s in batch["schools"]} | {"b08", "c23", "c24"}
    by_school = {s["school_id"]: s for s in result["schools"]}
    for old in original["schools"]:
        sid = old["school_id"]
        new = by_school[sid]
        if sid not in allowed and old != new:
            raise ValueError(f"Unrelated school changed: {sid}")
        new_ids = [e["exam_id"] for e in new["exams"]]
        if len(new_ids) != len(set(new_ids)):
            raise ValueError(f"Duplicate exam ID: {sid}")
        if not {e["exam_id"] for e in old["exams"]} <= set(new_ids):
            raise ValueError(f"Existing ID deleted: {sid}")
    final_index = research.index_master(result)
    old_index = research.index_master(original)
    for item in registry["legacy_exams"]:
        key = item["school_id"], item["exam_id"]
        if key not in old_index:
            continue
        old, new = old_index[key], final_index[key]
        for field in old:
            if field not in {"lifecycle_status", "legacy_reason", "replacement_exam_ids"} and old[field] != new.get(field):
                raise ValueError(f"Legacy value changed: {key}/{field}")
        for eid in new.get("replacement_exam_ids", []):
            candidate = final_index.get((key[0], eid))
            if not candidate or candidate.get("lifecycle_status") != "active":
                raise ValueError("Replacement must reference an active same-school record")
    for name in DATA_FILES[1:]:
        for school in after[name]["schools"]:
            if school["school_id"] in allowed and school != by_school[school["school_id"]]:
                raise ValueError(f"Subset differs from master: {name}/{school['school_id']}")


def generate(batch, originals, school_review, prior_review, prior_candidate, registry=None, reviewed_at=None):
    data, registry = prepare(batch, originals, school_review, prior_review, prior_candidate, registry, reviewed_at)
    validate_result(batch, originals, data, registry)
    second, second_registry = prepare(batch, data, school_review, prior_review, prior_candidate, registry, reviewed_at)
    if second != data or second_registry != registry:
        raise ValueError("Second run is not idempotent")
    views = build_views(batch, data, school_review, prior_review)
    selected = {s["school_id"] for s in batch["schools"] + prior_review["schools"]}
    exams = [e for s in data["all_schools.json"]["schools"] if s["school_id"] in selected for e in s["exams"]]
    counts = {"schools": len(selected), "official_rounds_in_batch": len(batch["official_rounds"]),
              "official_rounds_cumulative": len(batch["official_rounds"]) + len(prior_review["exams"]),
              "active_app_exams": sum(e.get("lifecycle_status") == "active" for e in exams),
              "legacy_exams": sum(e.get("lifecycle_status") == "legacy_unresolved" for e in exams),
              "cumulative_rows": len(exams), "check_notes": len(views["check_notes"]) - 1,
              "new_app_ids": len(research.index_master(data["all_schools.json"])) - len(research.index_master(originals["all_schools.json"])),
              "school_event_summaries": sum(len(s.get("events_summary", [])) for s in data["all_schools.json"]["schools"] if s["school_id"] in selected)}
    return data, registry, views, {"status": "passed", "counts": counts,
        "idempotency": {"pass2_data_changed": False, "pass2_registry_changed": False},
        "other_schools_unchanged": True, "legacy_values_preserved": True,
        "all_school_subset_consistency": True, "data_sha256": {name: sha256(value) for name, value in data.items()}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("--school-review", type=Path, required=True)
    parser.add_argument("--prior-review", type=Path, required=True)
    parser.add_argument("--prior-candidate", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--registry", type=Path, default=ROOT / "data/exam_identity_registry.json")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reviewed-at", help="Explicit review timestamp when new evidence was checked after the original run")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    try:
        batch = research.read_json(args.batch)
        originals = {name: research.read_json(args.data_dir / name) for name in DATA_FILES}
        registry = research.read_json(args.registry) if args.registry.exists() else None
        data, registry, views, validation = generate(batch, originals, research.read_json(args.school_review),
            research.read_json(args.prior_review), research.read_json(args.prior_candidate), registry, args.reviewed_at)
        args.out.mkdir(parents=True, exist_ok=True)
        draft = args.out / "draft/data"
        draft.mkdir(parents=True, exist_ok=True)
        diff = []
        for name in DATA_FILES:
            (draft / name).write_text(dumps(data[name]), encoding="utf-8")
            diff.extend(difflib.unified_diff(dumps(originals[name]).splitlines(True), dumps(data[name]).splitlines(True),
                fromfile="a/data/" + name, tofile="b/data/" + name))
        (draft / "exam_identity_registry.json").write_text(dumps(registry), encoding="utf-8")
        registry_before = dumps(research.read_json(args.registry)) if args.registry.exists() else ""
        diff.extend(difflib.unified_diff(registry_before.splitlines(True), dumps(registry).splitlines(True),
            fromfile="a/data/exam_identity_registry.json" if args.registry.exists() else "/dev/null",
            tofile="b/data/exam_identity_registry.json"))
        (args.out / "git-candidate.diff").write_text("".join(diff), encoding="utf-8")
        for name, values in views.items():
            with (args.out / (name + ".csv")).open("w", encoding="utf-8-sig", newline="") as f:
                csv.writer(f).writerows(values)
        (args.out / "cumulative-views.json").write_text(dumps(views), encoding="utf-8")
        (args.out / "id-mapping.json").write_text(dumps(registry), encoding="utf-8")
        candidate = {"schema_version": "official-rounds-candidate-1.0", "request_id": batch["request_id"],
            "request_version": batch["request_version"], "source_run_id": batch["run_id"],
            "baseline_git_sha": batch["baseline_git_sha"], "input_sha256": hashlib.sha256(args.batch.read_bytes()).hexdigest(),
            "reviewed_at": args.reviewed_at,
            "status": "applied_locally" if args.apply else "candidate_only", "validation": validation,
            "identity_registry": registry, "application_data_written": args.apply,
            "commit_created": False, "push_performed": False}
        if args.apply:
            for name in DATA_FILES:
                (args.data_dir / name).write_text(dumps(data[name]), encoding="utf-8")
            args.registry.write_text(dumps(registry), encoding="utf-8")
        (args.out / "git-candidate.json").write_text(dumps(candidate), encoding="utf-8")
        (args.out / "validation.json").write_text(dumps(validation), encoding="utf-8")
        print(json.dumps({"status": candidate["status"], "counts": validation["counts"], "out": str(args.out)}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError) as error:
        print("ERROR: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
