"""Print one sourced calendar draft, or explicitly create a new file without overwriting."""
import argparse
from pathlib import Path

import yaml

from export_knowledge import ROOT, load


def prepare(bundle, date):
    day = next((d for d in bundle["calendar"] if d["date"] == date), None)
    if not day:
        raise ValueError("Choose a date from the indexed U.S. year.")
    if any(r["object"].get("observance", {}).get("date") == date for r in bundle["records"]):
        raise ValueError("This date already has an entry. Review the existing file.")
    number = day["lectionary"]
    gospel = day["gospel"]
    source = day.get("selection_source", day["source"])
    notes = ["Calendar metadata only. Check local observances and optional readings."]
    if day["selection"]:
        notes.append(day["selection"] + ".")
    if "ascension_thursday" in day:
        alt = day["ascension_thursday"]
        notes.append(f"Where Ascension falls on Thursday, use {alt['gospel']} ({alt['lectionary']}).")
    obs = dict(calendar=day["calendar"], date=date, gospel=gospel, gospel_person_ids=[],
               lectionary=int(number) if number.isdecimal() else number)
    if len(day["people"]) == 1:
        obs["memorial_id"] = day["people"][0]
    return {
        "id": f"liturgy.us.{date}", "entity_type": "liturgy", "title": f"Gospel for {date}",
        "summary": f"One U.S. Gospel assignment for {date} is {gospel} (Lectionary {number}).",
        "classification": None, "review": {"status": "draft"},
        "sources": [
            {"source_type": "liturgy", "reference": f"U.S. liturgical calendar, {date}", "url": day["source"]},
            {"source_type": "scripture", "reference": f"{gospel} (Lectionary {number})", "url": source},
        ],
        "observance": obs, "relationships": {"related": day["people"]}, "notes": " ".join(notes),
    }


def write_new(root: Path, draft):
    path = root / "context/liturgy/us" / (draft["observance"]["date"] + ".yaml")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        f.write(render(draft))
    return path


def render(draft):
    return "# DRAFT — theological review pending\n" + yaml.safe_dump(
        draft, allow_unicode=True, sort_keys=False, width=86)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("date", help="YYYY-MM-DD, local civil date")
    parser.add_argument("--write", action="store_true", help="Create a new YAML file instead of previewing")
    args = parser.parse_args()
    try:
        draft = prepare(load(), args.date)
        if args.write:
            print(write_new(ROOT, draft))
        else:
            print(render(draft), end="")
    except (ValueError, FileExistsError) as exc:
        parser.error(str(exc))
