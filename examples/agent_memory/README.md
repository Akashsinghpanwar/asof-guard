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
and correction boundaries. The script compares four ways of reading the same
event journal against an independently authored trusted manifest:

| Retrieval mode | Value correct | Exact evidence | Citations found in input | Strict passed |
| --- | ---: | ---: | ---: | ---: |
| Both dates | 8/8 | 8/8 | 8/8 | 8/8 |
| Latest memory only | 4/8 | 2/8 | 8/8 | 2/8 |
| Effective date only | 6/8 | 4/8 | 8/8 | 4/8 |
| Both dates, but full future memory leaked into context | 8/8 | 8/8 | 8/8 | 3/8 |

The final row has identical answers and citations to the first. Five cases
still leak uncited future memories into the serialized input. The strict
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
