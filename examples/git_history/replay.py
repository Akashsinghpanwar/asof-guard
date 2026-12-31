"""Controlled Git-backed evidence replay; no remote repository or model calls."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import uuid

from asof_guard import Corpus, capture_context_suite, grade_context_suite, make_query_plan


def git(root, *args, date=None):
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    if date:
        env.update(GIT_AUTHOR_DATE=date + "T12:00:00Z",
                   GIT_COMMITTER_DATE=date + "T12:00:00Z")
    return subprocess.check_output(
        ["git", "-C", str(root), "-c", "user.name=Fixture",
         "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
         *args], env=env, text=True, stderr=subprocess.PIPE).strip()


def commit(root, marker, date):
    # All versions intentionally have the same value. A new revision is
    # still distinct evidence, even when the value is unchanged.
    (root / "policy.json").write_text(json.dumps({"refund_days": 30, "revision": marker}),
                                     encoding="utf-8")
    git(root, "add", "policy.json")
    git(root, "commit", "-m", marker, date=date)
    return git(root, "rev-parse", "HEAD")


def setup(root):
    git(root, "init", "-b", "main")
    old = commit(root, "published original", "2026-01-10")
    git(root, "checkout", "-b", "unpublished-draft")
    draft = commit(root, "unmerged draft", "2026-01-20")
    git(root, "checkout", "main")
    new = commit(root, "published correction", "2026-01-25")
    # Independent synthetic publication ledger: the new commit exists on
    # Jan 25 but is not published/authorized until Feb 10. Git time alone
    # does not encode authorization or first public availability.
    return old, draft, new


def card(root, sha):
    return {"source_id": sha,
            "value": json.loads(git(root, "show", sha + ":policy.json"))["refund_days"]}


def replay(root):
    old, draft, new = setup(root)
    # Oracle is authored from the scenario, not the retrieval output.
    corpus = Corpus.from_json([
        dict(source_id=old, fact="refund_days", value=30,
             effective_from="2026-01-01", known_from="2026-01-10", known_to="2026-02-10"),
        dict(source_id=new, fact="refund_days", value=30,
             effective_from="2026-01-01", known_from="2026-02-10"),
    ])
    # Candidate application receives a publication event log, distinct
    # from oracle intervals. Even the eligible head's ancestors should
    # not automatically be used as current evidence.
    published = [("2026-01-10", old), ("2026-02-10", new)]
    queries = [dict(fact="refund_days", effective_on="2026-01-01", known_on=day)
               for day in ("2026-01-09", "2026-01-10", "2026-01-20",
                           "2026-01-25", "2026-02-09", "2026-02-10")]
    plan = make_query_plan(corpus, queries)
    all_revisions = [line.split("|") for line in
                     git(root, "log", "--all", "--format=%cs|%H").splitlines()]
    assert set(sha for _, sha in all_revisions) == {old, draft, new}

    def respond(query, mode):
        cutoff = query["known_on"]
        if mode == "all-ref-dates":
            eligible = [sha for day, sha in sorted(all_revisions) if day <= cutoff]
        else:
            eligible = [sha for day, sha in published if day <= cutoff]
        chosen = eligible[-1] if eligible else None
        if chosen:
            # Check ancestry for the approved ledger, as an additional
            # integrity check, not a substitute for publication time.
            if mode != "all-ref-dates":
                git(root, "merge-base", "--is-ancestor", chosen, "main")
            selected = card(root, chosen)
            response = dict(status="answer", value=selected["value"], source_ids=[chosen])
            cards = [selected]
        else:
            response = dict(status="abstain", source_ids=[])
            cards = []
        if mode == "leaked-global-context":
            cards.extend(card(root, sha) for _, sha in all_revisions if sha != chosen)
        # Actual serialized input boundary of the scripted replay, not
        # inferred from citations. No claim about an LLM's behavior.
        rendered = json.dumps(cards)
        return dict(response=response,
                    context_source_ids=[c["source_id"] for c in json.loads(rendered)])

    result = {}
    for mode in ("published", "all-ref-dates", "leaked-global-context"):
        obs, ctx = capture_context_suite(corpus, lambda q: respond(q, mode),
                                         query_plan=plan, capture_id=uuid.uuid4().hex)
        report = grade_context_suite(corpus, obs, ctx, query_plan=plan,
                                     require_known_context=True, require_capture_id=True)
        result[mode] = {"summary": report["summary"],
                        "cases": [{"cutoff": row["query"]["known_on"],
                                   "issues": row["issues"]} for row in report["results"]]}
    return result


def main():
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(replay(Path(tmp)), indent=2))


if __name__ == "__main__":
    main()
