import sqlite3
import unittest
from copy import deepcopy

from export_knowledge import database, load, validate_days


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
