# Test AI answers against published Git history, not every commit

A coding agent searching a repository can accidentally answer from an
unmerged branch or a commit that was created before a rule was published.
The number or rule can be unchanged and still have the wrong evidence.
A Git commit's timestamp and ancestry do not establish when a document was
published or when a particular user was allowed to read it.

This standalone example creates a **disposable local Git repository** with
three synthetic policy revisions. It does not scan your repository, fetch
remote branches, send data to a model or implement authorization.

| Event | Commit day | Published day | Refund window |
|---|---|---|---:|
| Original | Jan 10 | Jan 10 | 30 days |
| Unmerged draft | Jan 20 | Never | 30 days |
| Corrected main revision | Jan 25 | Feb 10 | 30 days |

The reference contains independently specified publication intervals.
The three retrieval paths read actual Git blobs; the deliberately unsafe
path searches all refs by commit day. The safe path uses a synthetic
publication ledger and verifies ancestry. A third path emits correct
answers but serializes all revisions in its model-facing context.

From a checkout containing this example, run offline with Git 2.28+ and
the released AsOf Guard v0.5.0 (or the development SDK).

```sh
python -m examples.git_history.replay
```

| Scripted replay | Value correct | Answer/evidence correct | Strict context checks |
|---|---:|---:|---:|
| Published ledger | 6/6 | 6/6 | 6/6 |
| All refs by date | 6/6 | 3/6 | 3/6 |
| Correct citation but globally leaked context | 6/6 | 6/6 | 0/6 |

On Jan 20 the unmerged draft ID is unknown to the authorized reference;
on Jan 25 and Feb 9 the correction is not yet published despite its
earlier Git timestamp. The strict context gate catches both kinds of
leakage even when the emitted citation is correct.

A real project needs independently recorded approval/publication events,
authorization scoped to the requesting principal, immutable source IDs
that identify the actual fact/revision, and capture from the actual
model-facing prompt. The example assumes a single fact per synthetic
commit and stable main ancestry; it does not evaluate access control,
revocation, rebases, merge semantics or model accuracy. Never use the
global-search baseline on private project data.
