"""Meaningful safeguards for the dry-run research importer (stdlib unittest)."""

import copy
import csv
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("research_batch", ROOT / "scripts/import_research_batch.py")
research = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(research)
SHA = "65350da3ef7e9897519be88339d63d8902ccb78c"
CHECKED = "2026-12-11T09:10:00+09:00"


class ResearchBatchTests(unittest.TestCase):
    def setUp(self):
        self.current = {
            "meta": {"year": 2027},
            "schools": [{"school_id": "b08", "name": "本郷", "exams": [{
                "exam_id": "b08-1", "label": "第1回", "date": "2027-02-01", "slot": "AM",
                "subjects": "4科", "application_deadline": "2027-01-31",
                "application_deadline_time": "23:59", "result_date": "2027-02-01",
                "result_datetime": "2027-02-01T19:00", "enrollment_deadline": "2027-02-02",
                "enrollment_deadline_time": "15:00", "fee_jpy": 26000,
                "costs": {"entrance_fee_jpy": 300000, "defer_deposit_jpy": 150000},
            }]}],
        }
        self.baseline = copy.deepcopy(self.current)
        self.batch = research.make_template(self.current, ["b08"], SHA)
        self.batch.update(started_at="2026-12-11T09:00:00+09:00", finished_at="2026-12-11T09:20:00+09:00")
        self.batch["check_notes"] = []
        self.batch["schools"][0].update(elapsed_minutes=12, events_elapsed_minutes=1)
        self.row = self.batch["exams"][0]

    def confirm(self, **values):
        self.row["values"].update(values)
        self.row.update(source_url="https://example.org/2027-guidelines.pdf",
                        source_locator="2027年度募集要項 p.2 入試日程", checked_at=CHECKED)
        self.row["unconfirmed_fields"] = [key for key, value in self.row["values"].items() if value is None]

    def review(self, baseline=True):
        proposal, notes = research.review_batch(self.batch, self.current, self.baseline if baseline else None)
        return proposal["patches"][0], notes

    def test_template_matches_actual_eight_rounds_without_copying_unverified_values(self):
        actual = research.read_json(ROOT / "data/all_schools.json")
        template = research.make_template(actual, ["b08", "c23", "c24"], SHA)
        self.assertEqual(research.validate_batch(template, actual), [])
        self.assertEqual({row["exam_id"] for row in template["exams"]},
                         {"b08-1", "b08-2", "b08-3", "c23-1", "c23-p", "c23-2", "c24-1", "c24-2"})
        self.assertTrue(all(value is None for row in template["exams"] for value in row["values"].values()))
        self.assertTrue(all(row["source_url"] is None for row in template["exams"]))

    def test_null_does_not_erase_or_become_zero_and_is_not_verified(self):
        self.row["values"].update(fee_jpy=None, costs={"defer_deposit_jpy": None})
        snapshot = copy.deepcopy(self.current)
        patch, _ = self.review()
        self.assertEqual(patch["changes"], [])
        self.assertEqual(patch["research_verification"]["fields"], [])
        self.assertIn("fee_jpy", patch["research_verification"]["unconfirmed_fields"])
        self.assertIn("costs.defer_deposit_jpy", patch["research_verification"]["unconfirmed_fields"])
        self.assertEqual(self.current, snapshot)

    def test_confirmed_zero_and_midnight_are_preserved_exactly(self):
        self.confirm(fee_jpy=0, application_deadline_time="00:00")
        patch, _ = self.review()
        changes = {c["field"]: c["after"] for c in patch["changes"]}
        self.assertEqual(changes["fee_jpy"], 0)
        self.assertEqual(changes["application_deadline_time"], "00:00")

    def test_existing_ids_target_year_and_duplicates_are_checked(self):
        for edit in (
            lambda b: b["exams"][0].update(school_id="c24"),
            lambda b: b["exams"][0].update(exam_id="b08-new"),
            lambda b: b.update(admission_year=2026),
            lambda b: b["exams"].append(copy.deepcopy(b["exams"][0])),
            lambda b: b["exams"][0]["values"].update(date="2026-02-01"),
        ):
            with self.subTest(edit=edit):
                batch = copy.deepcopy(self.batch)
                edit(batch)
                self.assertTrue(research.validate_batch(batch, self.current))

    def test_schema_rejects_bad_clock_invalid_day_and_unknown_keys(self):
        for field, value in (("start_time", "24:00"), ("date", "2027-02-30"), ("assembly_time", "8:30"), ("fee_jpy", False)):
            with self.subTest(field=field):
                batch = copy.deepcopy(self.batch)
                batch["exams"][0]["values"][field] = value
                self.assertTrue(research.validate_batch(batch, self.current))
        self.row["unconfirmed_fields"].append("start_tmie")
        self.assertTrue(research.validate_batch(self.batch, self.current))
        self.batch["schools"][0]["unexpected"] = True
        self.assertTrue(research.schema_errors(self.batch))

    def test_missing_evidence_and_baseline_hold_fields(self):
        self.confirm(start_time="08:30")
        for field in ("source_url", "source_locator", "checked_at"):
            with self.subTest(field=field):
                original = self.row[field]
                self.row[field] = None
                patch, _ = self.review()
                self.assertEqual(patch["changes"], [])
                self.assertNotIn("start_time", patch["research_verification"]["fields"])
                self.row[field] = original
        patch, notes = self.review(baseline=False)
        self.assertEqual(patch["changes"], [])
        self.assertEqual(patch["research_verification"]["fields"], [])
        self.assertTrue(any(n["field"] == "baseline_git_sha" for n in notes))

    def test_conflict_is_per_field_and_current_equal_candidate_is_already_applied(self):
        self.confirm(start_time="08:30", fee_jpy=27000, date="2027-02-01")
        current_exam = self.current["schools"][0]["exams"][0]
        current_exam.update(start_time="09:00", fee_jpy=27000)
        patch, notes = self.review()
        self.assertEqual(patch["changes"], [])
        self.assertIn("start_time", patch["research_verification"]["unconfirmed_fields"])
        self.assertIn("fee_jpy", patch["research_verification"]["fields"])
        self.assertIn("date", patch["research_verification"]["fields"])
        self.assertTrue(any(n["field"] == "start_time" and n["status"] == "conflict" for n in notes))

    def test_same_day_order_and_result_date_consistency(self):
        cases = [
            dict(assembly_time="09:00", start_time="08:30"),
            dict(start_time="09:00", end_time="08:30"),
            dict(date="2027-02-01", start_time="08:30", application_deadline="2027-02-01", application_deadline_time="09:00"),
            dict(result_date="2027-02-01", result_datetime="2027-02-02T09:00"),
            dict(result_datetime="2027-02-01T19:00", enrollment_deadline="2027-02-01", enrollment_deadline_time="18:00"),
        ]
        for values in cases:
            with self.subTest(values=values):
                batch = copy.deepcopy(self.batch)
                batch["exams"][0]["values"].update(values)
                self.assertTrue(research.validate_batch(batch, self.current))

    def test_retained_data_cannot_create_an_inconsistent_patch(self):
        self.confirm(date="2027-02-03", fee_jpy=27000)
        patch, notes = self.review()
        self.assertEqual([c["field"] for c in patch["changes"]], ["fee_jpy"])
        self.assertNotIn("date", patch["research_verification"]["fields"])
        self.assertTrue(any(n["status"] == "conflict" for n in notes))

    def test_check_note_and_conditional_variant_prevent_false_single_time(self):
        self.confirm(assembly_time="16:00", start_time="16:20")
        self.row["variants"] = [{
            "condition": "遅い集合を選択した場合", "values": {"assembly_time": "17:05"},
            "source_url": self.row["source_url"], "source_locator": "p.2 集合区分",
            "checked_at": CHECKED, "unconfirmed_fields": [],
        }]
        self.batch["check_notes"] = [{"school_id": "b08", "exam_id": "b08-1", "field": "start_time",
                                      "reason": "公式資料間で時刻不一致", "source_url": self.row["source_url"], "status": "conflict"}]
        patch, _ = self.review()
        self.assertEqual(patch["changes"], [])
        self.assertNotIn("assembly_time", patch["research_verification"]["fields"])
        self.assertIn("start_time", patch["research_verification"]["unconfirmed_fields"])

    def deadline(self, **updates):
        result = dict(id="deposit", label="延納金納入", date="2027-01-25", time="15:00",
                      condition="延納を希望する場合", source_url="https://example.org/enrollment.pdf",
                      source_locator="p.3 延納手続", checked_at=CHECKED, status="confirmed")
        result.update(updates)
        return result

    def test_additional_deadline_has_granular_trust_and_null_retains_known_time(self):
        old = self.deadline(time="16:00")
        self.current["schools"][0]["exams"][0]["additional_deadlines"] = [copy.deepcopy(old)]
        self.baseline = copy.deepcopy(self.current)
        self.confirm(additional_deadlines=[self.deadline(time=None)])
        patch, _ = self.review()
        self.assertEqual(patch["changes"], [])
        self.assertIn("additional_deadlines.deposit.date", patch["research_verification"]["fields"])
        self.assertIn("additional_deadlines.deposit.time", patch["research_verification"]["unconfirmed_fields"])
        self.assertNotIn("additional_deadlines", patch["research_verification"]["fields"])
        self.assertEqual(self.current["schools"][0]["exams"][0]["additional_deadlines"][0]["time"], "16:00")

    def test_additional_deadline_missing_source_and_list_conflict_are_held(self):
        self.confirm(additional_deadlines=[self.deadline(source_url=None)])
        patch, _ = self.review()
        self.assertEqual(patch["changes"], [])
        self.assertNotIn("additional_deadlines.deposit.date", patch["research_verification"]["fields"])
        self.row["values"]["additional_deadlines"] = [self.deadline()]
        self.current["schools"][0]["exams"][0]["additional_deadlines"] = [self.deadline(time="16:00")]
        patch, notes = self.review()
        self.assertEqual(patch["changes"], [])
        self.assertTrue(any(n["field"] == "additional_deadlines" and n["status"] == "conflict" for n in notes))

    def test_timebox_overruns_warn_without_rejecting_partial_research(self):
        self.batch["schools"][0].update(elapsed_minutes=23, events_elapsed_minutes=3)
        self.batch["finished_at"] = "2026-12-11T10:40:00+09:00"
        patch, notes = self.review()
        self.assertEqual(patch["changes"], [])
        self.assertEqual(sum(n["status"] == "warning" for n in notes), 3)
        self.assertEqual(self.batch["schools"][0]["elapsed_minutes"], 23)

    def test_provenance_timestamps_require_timezone_and_cannot_be_future(self):
        self.confirm(start_time="08:30")
        for stamp in ("2026-12-11T09:10:00", "2026-12-11T10:00:00+09:00"):
            self.row["checked_at"] = stamp
            self.assertTrue(research.validate_batch(self.batch, self.current))

    def test_views_are_reproducible_and_input_is_never_overwritten(self):
        self.confirm(start_time="08:30")
        before = copy.deepcopy(self.batch)
        proposal, notes = research.review_batch(self.batch, self.current, self.baseline)
        with tempfile.TemporaryDirectory() as folder:
            research.write_views(self.batch, proposal, notes, folder)
            expected = {"schools_overview.csv", "exams_2027.csv", "check_notes.csv", "proposed-patches.json"}
            self.assertEqual({p.name for p in Path(folder).iterdir()}, expected)
            first = {p.name: p.read_bytes() for p in Path(folder).iterdir()}
            research.write_views(self.batch, proposal, notes, folder)
            self.assertEqual(first, {p.name: p.read_bytes() for p in Path(folder).iterdir()})
            with (Path(folder) / "exams_2027.csv").open(encoding="utf-8-sig") as stream:
                row = next(csv.DictReader(stream))
                self.assertEqual(row["application_deadline_time"], "")
                self.assertEqual(row["start_time"], "08:30")
        self.assertEqual(self.batch, before)

    def test_cli_template_then_dry_run_leaves_repository_data_untouched(self):
        path = ROOT / "data/all_schools.json"
        original = path.read_bytes()
        with tempfile.TemporaryDirectory() as folder:
            command = [sys.executable, str(ROOT / "scripts/import_research_batch.py")]
            subprocess.run(command + ["--template", "b08", "c23", "c24", "--baseline-sha", SHA, "--out", folder],
                           cwd=ROOT, check=True, capture_output=True, text=True)
            batch = Path(folder) / "research-batch.json"
            subprocess.run(command + [str(batch), "--out", str(Path(folder) / "review")],
                           cwd=ROOT, check=True, capture_output=True, text=True)
            output = json.loads((Path(folder) / "review/proposed-patches.json").read_text())
            self.assertEqual(len(output["patches"]), 8)
            self.assertTrue(all(not p["changes"] and not p["research_verification"]["fields"] for p in output["patches"]))
        self.assertEqual(path.read_bytes(), original)

    def test_duplicate_json_keys_fail_instead_of_silently_replacing_values(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.json"
            path.write_text('{"fee_jpy":null,"fee_jpy":0}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
                research.read_json(path)


if __name__ == "__main__":
    unittest.main()
