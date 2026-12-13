# Knowledge snapshots

Git is the canonical source. A snapshot is a rebuildable local database and a portable JSON file from the same inputs. Both include **drafts** for inspection. Neither is a publication feed.

## Build from a clean checkout

Use Python 3.10+ and a clean checkout of the commit you want to consume. Keep output outside the repository. The exporter does not read environment credentials or connect to a network.

```sh
python3 -m venv ../context-env
. ../context-env/bin/activate
python3 -m pip install -r scripts/requirements-export.txt
git rev-parse HEAD
python3 scripts/test_export_knowledge.py
python3 scripts/export_knowledge.py --out ../context-build
```

Pin the printed Git revision and JSON SHA-256 together in a downstream release. The hash covers the exact UTF-8 JSON bytes, including their final newline. SQLite stores the same digest in the snapshot table. Rebuild both files after edits. Never edit generated files to change review status.

## Inspect

Open `knowledge.sqlite` in SQLite 3.38+.

```sql
SELECT local_date, title, gospel, memorial, question,
       day_status, memorial_status, reflection_status
FROM daily_guide ORDER BY local_date;

SELECT d.local_date, e.title FROM days d
JOIN gospel_people g ON d.entry_id = g.day_id
JOIN entries e ON e.id = g.person_id ORDER BY d.local_date;

SELECT reference, url FROM citations WHERE entry_id = 'person.st-john-of-the-cross';
SELECT * FROM unresolved ORDER BY entry_id, target_id;
```

The `entries` table keeps the original object JSON, path and review state. General relationships may point to planned entries. The unresolved view reports these. Calendar references must resolve to the correct type. A person mentioned in a passage and a person commemorated that day have different roles.

## Data contract

The JSON envelope has format `catholic-context/v1` and an ordered array of records. Each record includes the repository-relative YAML path and the schema-validated object. The version refers to the envelope. The knowledge schema adds optional observance metadata and an optional devotional question in v0.5.

The December 13–19, 2026 pilot covers the default U.S. Roman Rite assignments. It omits local variations and alternate readings. Check each assignment against the [USCCB calendar](https://www.usccb.org/resources/2026cal.pdf#page=48). Each meditation has its own entry, Gospel reference and review history. A question shares the review of its meditation. Material changes require a fresh review.

Consumers should apply their publication policy to each individual record, preserve attribution and keep source links. Never infer review for a linked record. See the [review checklist](REVIEW_CHECKLIST.md), [source rights](SOURCE_RIGHTS.md) and [licensing](../LICENSING.md). Citations confer no reproduction rights to external works.
