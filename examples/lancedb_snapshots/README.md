# LanceDB: table snapshots do not establish source dates

If a RAG assistant answers questions about historical policy, a physical
database version is useful for reproducing a read, but it is not the date
an original policy was published. Imports can backfill old documents today;
two edits today can contain years of source history.

This replay creates an actual local LanceDB table in a temporary directory.
The first database commit imports one historical edition; the second imports
two more. All three synthetic editions say **48 hours**. They apply from
January 1, but were published on December 20, March 1 and April 1 respectively.
The independently authored manifest records both dates and exact immutable
source IDs. Ingestion time is deliberately separate.

## Run it

Python 3.11+ in a fresh environment, no database server, credentials or model:

```sh
python -m pip install 'lancedb==0.42.1' 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.6.1/asof_guard-0.6.1-py3-none-any.whl#sha256=78aaf6d6434b72d59986fee1dd15eae0ffb67e2d18589d77cfd15cf87762d5db'
python -m examples.lancedb_snapshots.replay
```

Run from the repository root, or download [replay.py](replay.py) into an
otherwise empty folder and run `python replay.py` after the same installation.
It creates and cleans up only its own local temporary table.

| Retrieval strategy | Value passes | Exact answer + evidence | Strict context passes |
| --- | ---: | ---: | ---: |
| Partial import snapshot, two dates | 5/10 | 5/10 | 5/10 |
| Complete snapshot, effective date only | 9/10 | 5/10 | 5/10 |
| Complete snapshot, two dates, filter after top-2 | 8/10 | 8/10 | 8/10 |
| Complete snapshot, two dates, filter before top-2 | 10/10 | 10/10 | 10/10 |

All ten query expectations are specified independently in the source. The
value score includes correctly abstaining when no edition is eligible.
The effective-only mode returns four correct values with the wrong edition
and one answer before any source was known. The old-snapshot mode has
correct eligibility but lacks five required answers. The postfilter mode
misses two historical answers because newer vectors consume both candidate
slots before filtering. These are controlled exact vector searches with
hand-set distances, not LLM accuracy or a performance benchmark.

## Apply the pattern

1. Retain separate immutable source versions in the table. Record their
   effective and knowledge intervals from independent publication history,
   not the timestamp of a database commit.
2. Pin and record the physical table version independently for replay.
3. Filter both half-open intervals **before** ranking:

   ```python
   # e and k are validated integer calendar-day ordinals.
   where = (
       "fact = 'response_hours' "
       f"AND effective_start <= {e} AND effective_end > {e} "
       f"AND known_start <= {k} AND known_end > {k}"
   )
   hits = table.search(vector).where(where, prefilter=True).limit(2).to_list()
   ```

   The fixed fact literal and validated integers here avoid interpolating
   arbitrary user text. In general use safely constructed/parameterized
   predicates supported by your application. This single-fact fixture
   abstains unless exactly one revision is returned.
4. Capture source IDs from the full serialized model input, independently
   of emitted citations. Grade against the reviewed query plan and manifest.
   The more restrictive `require_eligible_fact_context` policy is appropriate
   only when the assistant promises to supply exclusively eligible
   same-fact versions, not when it deliberately compares history.

Physical snapshots can be very valuable when you have an independently
verified mapping to the application state; they do not replace source-release
metadata, and no test recovers evidence absent from the index.

References: official LanceDB [table versioning](https://docs.lancedb.com/oss/v0-42-1/management/table)
and [metadata filtering](https://docs.lancedb.com/oss/v0-42-1/search/filtering).
A [historical upstream filter-order issue](https://github.com/lancedb/lancedb/issues/7232)
was specific to namespace pushdown and is closed. This example uses embedded
local mode and explicitly requested pre/postfilter behavior, not a
reproduction of that bug. No live service, embedding model, access-control
policy or production behavior is tested.
