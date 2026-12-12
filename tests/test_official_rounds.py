"""Identity, migration and evidence regressions for the official-round importer."""
import copy
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import import_official_rounds as official


class OfficialRoundTests(unittest.TestCase):
    def setUp(self):
        self.source = {"source_url": "https://example.org/2027.pdf", "source_locator": "2027 p.2",
                       "checked_at": "2026-12-11T10:00:00+09:00"}
        self.old = {"exam_id": "42-1", "label": "旧4科", "date": "2027-02-01", "slot": "AM",
                    "subjects": "4科", "fee_jpy": 25000, "hensachi_yotsuya80": 37,
                    "provisional": True, "costs": None}
        self.master = {"meta": {"year": 2027, "counts": {"total_schools": 1, "total_exams": 1}},
                       "schools": [{"school_id": "s42", "name": "麹町学園女子", "type": "女子校", "exams": [self.old]}]}
        self.row = {"school_id": "s42", "source_round_key": "general_select_1", "official_label": "一般",
            "values": {"date": "2027-02-01", "slot": "AM", "label": "一般（2科4科）", "subjects": "4科/2科",
                       "application_deadline": "2027-02-01", "application_deadline_time": "00:00",
                       "result_date": "2027-02-01", "result_datetime": None,
                       "enrollment_deadline": "2027-02-03", "enrollment_deadline_time": "15:00",
                       "assembly_time": "08:30", "start_time": "09:00", "end_time": None, "fee_jpy": 20000},
            **self.source, "unconfirmed_fields": ["result_datetime", "end_time"],
            "variants": [{"condition": "2科選択", "values": {"end_time": "10:25"}, **self.source, "unconfirmed_fields": []},
                         {"condition": "4科選択", "values": {"end_time": "11:30"}, **self.source, "unconfirmed_fields": []}]}
        self.batch = {"schema_version": "official-rounds-1.0", "request_id": "test", "request_version": 1,
            "run_id": "test-run", "source_run_id": "source-run", "admission_year": 2027, "baseline_git_sha": "8" * 40,
            "started_at": "2026-12-11T10:00:00+09:00", "finished_at": "2026-12-11T10:10:00+09:00",
            "schools": [{"school_id": "s42", "school_name": "麹町学園女子", "elapsed_minutes": 1}],
            "official_rounds": [self.row], "check_notes": []}
        self.school_review = {"schools": [{"school_id": "s42", "school_name": "麹町学園女子",
            "official_url": "https://example.org/", "elapsed_minutes": 1, "events_elapsed_minutes": 0,
            "events_summary": []}], "check_notes": []}
        self.prior = {"schools": [], "exams": [], "check_notes": []}
        self.candidate = {"automatic_exam_changes": [], "manual_clears": [], "verification_changes": [], "school_changes": []}

    def generate(self):
        originals = {name: copy.deepcopy(self.master) for name in official.DATA_FILES}
        return official.generate(self.batch, originals, self.school_review, self.prior, self.candidate)

    def test_old_four_subject_id_keeps_score_and_two_subject_sibling_is_unknown(self):
        data, registry, views, validation = self.generate()
        exams = {e["exam_id"]: e for e in data["all_schools.json"]["schools"][0]["exams"]}
        four = exams["42-1"]
        two = exams["s42-r-general-select-1-2k"]
        self.assertEqual((four["subjects"], four["hensachi_yotsuya80"], four["end_time"]), ("4科", 37, "11:30"))
        self.assertEqual((two["subjects"], two["hensachi_yotsuya80"], two["end_time"]), ("2科", None, "10:25"))
        self.assertEqual(four["official_round_id"], two["official_round_id"])
        self.assertTrue(all(v["condition"].startswith("4科") for v in four["variants"]))
        self.assertIn("end_time", four["research_verification"]["fields"])
        self.assertNotIn("end_time", four["research_verification"]["unconfirmed_fields"])
        self.assertEqual(two["application_deadline_time"], "00:00")
        self.assertEqual(validation["idempotency"], {"pass2_data_changed": False, "pass2_registry_changed": False})

    def test_registry_survives_date_change_and_does_not_use_date_as_identity(self):
        registry = official.make_registry(self.batch, self.master)
        self.row["values"]["date"] = "2027-02-02"
        changed = official.make_registry(self.batch, self.master, registry)
        self.assertEqual(registry, changed)
        self.assertNotIn("2027", str(registry["rounds"][0]["app_entries"]))

    def test_duplicate_round_key_and_out_of_window_are_rejected(self):
        self.batch["official_rounds"].append(copy.deepcopy(self.row))
        with self.assertRaisesRegex(ValueError, "duplicate round key"):
            official.validate_catalog(self.batch, self.master)
        self.batch["official_rounds"].pop()
        self.row["values"]["date"] = "2027-03-01"
        with self.assertRaisesRegex(ValueError, "outside January"):
            official.validate_catalog(self.batch, self.master)

    def test_missing_evidence_cannot_make_active_exam(self):
        self.row["source_locator"] = None
        with self.assertRaisesRegex(ValueError, "identity/date not confirmed"):
            official.exam_from_round(self.row, {"exam_id": "new", "subject_scope": "official", "retain_existing_score": False}, 2027)

    def test_later_review_evidence_requires_explicit_review_timestamp(self):
        self.row["variants"][0]["checked_at"] = "2026-12-12T10:00:00+09:00"
        with self.assertRaisesRegex(ValueError, "checked_at exceeds"):
            official.validate_catalog(self.batch, self.master)
        official.validate_catalog(self.batch, self.master, "2026-12-12T10:00:00+09:00")

    def test_new_record_never_borrows_existing_score(self):
        exam = official.exam_from_round(self.row, {"exam_id": "new", "subject_scope": "official", "retain_existing_score": False}, 2027, self.old)
        self.assertIsNone(exam["hensachi_yotsuya80"])
        self.assertIsNone(exam["end_time"])
        self.assertIn("end_time", exam["research_verification"]["unconfirmed_fields"])
        self.assertIsNone(exam["result_datetime"])

    def test_conditional_fee_remains_unknown_not_zero(self):
        self.row["values"]["fee_jpy"] = 5000
        self.row["variants"][1]["values"]["fee_jpy"] = 10000
        exam = official.exam_from_round(self.row, {"exam_id": "new", "subject_scope": "official", "retain_existing_score": False}, 2027)
        self.assertIsNone(exam["fee_jpy"])
        self.assertNotIn("fee_jpy", exam["research_verification"]["fields"])

    def test_conflicting_deadline_kept_without_confirmed_time(self):
        self.row["values"]["additional_deadlines"] = [{"id": "document", "label": "書類", "date": "2027-01-30", "time": None,
            "condition": "帰国生加点", "status": "conflict", **self.source}]
        exam = official.exam_from_round(self.row, {"exam_id": "new", "subject_scope": "official", "retain_existing_score": False}, 2027)
        self.assertEqual(exam["additional_deadlines"][0]["status"], "conflict")
        self.assertNotIn("additional_deadlines.document.time", exam["research_verification"]["fields"])

    def test_legacy_preserves_old_value_and_never_reuses_id(self):
        school = self.master["schools"][0]
        school["school_id"] = "c80"
        school["type"] = "共学校"
        school["exams"] = [dict(self.old, exam_id=f"c80-{n}", date=f"2027-02-0{n}") for n in range(1, 5)]
        self.batch["schools"][0]["school_id"] = "c80"
        self.school_review["schools"][0]["school_id"] = "c80"
        self.row.update(school_id="c80", source_round_key="schedule_c")
        original = copy.deepcopy(school["exams"])
        data, registry, views, _ = self.generate()
        exams = {e["exam_id"]: e for e in data["all_schools.json"]["schools"][0]["exams"]}
        for old in original[1:]:
            legacy = exams[old["exam_id"]]
            self.assertEqual({k: legacy[k] for k in old}, old)
            self.assertEqual(legacy["lifecycle_status"], "legacy_unresolved")
            self.assertEqual(legacy["replacement_exam_ids"], ["c80-r-schedule-c"])
        header, *rows = views["exams_2027"]
        legacy_view = next(dict(zip(header, row)) for row in rows if row[2] == "c80-3")
        self.assertEqual(legacy_view["date"], "")
        self.assertEqual(legacy_view["lifecycle_status"], "legacy_unresolved")

    def test_registry_rejects_reassigning_a_legacy_id(self):
        registry = official.make_registry(self.batch, self.master)
        registry["legacy_exams"].append({"school_id": "s42", "exam_id": "42-1"})
        with self.assertRaisesRegex(ValueError, "cannot become an active"):
            official.validate_registry(registry)

    def test_prior_candidate_refuses_a_concurrent_value_change(self):
        candidate = copy.deepcopy(self.candidate)
        candidate["automatic_exam_changes"] = [{"school_id": "s42", "exam_id": "42-1", "changes": [
            {"field": "fee_jpy", "before": 24000, "after": 23000}]}]
        with self.assertRaisesRegex(ValueError, "field changed"):
            official.apply_prior_review(copy.deepcopy(self.master), candidate, self.prior)


if __name__ == "__main__":
    unittest.main()
