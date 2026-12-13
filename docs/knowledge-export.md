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

## U.S. reference calendar

The 2027 U.S. Roman Rite year runs from November 29, 2026 through November 27, 2027. The calendar index contains 364 local dates. It is editorial planning data. Only separately authored YAML objects have review histories. Each meditation has its own sources, question and review state. The current run of 14 meditations covers December 13–26, 2026.

The optional JSON `calendar` array and SQLite `calendar_index` hold the same reference data. Each date has a Gospel citation, a string Lectionary number (including 690A and 572A), a page link, optional selection notes and zero or more people associated with the celebration. SQLite normalizes the latter into `calendar_people`. The object schema in v0.6 accepts a positive integer or a suffixed number for an authored observance. Never infer a Gospel appearance from a feast, or a feast from a Gospel appearance.

The index uses numerical assignments from the [USCCB calendar](https://www.usccb.org/resources/2027cal.pdf), with [All Souls](https://bible.usccb.org/bible/readings/110227.cfm) as one allowed choice. The TSV in `sources/us-2027.tsv` omits empty trailing fields. The companion people file covers selected celebrations only. No reading text, third-party reflection or artwork is bundled.

For planning we use a long form where available, the daytime Mass on Christmas and Easter Sunday, the Passion at Mass on Palm Sunday, the evening celebration on Holy Thursday and the Easter Vigil on Holy Saturday. On November 2 the assigned passage can vary. The main column assumes the Sunday transfer of Ascension. On May 6 and 9 the `ascension_thursday` object supplies the alternative in provinces that keep Thursday. Local calendars, optional memorials, vigils, scrutinies and other options may differ. Check the source and local calendar before preparing content.

```sql
SELECT local_date, gospel, thursday_gospel, selection, source
FROM calendar_coverage WHERE entry_id IS NULL ORDER BY local_date;

SELECT p.local_date, e.title FROM calendar_people p
JOIN entries e ON e.id=p.person_id ORDER BY p.local_date, e.title;
```

## Prepare and review one date

```sh
python3 scripts/prepare_day.py 2027-06-29
python3 scripts/prepare_day.py 2027-06-29 --write
python3 scripts/test_export_knowledge.py
```

Preview is the default. The write option creates a single new calendar draft and refuses replacements. Verify the selection, add a specific reading link and identify actual Gospel figures before submitting. Joint celebrations link both people without picking one to feature. The command leaves reflections to an author. Run the exporter again to check the new entry against the reference data.

On a local website build, open `/review/knowledge?date=2026-12-14` to compare the calendar, Gospel figures, commemoration and meditation. Clear the date to search across the corpus. The source filter highlights references missing URLs, including internal sources for which no public link may exist. It does not check the availability of external pages. The page reads public Git content. Only the existing authenticated proposal workflow can submit corrections. Appointed reviewers follow the [review checklist](REVIEW_CHECKLIST.md) and record decisions separately in Git. No filter, script or correction can grant theological approval.

Consumers should apply their publication policy to each individual record, preserve attribution and keep source links. Never infer review for a linked record. See the [review checklist](REVIEW_CHECKLIST.md), [source rights](SOURCE_RIGHTS.md) and [licensing](../LICENSING.md). Citations confer no reproduction rights to external works.
