"""Factual index of Gospel references, separate from the editorial corpus."""
import csv
import re
from datetime import date, timedelta

import yaml

FIRST = date(2026, 11, 29)
NEXT_ADVENT = date(2027, 11, 28)
REGIONAL = {"2027-05-06", "2027-05-09"}
SOURCE = "https://www.usccb.org/resources/2027cal.pdf"
ALL_SOULS = "https://bible.usccb.org/bible/readings/110227.cfm"


def assignment(number, gospel):
    if not re.fullmatch(r"[1-9][0-9]*[A-Z]?", number or "") or not re.fullmatch(
        r"(Matthew|Mark|Luke|John) [1-9]\d*:\d+[a-d]?(?:[–,;] ?(?:\d+:)?\d+[a-d]?)*", gospel or ""
    ):
        raise ValueError(f"Invalid Gospel assignment {number} {gospel}")
    return {"lectionary": number, "gospel": gospel}


def load_calendar(root, objects):
    sources = root / "sources"
    people = yaml.safe_load((sources / "us-2027-people.yaml").read_text(encoding="utf-8"))
    with (sources / "us-2027.tsv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    if len(rows) != (NEXT_ADVENT - FIRST).days:
        raise ValueError("Incomplete US calendar")
    by_date = {}
    for i, row in enumerate(rows):
        key = row["date"]
        if key != (FIRST + timedelta(days=i)).isoformat() or None in row:
            raise ValueError(f"Unexpected calendar row for {key}")
        page = int(row["pdf_page"])
        if not 1 <= page <= 63:
            raise ValueError(f"Invalid calendar page for {key}")
        ids = people.pop(key, [])
        if len(set(ids)) != len(ids) or any(
            objects.get(pid, {}).get("object", {}).get("entity_type") != "person" for pid in ids
        ):
            raise ValueError(f"Invalid calendar person for {key}")
        day = {
            "calendar": "US-Roman", "date": key, **assignment(row["lectionary"], row["gospel"]),
            "source": f"{SOURCE}#page={page}", "people": ids, "selection": row["selection"] or None,
        }
        if key == "2027-11-02":
            day["selection_source"] = ALL_SOULS
        if key in REGIONAL:
            day["ascension_thursday"] = assignment(row["thursday_lectionary"], row["thursday_gospel"])
        elif row["thursday_lectionary"] or row["thursday_gospel"]:
            raise ValueError(f"Unexpected Ascension variant for {key}")
        by_date[key] = day
    if people:
        raise ValueError("Calendar people outside the indexed year")
    for record in objects.values():
        obs = record["object"].get("observance")
        if obs and obs["date"] in by_date:
            ref = by_date[obs["date"]]
            if (obs["gospel"] != ref["gospel"] or str(obs["lectionary"]) != ref["lectionary"]
                    or ("memorial_id" in obs and obs["memorial_id"] not in ref["people"])):
                raise ValueError(f"Calendar mismatch for {obs['date']}")
    return list(by_date.values())
