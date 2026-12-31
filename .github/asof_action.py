"""Isolated runner for the GitHub composite action; no package installation."""
from pathlib import Path
import os
import sys

# -I removes the caller's working directory from module search paths.
# Explicitly load our own code, not a possibly shadowing caller package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asof_guard import Corpus, ContractError, grade_suite, junit_xml, compare_suites, comparison_junit_xml, comparison_markdown_summary, grade_context_suite, context_junit_xml, markdown_summary, context_markdown_summary, compare_context_suites, context_comparison_junit_xml, context_comparison_markdown_summary
from asof_guard.cli import load


def workspace_path(root, name, *, existing):
    value = os.environ[name]
    if not value or "\n" in value or "\r" in value:
        raise ContractError("invalid workspace path")
    path = root / value
    # Resolve symlinks to keep inputs and reports inside the caller workspace.
    if existing:
        resolved = path.resolve(strict=True)
        if not resolved.is_file():
            raise ContractError("expected a file")
    else:
        resolved = path.parent.resolve(strict=True) / path.name
        if resolved.exists() or resolved.is_symlink():
            raise ContractError("report already exists; choose a new path")
    if not resolved.is_relative_to(root):
        raise ContractError("path outside workspace")
    return resolved


def main():
    try:
        root = Path(os.environ["GITHUB_WORKSPACE"]).resolve(strict=True)
        corpus_path = workspace_path(root, "ASOF_CORPUS", existing=True)
        obs_path = workspace_path(root, "ASOF_OBSERVATIONS", existing=True)
        report_path = workspace_path(root, "ASOF_REPORT", existing=False)
        markdown_path = None
        if os.environ.get("ASOF_MARKDOWN_REPORT", ""):
            markdown_path = workspace_path(root, "ASOF_MARKDOWN_REPORT", existing=False)
            if markdown_path == report_path:
                raise ContractError("JUnit and Markdown paths must be distinct")
        limit = int(os.environ["ASOF_LIMIT"])
        query_plan = None
        if os.environ.get("ASOF_QUERY_PLAN", ""):
            query_plan = load(workspace_path(root, "ASOF_QUERY_PLAN", existing=True))
            if not isinstance(query_plan, dict):
                raise ContractError("expected a query plan object")
        corpus = Corpus.from_json(load(corpus_path))
        observations = load(obs_path)
        incremental = bool(os.environ.get("ASOF_BASELINE", ""))
        context_gate = bool(os.environ.get("ASOF_CONTEXTS", ""))
        paired = bool(os.environ.get("ASOF_BASELINE_CONTEXTS", ""))
        knowledge_input = os.environ.get("ASOF_REQUIRE_KNOWN_CONTEXT", "false")
        if knowledge_input not in ("true", "false"):
            raise ContractError("require-known-context must be true or false")
        knowledge = knowledge_input == "true"
        eligible_input = os.environ.get("ASOF_REQUIRE_ELIGIBLE_FACT_CONTEXT", "false")
        if eligible_input not in ("true", "false"):
            raise ContractError("require-eligible-fact-context must be true or false")
        eligible = eligible_input == "true"
        binding_input = os.environ.get("ASOF_REQUIRE_CAPTURE_ID", "false")
        if binding_input not in ("true", "false"):
            raise ContractError("require-capture-id must be true or false")
        binding = binding_input == "true"
        if (knowledge or eligible or binding) and not context_gate:
            raise ContractError("strict context policies require contexts")
        # Never silently downgrade a partial paired configuration to another gate.
        if paired != (incremental and context_gate):
            raise ContractError("paired context comparison requires baseline, contexts and baseline-contexts")
        if paired:
            baseline = load(workspace_path(root, "ASOF_BASELINE", existing=True))
            old_contexts = load(workspace_path(root, "ASOF_BASELINE_CONTEXTS", existing=True))
            contexts = load(workspace_path(root, "ASOF_CONTEXTS", existing=True))
            report = compare_context_suites(corpus, baseline, old_contexts, observations, contexts,
                                            limit=limit, query_plan=query_plan, require_known_context=knowledge, require_eligible_fact_context=eligible,
                                            require_capture_id=binding)
            xml = context_comparison_junit_xml(report)
        elif context_gate:
            contexts = load(workspace_path(root, "ASOF_CONTEXTS", existing=True))
            report = grade_context_suite(corpus, observations, contexts, limit=limit, query_plan=query_plan,
                                         require_known_context=knowledge, require_eligible_fact_context=eligible,
                                            require_capture_id=binding)
            xml = context_junit_xml(report)
        elif incremental:
            baseline = load(workspace_path(root, "ASOF_BASELINE", existing=True))
            report = compare_suites(corpus, baseline, observations, limit=limit, query_plan=query_plan)
            xml = comparison_junit_xml(report)
        else:
            report = grade_suite(corpus, observations, require_complete=True, limit=limit, query_plan=query_plan)
            xml = junit_xml(report)
        markdown = None
        if markdown_path is not None:
            # Both formats describe exactly the same graded result. A failed
            # coverage gate still writes both reports; invalid input writes neither.
            markdown = (context_comparison_markdown_summary(report) if paired
                        else context_markdown_summary(report) if context_gate
                        else comparison_markdown_summary(report) if incremental
                        else markdown_summary(report))
        # Never overwrite an existing file, even if a file appears after preflight.
        with report_path.open("x", encoding="utf-8") as stream:
            stream.write(xml + "\n")
        if markdown_path is not None:
            with markdown_path.open("x", encoding="utf-8") as stream:
                stream.write(markdown)
        if knowledge or eligible:
            print("AsOf Guard: strict context knowledge gate enabled.")
        if eligible:
            print("AsOf Guard: same-fact context eligibility gate enabled.")
        if paired:
            old, new = report["baseline"]["summary"], report["candidate"]["summary"]
            print(f"AsOf Guard: paired context gate; baseline {old['passed']}/{old['total']} combined passes; "
                  f"candidate {new['passed']}/{new['total']} combined passes. "
                  f"Complete comparison: {report['comparable']}. "
                  f"No new value, evidence or context regressions: {report['no_regressions']}.")
            return 0 if report["no_regressions"] else 1
        if context_gate:
            summary, coverage = report["summary"], report["context_coverage"]
            print(f"AsOf Guard: context gate; {summary['base_passed']}/{summary['total']} ordinary passes; "
                  f"{summary['passed']}/{summary['total']} context + evidence passes; "
                  f"{coverage['covered']}/{coverage['expected']} context cases covered. "
                  f"Complete observations and contexts: "
                  f"{report['observation_coverage']['complete'] and coverage['complete']}.")
            return 0 if report["all_passed"] else 1
        if incremental:
            old, new = report["baseline"]["summary"], report["candidate"]["summary"]
            print(f"AsOf Guard: incremental gate; baseline {old['passed']}/{old['total']} full passes; "
                  f"candidate {new['passed']}/{new['total']} full passes. "
                  f"Complete comparison: {report['comparable']}. "
                  f"No new value or evidence regressions: {report['no_regressions']}.")
            return 0 if report["no_regressions"] else 1
        summary, coverage = report["summary"], report["coverage"]
        scope = "explicit plan" if query_plan is not None else "boundary"
        print(f"AsOf Guard: {summary['passed']}/{summary['total']} observations passed; "
              f"{coverage['covered']}/{coverage['expected']} {scope} cases covered.")
        return 0 if coverage["complete"] and summary["passed"] == summary["total"] else 1
    except (KeyError, OSError, ValueError, RuntimeError) as exc:
        # Do not leak raw parse snippets, payloads, or untrusted workflow commands.
        print("AsOf Guard: invalid input, file, limit, or report path.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
