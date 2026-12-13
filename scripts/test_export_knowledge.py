import json
import sqlite3
import tempfile
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, FormatChecker
import unittest
from copy import deepcopy

from export_knowledge import ROOT, database, load, validate_days
from prepare_day import prepare, write_new
from us_calendar import load_calendar


class KnowledgeExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = load()

    def test_identity_and_review(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        database(db, self.bundle, "fixture")
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(db.execute("SELECT count(*) FROM days WHERE local_date BETWEEN "
                                    "'2026-12-13' AND '2026-12-19'").fetchone(), (7,))
        self.assertEqual(db.execute("""
            SELECT d.memorial_id, g.person_id, d.gospel FROM daily_guide d
            JOIN gospel_people g ON g.day_id=d.entry_id WHERE local_date='2026-12-14'
        """).fetchall(), [("person.st-john-of-the-cross", "person.st-john-the-baptist", "Matthew 21:23–27")])
        self.assertEqual(db.execute("SELECT count(*) FROM daily_guide WHERE question IS NULL "
                                    "AND reflection_id IS NOT NULL").fetchone(), (0,))
        for r in self.bundle["records"]:
            o = r["object"]
            self.assertEqual(db.execute("SELECT review_status FROM entries WHERE id=?",
                                        (o["id"],)).fetchone()[0], o["review"]["status"])

    def test_reference_year_and_coverage(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        database(db, self.bundle, "fixture")
        refs = {d["date"]: d for d in self.bundle["calendar"]}
        self.assertEqual((len(refs), min(refs), max(refs)), (364, "2026-11-29", "2027-11-27"))
        self.assertEqual(db.execute("SELECT count(*) FROM calendar_coverage").fetchone(), (364,))
        self.assertEqual(db.execute("SELECT count(*) FROM calendar_coverage WHERE reflection_id IS NOT NULL "
                                    "AND local_date BETWEEN '2026-12-13' AND '2026-12-26'").fetchone(), (14,))
        self.assertEqual(db.execute("SELECT count(*) FROM unresolved").fetchone(), (0,))
        self.assertEqual(refs["2026-12-25"]["gospel"], "John 1:1–18")
        self.assertEqual(refs["2027-03-27"]["lectionary"], "41")
        self.assertEqual(refs["2027-05-06"]["ascension_thursday"]["lectionary"], "58")
        self.assertEqual(refs["2027-05-09"]["lectionary"], "58")
        self.assertEqual(refs["2027-05-09"]["ascension_thursday"]["lectionary"], "60")
        self.assertEqual(refs["2027-11-02"]["gospel"], "John 6:37–40")
        self.assertEqual(refs["2027-06-29"]["people"],
                         ["person.st-peter-the-apostle", "person.st-paul-the-apostle"])

    def test_date_preparation_is_additive(self):
        schema = json.loads((ROOT / "schema/catholic-context.schema.json").read_text())
        validate = Draft202012Validator(schema, format_checker=FormatChecker()).validate
        for key in ("2026-12-14", "2027-11-28", "../escape"):
            with self.assertRaises(ValueError):
                prepare(self.bundle, key)
        for day in self.bundle["calendar"]:
            if any(r["object"].get("observance", {}).get("date") == day["date"] for r in self.bundle["records"]):
                continue
            obj = prepare(self.bundle, day["date"])
            validate(obj)
            self.assertEqual(obj["review"], {"status": "draft"})
            self.assertNotIn("reflection_id", obj["observance"])
            if len(day["people"]) > 1:
                self.assertNotIn("memorial_id", obj["observance"])
        with tempfile.TemporaryDirectory() as work:
            obj = prepare(self.bundle, "2027-05-17")
            target = write_new(Path(work), obj)
            self.assertEqual(yaml.safe_load(target.read_text())["observance"]["lectionary"], "572A")
            with self.assertRaises(FileExistsError):
                write_new(Path(work), obj)

    def test_rejects_inconsistent_calendar(self):
        records = {r["object"]["id"]: deepcopy(r) for r in self.bundle["records"]}
        records["liturgy.us.2026-12-14"]["object"]["observance"]["lectionary"] = 999
        with self.assertRaisesRegex(ValueError, "Calendar mismatch"):
            load_calendar(ROOT, records)
        del records["person.st-joseph"]
        with self.assertRaisesRegex(ValueError, "Invalid calendar person"):
            load_calendar(ROOT, records)
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "sources"
            folder.mkdir()
            (folder / "us-2027-people.yaml").write_text("{}")
            (folder / "us-2027.tsv").write_text("date")
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                load_calendar(Path(work), records)

    def test_invalid_calendar_edges(self):
        for key, value in (("memorial_id", "missing"), ("reflection_id", "person.st-joseph"),
                           ("date", "2026-12-13"), ("gospel", "Luke 99")):
            with self.subTest(key=key):
                records = {r["object"]["id"]: deepcopy(r) for r in self.bundle["records"]}
                records["liturgy.us.2026-12-14"]["object"]["observance"][key] = value
                with self.assertRaises(ValueError):
                    validate_days(records)


if __name__ == "__main__":
    unittest.main()
