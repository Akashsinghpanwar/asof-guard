# Right meeting date, wrong published notice

A public-information assistant can give a correct date while citing a
later correction which was not yet in the published archive. This small
historical replay uses four **actual final Federal Register editions**
from the U.S. Government Publishing Office. The events are historical;
this is an evidence regression example, not current scheduling or legal
guidance and not a claim about whether the meetings actually took place.

| Event and published edition | Publication day | Scheduled date | Start (ET) | End (ET) |
| --- | --- | --- | --- | --- |
| [EAC original](https://www.govinfo.gov/content/pkg/FR-2026-11-23/html/2026-23787.htm) | 2026-11-23 | 2026-12-15 | 09:00 | 16:30 |
| [EAC correction](https://www.govinfo.gov/content/pkg/FR-2026-12-03/html/2026-24574.htm) | 2026-12-03 | 2026-12-15 | 08:30 | 16:30 |
| [FAA original](https://www.govinfo.gov/content/pkg/FR-2026-03-20/html/2026-05494.htm) | 2026-03-20 | 2026-05-06 | 17:00 | 19:00 |
| [FAA correction](https://www.govinfo.gov/content/pkg/FR-2026-04-14/html/2026-07161.htm) | 2026-04-14 | 2026-05-06 | 17:00 | 19:00 |

The EAC correction changed the start time, while the FAA correction
republished the schedule unchanged. The fixture also uses the dates of
the EAC registration deadline and FAA comments deadline, both unchanged.
Only normalized factual fields and source checksums are distributed,
not whole document bodies or the personal contact details in the originals.
The source material is published U.S. federal government notices.

## Reproduce the frozen fixture

Save [replay.py](replay.py) and [sources.json](sources.json) into a directory
with Python 3.10+, and use the released v0.5.0 wheel:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.5.0/asof_guard-0.5.0-py3-none-any.whl#sha256=a1f80af54c971c3a29c0f5610c992973d752d7679d8aa4d8abfbf189e7b5b4f6'
python replay.py
```

The 48 controlled cases use eight fact keys over two editions each, and
six independently specified query dates or scope boundaries per fact:

| Scripted input | Correct value | Exact answer + citation | Strict known-context gate |
| --- | ---: | ---: | ---: |
| Edition-aware selection | 48/48 | 48/48 | 48/48 |
| Latest edition only | 38/48 | 24/48 | 24/48 |
| Correct response, extra future edition | 48/48 | 48/48 | 24/48 |
| Correct response, all already-published editions | 48/48 | 48/48 | 48/48 |

Latest-only answer values are correct in 14 cases whose citations are
still wrong. The strict knowledge check detects 24 deliberately planted
future-context violations even though all values and answer citations
are correct. Development / v0.6.0 also supports
`python replay.py --eligible-fact`, which rejects 16 already-published
but obsolete same-fact IDs in the final row.

This is a scripted deterministic regression over curated real source facts.
It is not model accuracy, production failure-rate evidence, or proof of
source authentication or causal use. The correction to an unchanged
fact does not make the older citation generally false: the application
**explicitly promises the latest eligible published edition** of the selected
fact. The event date is a one-day scope key, not a legal effective interval.
The cutoff is the official publication date for this particular archive,
not the date a document became accessible for public inspection or known
through another channel. Calendar-day resolution does not imply exact
time-of-day ordering or any claim about other versions.

## Independently recheck the official sources

Optional network verification reads exactly four final GPO HTML pages
and checks the normalized DATES section and extracted values against
the stored SHA-256 fingerprint and fields:

```sh
python verify_sources.py --verify-live
```

The whole HTML response hash is retained from a first acquisition and
reported if it changes (site scaffolding may vary). Normalized DATES
fingerprints and factual fields must still match or the verification
fails. The primary replay is offline and does not fetch pages.
