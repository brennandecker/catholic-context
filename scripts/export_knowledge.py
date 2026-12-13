"""Build a local, queryable snapshot from canonical YAML. No network access."""
import argparse
import hashlib
import json
import sqlite3
import tempfile
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, FormatChecker

from us_calendar import load_calendar

ROOT = Path(__file__).resolve().parents[1]


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def load(root=ROOT):
    schema = json.loads((root / "schema/catholic-context.schema.json").read_text())
    validate = Draft202012Validator(schema, format_checker=FormatChecker()).validate
    objects = {}
    for path in sorted((root / "context").rglob("*.yaml")):
        obj = yaml.safe_load(path.read_text(encoding="utf-8"))
        validate(obj)
        key = obj["id"]
        if key in objects or not obj["sources"]:
            raise ValueError(f"Duplicate ID or missing sources at {path}")
        objects[key] = {"path": path.relative_to(root).as_posix(), "object": obj}
    if not objects:
        raise ValueError("No knowledge objects")
    validate_days(objects)
    return {"format": "catholic-context/v1", "records": list(objects.values()),
            "calendar": load_calendar(root, objects)}


def validate_days(objects):
    dates = set()
    for key, record in objects.items():
        obj = record["object"]
        day = obj.get("observance")
        if not day:
            continue
        pair = (day["calendar"], day["date"])
        if pair in dates:
            raise ValueError(f"Duplicate observance {pair}")
        dates.add(pair)
        if not any(s["source_type"] == "scripture" and day["gospel"] in s["reference"]
                   for s in obj["sources"]):
            raise ValueError(f"{key} needs a source for its Gospel reference")
        if not any(s["source_type"] == "liturgy" and s.get("url") for s in obj["sources"]):
            raise ValueError(f"{key} needs a calendar source")
        targets = [(i, "person") for i in day["gospel_person_ids"]]
        if "memorial_id" in day:
            targets.append((day["memorial_id"], "person"))
        if "reflection_id" in day:
            targets.append((day["reflection_id"], "devotion"))
        for target, kind in targets:
            other = objects.get(target, {}).get("object", {})
            if other.get("entity_type") != kind or target not in obj.get("relationships", {}).get("related", []):
                raise ValueError(f"{key} needs a related {kind} record for {target}")
            if kind == "devotion" and (
                not other.get("reflection_question")
                or key not in other.get("relationships", {}).get("related", [])
                or not any(s["source_type"] == "scripture" and day["gospel"] in s["reference"]
                           for s in other["sources"])
            ):
                raise ValueError(f"{target} does not match the Gospel for {key}")


def database(db, bundle, digest):
    db.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE snapshot(format TEXT, sha256 TEXT);
        CREATE TABLE entries(id TEXT PRIMARY KEY, kind TEXT, title TEXT, summary TEXT,
            review_status TEXT, path TEXT UNIQUE, object_json TEXT NOT NULL);
        CREATE INDEX entry_kind ON entries(kind,review_status);
        CREATE TABLE citations(entry_id TEXT REFERENCES entries, position INTEGER,
            source_type TEXT, reference TEXT, url TEXT, PRIMARY KEY(entry_id,position));
        -- Existing records may cite planned IDs. Preserve them and expose unresolved targets.
        CREATE TABLE relationships(entry_id TEXT REFERENCES entries, relation TEXT, target_id TEXT,
            PRIMARY KEY(entry_id,relation,target_id));
        CREATE INDEX incoming ON relationships(target_id);
        CREATE VIEW unresolved AS SELECT * FROM relationships
            WHERE target_id NOT IN (SELECT id FROM entries);
        CREATE TABLE calendar_index(calendar TEXT, local_date TEXT, lectionary TEXT, gospel TEXT,
            source TEXT, selection TEXT, selection_source TEXT, thursday_lectionary TEXT,
            thursday_gospel TEXT, PRIMARY KEY(calendar,local_date));
        CREATE TABLE calendar_people(calendar TEXT, local_date TEXT, person_id TEXT REFERENCES entries,
            PRIMARY KEY(calendar,local_date,person_id),
            FOREIGN KEY(calendar,local_date) REFERENCES calendar_index);
        CREATE TABLE days(calendar TEXT, local_date TEXT, entry_id TEXT UNIQUE REFERENCES entries,
            lectionary INTEGER, gospel TEXT, memorial_id TEXT REFERENCES entries,
            reflection_id TEXT REFERENCES entries, PRIMARY KEY(calendar,local_date));
        CREATE TABLE gospel_people(day_id TEXT REFERENCES days(entry_id),
            person_id TEXT REFERENCES entries, PRIMARY KEY(day_id,person_id));
        CREATE VIEW calendar_coverage AS
            SELECT c.*, d.entry_id, d.day_status, d.reflection_id, d.reflection_status,
                d.memorial_id, d.memorial_status
            FROM calendar_index c LEFT JOIN daily_guide d USING(calendar,local_date);
        CREATE VIEW daily_guide AS
            SELECT d.*, e.title, e.review_status AS day_status,
                m.title AS memorial, m.review_status AS memorial_status,
                r.summary AS reflection, json_extract(r.object_json,'$.reflection_question') AS question,
                r.review_status AS reflection_status
            FROM days d JOIN entries e ON e.id=d.entry_id
            LEFT JOIN entries m ON m.id=d.memorial_id LEFT JOIN entries r ON r.id=d.reflection_id;
    """)
    db.execute("INSERT INTO snapshot VALUES (?,?)", (bundle["format"], digest))
    for record in bundle["records"]:
        o = record["object"]
        db.execute("INSERT INTO entries VALUES (?,?,?,?,?,?,?)", (
            o["id"], o["entity_type"], o["title"], o["summary"], o["review"]["status"],
            record["path"], encode(o)))
        for n, s in enumerate(o["sources"]):
            db.execute("INSERT INTO citations VALUES (?,?,?,?,?)", (
                o["id"], n, s["source_type"], s["reference"], s.get("url")))
        for relation, targets in o.get("relationships", {}).items():
            for target in targets:
                db.execute("INSERT INTO relationships VALUES (?,?,?)", (o["id"], relation, target))
    for record in bundle["records"]:
        o = record["object"]
        day = o.get("observance")
        if day:
            db.execute("INSERT INTO days VALUES (?,?,?,?,?,?,?)", (
                day["calendar"], day["date"], o["id"], day["lectionary"], day["gospel"],
                day.get("memorial_id"), day.get("reflection_id")))
            for person in day["gospel_person_ids"]:
                db.execute("INSERT INTO gospel_people VALUES (?,?)", (o["id"], person))

    for day in bundle["calendar"]:
        alt = day.get("ascension_thursday", {})
        db.execute("INSERT INTO calendar_index VALUES (?,?,?,?,?,?,?,?,?)", (
            day["calendar"], day["date"], day["lectionary"], day["gospel"], day["source"],
            day["selection"], day.get("selection_source"), alt.get("lectionary"), alt.get("gospel")))
        for pid in day["people"]:
            db.execute("INSERT INTO calendar_people VALUES (?,?,?)", (day["calendar"], day["date"], pid))


def export(output):
    bundle = load()
    raw = (encode(bundle) + "\n").encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        sql = Path(tmp) / "knowledge.sqlite"
        db = sqlite3.connect(sql)
        try:
            with db:
                database(db, bundle, digest)
                gaps = db.execute("SELECT count(*) FROM unresolved").fetchone()[0]
        finally:
            db.close()
        feed = Path(tmp) / "knowledge.json"
        feed.write_bytes(raw)
        sql.replace(output / sql.name)
        feed.replace(output / feed.name)
    print(f"{len(bundle['records'])} objects, {len(bundle['calendar'])} calendar dates, {gaps} unresolved general links. JSON SHA-256 {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="Directory for the generated files")
    export(parser.parse_args().out)
