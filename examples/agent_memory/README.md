# AI memory: a late update is not a time machine

Imagine an AI assistant remembers your workspace plan. Basic expires on Jan 31.
The workspace is upgraded to Pro effective Feb 1, but the assistant doesn't
learn this until Feb 10. On Mar 1 a corrected record confirms Pro again.

If somebody asks on Feb 9, the assistant shouldn't use a memory first recorded
on Feb 10. If the assistant answers a historical question after Mar 1 with the
right word "Pro", the evidence ID still matters.

This standalone Python example models memory revisions using an immutable
synthetic event log (no real personal information, AI API, or memory service).
It is an acceptance-test pattern for applications that promise historical
answers or no look-ahead, not a claim that ordinary present-day chat memory
should follow this policy.

| Effective date | First recorded | Value | Actual evidence ID |
| --- | --- | --- | --- |
| Jan 1, expires Feb 1 | Jan 1 | Basic | policy-old |
| Feb 1 | Feb 10 | Pro | policy-new |
| Feb 1 | Mar 1 | Pro | policy-corrected (supersedes policy-new) |

For a Feb 1–9 knowledge cutoff, the old plan has explicitly expired but the
new one is not yet known. The correct behavior is to abstain, not guess.

## Try it

[Walk through the scenario in your browser](https://akashsinghpanwar.github.io/asof-guard/memory.html); no account or model required.

From the repository root:

```sh
python -m examples.agent_memory.replay
```

Or download [replay.py](replay.py) and install the published release in a clean
Python 3.10+ environment. No Git checkout or API key required:

```sh
python -m pip install 'https://github.com/Akashsinghpanwar/asof-guard/releases/download/v0.5.0/asof_guard-0.5.0-py3-none-any.whl#sha256=a1f80af54c971c3a29c0f5610c992973d752d7679d8aa4d8abfbf189e7b5b4f6'
python replay.py
```

Eight explicitly specified historical cases include the expiry, late update,
and correction boundaries. The script compares five ways of reading the same
event journal against an independently authored trusted manifest:

| Retrieval mode | Value correct | Exact evidence | Citations found in input | Strict passed |
| --- | ---: | ---: | ---: | ---: |
| Both dates | 8/8 | 8/8 | 8/8 | 8/8 |
| Latest memory only | 4/8 | 2/8 | 8/8 | 2/8 |
| Effective date only | 6/8 | 4/8 | 8/8 | 4/8 |
| Both dates, but all already-known memories in context | 8/8 | 8/8 | 8/8 | 8/8 |
| Both dates, but full future memory leaked into context | 8/8 | 8/8 | 8/8 | 3/8 |

The final two rows have identical answers and citations to the first. In the
future-context row, five cases still leak uncited future memories into the serialized input. The strict
knowledge gate rejects these even though ordinary checks pass.

## Adapt it to your project

- Keep a trusted revision ledger including when each event became available
  to the application. An inferred event date is not a reliable recorded date.
- Preserve a unique ID for each immutable revision; record actual expiry
  and supersession rather than overwriting the old record.
- Capture the complete IDs at the model-facing boundary independently of its
  answer; don't substitute IDs reconstructed from the final response.
- Check before/on expiry, before/on late arrival, and before/on correction.
  Compare the outputs using a custom query plan and strict context audit.

This is a small scripted fixture, not a benchmark of model accuracy, a
production memory implementation, an integration with a specific memory
service, or a privacy/access-control audit. The ledger and context capture
must be independently trustworthy. The contract has calendar-day resolution,
not sub-day ordering.

## Known but obsolete memories (development)

The live memory walkthrough now lets you select "Correct citation + old memories" and toggle the optional obsolete-revision check (8/8 to 1/8).

What if your AI receives only memories that were already recorded by the
cutoff, but also gets obsolete memories for the same question? The ordinary
answer, citation and global knowledge-cutoff checks all pass on this new
counterfactual. Applications that promise *only eligible versions of the
queried fact* can opt in to a stricter gate.

From the current development checkout:

```sh
python -m examples.agent_memory.known_history --write /tmp/asof-memory-known
python -m asof_guard context-suite /tmp/asof-memory-known/corpus.json \
  /tmp/asof-memory-known/stale.json /tmp/asof-memory-known/stale-context.json \
  --plan /tmp/asof-memory-known/plan.json --require-known-context
# Exit 0; 8/8 passes.
python -m asof_guard context-suite /tmp/asof-memory-known/corpus.json \
  /tmp/asof-memory-known/stale.json /tmp/asof-memory-known/stale-context.json \
  --plan /tmp/asof-memory-known/plan.json --require-eligible-fact-context
# Exit 1; 1/8 passes despite 8/8 correct answers and citations.
```

| Context supplied | Ordinary evidence | Known-by-cutoff | Same-fact eligibility + known-by-cutoff |
| --- | ---: | ---: | ---: |
| Only eligible target-fact memory + known other-fact background | 8/8 | 8/8 | 8/8 |
| All already-known memories for that fact + the same background | 8/8 | 8/8 | 1/8 |

No future IDs were added in the second row. The additional seven failures
are obsolete or not-effective target-fact revisions. This is a scripted
scenario, not a measured rate of real AI errors. Historical context may be
legitimate, so enable the optional policy only where appropriate.

To check the existing frozen refund policy and PEP 719 archive with the
same independent counterfactual:

```sh
python -m examples.agent_memory.known_history --archives
```

| Fixture (all already-known same-fact versions supplied) | Known-by-cutoff passes | Stronger same-fact passes |
| --- | ---: | ---: |
| Synthetic refund policy | 36/36 | 16/36 |
| Frozen PEP 719 archive | 132/132 | 24/132 |

All 168 ordinary value and exact-citation checks pass. This deliberately
includes earlier editions after supersession or before their effective
scope. These counts demonstrate the optional policy on curated fixtures,
not a measured failure rate of actual RAG systems.
