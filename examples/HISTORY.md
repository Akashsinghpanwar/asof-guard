# Guard the reference manifest against rewritten history

An application can pass every regression test against a newly overwritten
manifest and still be wrong about its past. Separate the evaluator's
reference update from the application evaluation.

The development command `audit-history` compares **trusted reference
decisions** before and after a manifest change through an inclusive
knowledge cutoff chosen by the maintainer:

```sh
python -m asof_guard audit-history examples/delta/before.json examples/delta/after.json --known-through 2026-03-14
# Exit 1: the removed notice fact changes two historical decisions.
```

The refund correction is first known on March 15, so adding that correction
and closing the old knowledge interval preserves earlier decisions.
Removing the old notice changes what the manifest says was known before
March 15; the audit flags this even if a new retriever correctly abstains
against the new manifest. Restoring legitimate historical evidence makes
the audit pass. If a manifest itself contained an incorrect record,
legitimate correction of historical data can also trigger this gate:
investigate and approve an explicit change instead of automatically
rejecting all corrections.

The planner uses changed fact scopes and boundary neighbours from both
manifests, filtering to knowledge dates at or before the requested cutoff.
For every effective boundary it additionally checks the exact cutoff.
It compares reference decision status, strict scalar value, source IDs
and reason. The limit bounds the exact historical matrix, including cutoff queries.
Knowledge dates after the cutoff do not consume this audit's limit; oversized
historical plans still fail rather than truncate. Full delta planning has its
own independent limit. For example, a synthetic manifest with one historical
refund record and 150 later revisions previously exceeded the default
10,000-case delta limit even for a cutoff before all later revisions. The
historical audit now checks all 906 required boundary cases, still detects
a changed historical value, and refuses a limit of 905. Unchanged manifests
check zero queries. This is not a model run.

## Retrospective check on the archived PEP 719 fixture

```sh
python -m examples.pep719.history_audit
```

The script reconstructs successive prefixes of the five pinned revisions
already included in the [public-domain/CC0 PEP 719 fixture](pep719/README.md).
The prefixes inherit the final fixture's interval-end conventions, and each
audit stops on the day before the newly added recorded commit. They are
retrospective reference snapshots, not independently saved operational
manifests.

| Newly added recorded revision | Frozen cutoff | Reference decisions checked | Changed |
| --- | --- | ---: | ---: |
| 2024-09-07 | 2024-09-06 | 36 | 0 |
| 2024-09-28 | 2024-09-27 | 60 | 0 |
| 2024-10-01 | 2024-09-30 | 84 | 0 |
| 2024-10-09 | 2024-10-08 | 108 | 0 |

For a deliberate destructive update retaining only the October 9 records,
48 of the 108 pre-October 9 decisions change. The audit detects the missing
historical evidence even before any candidate responses are captured.
These are deterministic reference checks on the curated archive, not
production failure rates, model accuracy or independent publication-time
verification.

Python API: `audit_history(previous, current, known_through="2024-10-08")`.
Keep its detailed result private: it includes historical expected values
and source IDs. Use the independent [delta query plan](delta/README.md)
for actual captured application tests afterward. Reference manifests
must be trustworthy; this audit does not authenticate their source data.
