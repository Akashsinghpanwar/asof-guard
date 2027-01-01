"""CLI: build a fixture matrix or grade observed structured responses."""
import argparse
import json
from pathlib import Path
import sys
from .core import Corpus, ContractError, Query, grade
from .csv_import import import_csv
from .batch import assemble_batch, pending_batch_queries, assemble_context_batch
from .openai_batch import openai_batch_plan, assemble_openai_batch
from .snapshots import import_snapshots
from .context import grade_context_suite
from .audit import audit_corpus
from .plan import make_query_plan
from .delta import plan_changes
from .history import audit_history
from .repeat import grade_repeated_suites, grade_repeated_context_suites
from .explain import explain_response, render_explanation
from .demo import demo_report, render_demo, context_demo_report, render_context_demo, knowledge_demo_report, render_knowledge_demo
from .suite import grade_suite
from .schema import response_schema
from .compare import compare_suites, compare_context_suites
from .report import junit_xml, markdown_summary, comparison_junit_xml, comparison_markdown_summary, context_junit_xml, context_markdown_summary, context_comparison_junit_xml, context_comparison_markdown_summary, repeated_markdown_summary, repeated_context_markdown_summary


def load(path):
    def unique(pairs):
        output = {}
        for key, val in pairs:
            if key in output:
                raise ContractError(f"duplicate JSON key: {key}")
            output[key] = val
        return output
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)
    except RecursionError:
        # An over-nested model output is invalid input, not a scored failure.
        # Avoid a traceback (and accidental payload disclosure) in CI logs.
        raise ContractError("JSON nesting exceeds the decoder limit") from None


def _write_stdout(text, *, end="\n"):
    """CLI documents are UTF-8, independent of the host's text encoding."""
    output = text + end
    stream = getattr(sys.stdout, "buffer", None)
    if stream is not None:
        stream.write(output.encode("utf-8"))
    else:
        # Support an embedding program's text-only stdout (e.g. StringIO).
        sys.stdout.write(output)


def emit(data):
    _write_stdout(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))


def main(argv=None):
    p = argparse.ArgumentParser(prog="asof-guard")
    subs = p.add_subparsers(dest="command", required=True)
    demo = subs.add_parser("demo", help="run the bundled offline citation failure demonstration")
    demo.add_argument("--format", choices=("text", "json"), default="text")
    demo_modes = demo.add_mutually_exclusive_group()
    demo_modes.add_argument("--context", action="store_true", help="hold scripted answers fixed and check visible citation IDs")
    demo_modes.add_argument("--knowledge", action="store_true", help="hold citations fixed and expose uncited future evidence")
    subs.add_parser("response-schema", help="export the strict structured generation JSON Schema")
    csv_import = subs.add_parser("import-csv", help="convert a trusted typed CSV evidence manifest to JSON")
    csv_import.add_argument("csv")
    snapshots = subs.add_parser("import-snapshots", help="derive knowledge intervals from full dated snapshots")
    snapshots.add_argument("snapshots")
    cases = subs.add_parser("cases", help="generate boundary regression cases")
    cases.add_argument("corpus")
    cases.add_argument("--limit", type=int, default=10000)
    cases.add_argument("--queries-only", action="store_true", help="omit gold decisions from candidate inputs")
    plan = subs.add_parser("plan", help="create a query-only plan from explicit application queries")
    plan.add_argument("corpus")
    plan.add_argument("queries")
    plan.add_argument("--limit", type=int, default=10000)
    delta = subs.add_parser("delta-plan", help="plan targeted regression tests for changed evidence manifests")
    delta.add_argument("corpus", metavar="previous_corpus")
    delta.add_argument("current_corpus")
    delta.add_argument("--limit", type=int, default=10000)
    delta.add_argument("--plan-only", action="store_true", help="emit just the current-bound query plan, or null if unchanged")
    history = subs.add_parser("audit-history", help="detect reference decisions rewritten before a frozen cutoff")
    history.add_argument("corpus", metavar="previous_corpus")
    history.add_argument("current_corpus")
    history.add_argument("--known-through", required=True, metavar="YYYY-MM-DD")
    history.add_argument("--limit", type=int, default=10000)
    audit = subs.add_parser("audit", help="preflight a trusted corpus for boundary scope and ambiguity")
    audit.add_argument("corpus")
    audit.add_argument("--limit", type=int, default=10000)
    audit.add_argument("--require-unambiguous", action="store_true",
                       help="exit 1 if any boundary query has multiple eligible revisions")
    assemble = subs.add_parser("assemble", help="join external JSONL responses to trusted boundary queries")
    assemble.add_argument("corpus")
    assemble.add_argument("responses")
    assemble.add_argument("--limit", type=int, default=10000)
    assemble.add_argument("--plan", help="use an explicit trusted query plan instead of generated boundaries")
    assemble.add_argument("--capture-id", help="require matching acquisition-time capture ID on every response row")
    assemble_context = subs.add_parser("assemble-context", help="join independently tagged JSONL context IDs")
    assemble_context.add_argument("corpus")
    assemble_context.add_argument("contexts")
    assemble_context.add_argument("--capture-id", required=True)
    assemble_context.add_argument("--limit", type=int, default=10000)
    assemble_context.add_argument("--plan")
    pending = subs.add_parser("pending", help="export missing query IDs from a partial JSONL run")
    pending.add_argument("corpus")
    pending.add_argument("responses")
    pending.add_argument("--limit", type=int, default=10000)
    pending.add_argument("--plan", help="use the original trusted query plan")
    pending.add_argument("--capture-id", help="require the original acquisition-time capture ID on every row")
    batch_plan = subs.add_parser("openai-batch-plan", help="export query-only OpenAI batch IDs")
    batch_plan.add_argument("corpus")
    batch_plan.add_argument("--run-id", required=True)
    batch_plan.add_argument("--endpoint", choices=("responses", "chat-completions"), default="responses")
    batch_plan.add_argument("--limit", type=int, default=10000)
    batch_plan.add_argument("--plan")
    batch_plan.add_argument("--capture-id", help="bind custom IDs to a new acquisition-time capture ID")
    batch_import = subs.add_parser("openai-batch-import", help="join downloaded OpenAI batch results")
    batch_import.add_argument("corpus")
    batch_import.add_argument("responses")
    batch_import.add_argument("--run-id", required=True)
    batch_import.add_argument("--endpoint", choices=("responses", "chat-completions"), default="responses")
    batch_import.add_argument("--limit", type=int, default=10000)
    batch_import.add_argument("--plan")
    batch_import.add_argument("--capture-id", help="require the original acquisition-time capture ID")
    check = subs.add_parser("check", help="grade a single observed response")
    check.add_argument("corpus")
    check.add_argument("query")
    check.add_argument("response")
    explain = subs.add_parser("explain", help="show eligibility and version intervals for each emitted citation")
    explain.add_argument("corpus")
    explain.add_argument("query")
    explain.add_argument("response")
    explain.add_argument("--format", choices=("text", "json"), default="text")
    suite = subs.add_parser("suite", help="grade a frozen list of observed cases")
    suite.add_argument("corpus")
    suite.add_argument("observations")
    suite.add_argument("--require-complete", action="store_true", help="fail if generated boundary cases are missing or unexpected")
    suite.add_argument("--limit", type=int, default=10000, help="maximum generated cases in complete mode")
    suite.add_argument("--format", choices=("json", "junit", "markdown"), default="json",
                       help="JSON diagnostics, JUnit XML, or Markdown summary")
    suite.add_argument("--plan", help="enforce exact coverage of an explicit trusted query plan")
    context_suite = subs.add_parser("context-suite", help="grade complete answers and independently captured model context IDs")
    context_suite.add_argument("corpus")
    context_suite.add_argument("observations")
    context_suite.add_argument("contexts")
    context_suite.add_argument("--limit", type=int, default=10000)
    context_suite.add_argument("--plan")
    context_suite.add_argument("--require-capture-id", action="store_true",
                                 help="require matching opaque capture IDs in each pair")
    context_suite.add_argument("--require-known-context", action="store_true",
                               help="reject unknown or not-yet-known IDs anywhere in captured context")
    context_suite.add_argument("--require-eligible-fact-context", action="store_true",
                               help="also reject ineligible revisions for the queried fact; implies known context")
    context_suite.add_argument("--format", choices=("json", "junit", "markdown"), default="json")
    repeated = subs.add_parser("repeat-suite", help="gate independently captured repeated runs on exact coverage")
    repeated.add_argument("corpus")
    repeated.add_argument("observations", nargs="*")
    repeated.add_argument("--trials", type=int, required=True, help="exact expected number of trial captures")
    repeated.add_argument("--limit", type=int, default=10000)
    repeated.add_argument("--max-observations", type=int, default=100000)
    repeated.add_argument("--plan", help="use an explicit trusted query plan")
    repeated.add_argument("--require-capture-id", action="store_true",
                          help="require distinct acquisition-time IDs on all trial files")
    repeated.add_argument("--format", choices=("json", "markdown"), default="json",
                          help="aggregate-only Markdown for CI review")
    repeated_context = subs.add_parser("repeat-context", help="gate repeated independent answer/context captures")
    repeated_context.add_argument("corpus")
    repeated_context.add_argument("pairs", nargs="*", help="alternating observation and context JSON files")
    repeated_context.add_argument("--trials", type=int, required=True, help="exact expected number of capture pairs")
    repeated_context.add_argument("--limit", type=int, default=10000)
    repeated_context.add_argument("--max-rows", type=int, default=200000, help="aggregate observation and context row limit")
    repeated_context.add_argument("--plan", help="use the same explicit trusted query plan")
    repeated_context.add_argument("--require-known-context", action="store_true")
    repeated_context.add_argument("--require-eligible-fact-context", action="store_true",
                                  help="also reject ineligible revisions for the queried fact; implies known context")
    repeated_context.add_argument("--format", choices=("json", "markdown"), default="json",
                                  help="aggregate-only Markdown for CI review")
    compare = subs.add_parser("compare", help="compare two complete captured suites for new regressions")
    compare.add_argument("corpus")
    compare.add_argument("baseline")
    compare.add_argument("candidate")
    compare.add_argument("--limit", type=int, default=10000)
    compare.add_argument("--plan", help="compare against the same explicit trusted query plan")
    compare.add_argument("--format", choices=("json", "junit", "markdown"), default="json", help="report incremental regression checks")
    context_compare = subs.add_parser("compare-context", help="gate new value, evidence and context membership regressions")
    for name in ("corpus", "baseline", "baseline_contexts", "candidate", "candidate_contexts"):
        context_compare.add_argument(name)
    context_compare.add_argument("--limit", type=int, default=10000)
    context_compare.add_argument("--plan")
    context_compare.add_argument("--require-capture-id", action="store_true",
                                 help="require matching opaque capture IDs in each pair")
    context_compare.add_argument("--require-known-context", action="store_true",
                                 help="gate new unknown or future evidence in captured context")
    context_compare.add_argument("--require-eligible-fact-context", action="store_true",
                                 help="gate new ineligible same-fact context; implies known context")
    context_compare.add_argument("--format", choices=("json", "junit", "markdown"), default="json")
    args = p.parse_args(argv)
    try:
        if args.command == "demo":
            if args.knowledge:
                report = knowledge_demo_report()
                if args.format == "json":
                    emit(report)
                else:
                    _write_stdout(render_knowledge_demo(report))
                return 0 if report["demonstrated"] else 1
            if args.context:
                report = context_demo_report()
                if args.format == "json":
                    emit(report)
                else:
                    _write_stdout(render_context_demo(report))
                return 0 if report["demonstrated"] else 1
            report = demo_report()
            if args.format == "json":
                emit(report)
            else:
                _write_stdout(render_demo(report))
            # The demonstration intentionally includes a failing baseline.
            # Zero means the corrected replay completed with full coverage.
            fixed = report["boundary_replay"]["as_of"]
            return 0 if fixed["coverage_complete"] and fixed["passed"] == fixed["total"] else 1
        if args.command == "response-schema":
            emit(response_schema())
            return 0
        if args.command == "import-csv":
            with Path(args.csv).open(encoding="utf-8-sig", newline="") as stream:
                corpus = import_csv(stream)
            emit([r.as_dict() for r in corpus.records])
            return 0
        if args.command == "import-snapshots":
            emit([r.as_dict() for r in import_snapshots(load(args.snapshots)).records])
            return 0
        corpus = Corpus.from_json(load(args.corpus))
        if args.command == "plan":
            emit(make_query_plan(corpus, load(args.queries), limit=args.limit))
            return 0
        if args.command == "delta-plan":
            report = plan_changes(corpus, Corpus.from_json(load(args.current_corpus)), limit=args.limit)
            emit(report["query_plan"] if args.plan_only else report)
            return 0
        if args.command == "audit-history":
            report = audit_history(corpus, Corpus.from_json(load(args.current_corpus)),
                                   known_through=args.known_through, limit=args.limit)
            emit(report)
            return 0 if report["history_preserved"] else 1
        query_plan = None
        if getattr(args, "plan", None) is not None:
            query_plan = load(args.plan)
            if not isinstance(query_plan, dict):
                raise ContractError("expected a query plan object")
        if args.command == "audit":
            report = audit_corpus(corpus, limit=args.limit)
            emit(report)
            return 1 if args.require_unambiguous and not report["unambiguous"] else 0
        if args.command == "cases":
            rows = corpus.query_cases(limit=args.limit) if args.queries_only else corpus.cases(limit=args.limit)
            emit({"corpus_sha256": corpus.sha256, "cases": rows})
            return 0
        if args.command in ("assemble", "pending"):
            with Path(args.responses).open(encoding="utf-8") as stream:
                operation = assemble_batch if args.command == "assemble" else pending_batch_queries
                emit(operation(corpus, stream, limit=args.limit, query_plan=query_plan, capture_id=args.capture_id))
            return 0
        if args.command == "assemble-context":
            with Path(args.contexts).open(encoding="utf-8") as stream:
                emit(assemble_context_batch(corpus, stream, capture_id=args.capture_id,
                                            limit=args.limit, query_plan=query_plan))
            return 0
        if args.command == "openai-batch-plan":
            emit(openai_batch_plan(corpus, run_id=args.run_id, limit=args.limit, query_plan=query_plan, capture_id=args.capture_id, endpoint=args.endpoint))
            return 0
        if args.command == "openai-batch-import":
            with Path(args.responses).open(encoding="utf-8") as stream:
                emit(assemble_openai_batch(corpus, stream, run_id=args.run_id, limit=args.limit, query_plan=query_plan, capture_id=args.capture_id, endpoint=args.endpoint))
            return 0
        if args.command == "check":
            result = grade(corpus, Query.from_dict(load(args.query)), load(args.response))
            emit(result)
            return 0 if result["passed"] else 1
        if args.command == "explain":
            report = explain_response(corpus, Query.from_dict(load(args.query)), load(args.response))
            if args.format == "json":
                emit(report)
            else:
                _write_stdout(render_explanation(report))
            return 0 if report["grade"]["passed"] else 1
        if args.command == "context-suite":
            report = grade_context_suite(corpus, load(args.observations), load(args.contexts), limit=args.limit, query_plan=query_plan,
                                         require_known_context=args.require_known_context,
                                         require_eligible_fact_context=args.require_eligible_fact_context,
                                         require_capture_id=args.require_capture_id)
            if args.format == "junit":
                _write_stdout(context_junit_xml(report))
            elif args.format == "markdown":
                _write_stdout(context_markdown_summary(report), end="")
            else:
                emit(report)
            return 0 if report["all_passed"] else 1
        if args.command == "repeat-suite":
            report = grade_repeated_suites(corpus, [load(path) for path in args.observations],
                                           expected_trials=args.trials, limit=args.limit,
                                           max_observations=args.max_observations, query_plan=query_plan,
                                           require_capture_id=args.require_capture_id)
            if args.format == "markdown":
                _write_stdout(repeated_markdown_summary(report), end="")
            else:
                emit(report)
            return 0 if report["all_passed"] else 1
        if args.command == "repeat-context":
            if len(args.pairs) % 2:
                raise ContractError("repeat-context requires alternating observation and context files")
            pairs = [(load(args.pairs[i]), load(args.pairs[i+1])) for i in range(0, len(args.pairs), 2)]
            report = grade_repeated_context_suites(corpus, pairs, expected_trials=args.trials,
                                                  limit=args.limit, max_rows=args.max_rows,
                                                  query_plan=query_plan,
                                                  require_known_context=args.require_known_context,
                                                  require_eligible_fact_context=args.require_eligible_fact_context)
            if args.format == "markdown":
                _write_stdout(repeated_context_markdown_summary(report), end="")
            else:
                emit(report)
            return 0 if report["all_passed"] else 1
        if args.command == "compare-context":
            report = compare_context_suites(corpus, load(args.baseline), load(args.baseline_contexts),
                                            load(args.candidate), load(args.candidate_contexts),
                                            limit=args.limit, query_plan=query_plan,
                                            require_known_context=args.require_known_context,
                                            require_eligible_fact_context=args.require_eligible_fact_context,
                                            require_capture_id=args.require_capture_id)
            if args.format == "junit":
                _write_stdout(context_comparison_junit_xml(report))
            elif args.format == "markdown":
                _write_stdout(context_comparison_markdown_summary(report), end="")
            else:
                emit(report)
            return 0 if report["no_regressions"] else 1
        if args.command == "compare":
            report = compare_suites(corpus, load(args.baseline), load(args.candidate),
                                    limit=args.limit, query_plan=query_plan)
            if args.format == "junit":
                _write_stdout(comparison_junit_xml(report))
            elif args.format == "markdown":
                _write_stdout(comparison_markdown_summary(report), end="")
            else:
                emit(report)
            return 0 if report["no_regressions"] else 1
        report = grade_suite(corpus, load(args.observations), require_complete=args.require_complete,
                             limit=args.limit, query_plan=query_plan)
        if args.format == "junit":
            _write_stdout(junit_xml(report))
        elif args.format == "markdown":
            _write_stdout(markdown_summary(report), end="")
        else:
            emit(report)
        complete = report.get("coverage", {}).get("complete", True)
        return 0 if complete and all(x["passed"] for x in report["results"]) else 1
    except (ContractError, OSError, ValueError, UnicodeError) as exc:
        print(f"asof-guard: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
