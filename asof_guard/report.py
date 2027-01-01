"""Serialize graded suite results as JUnit XML or aggregate Markdown."""
from __future__ import annotations

from collections import Counter
from typing import Any
from xml.etree import ElementTree as ET


def junit_xml(report: dict[str, Any]) -> str:
    """Render a report returned by grade_suite (not arbitrary external JSON).

    Every failed observation and missing/unexpected coverage case becomes a
    failing testcase, so CI dashboards cannot mistake incomplete runs for green.
    Raw answers, values, fact names and source IDs are deliberately omitted.
    """
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite", name="asof-guard")
    properties = ET.SubElement(suite, "properties")
    ET.SubElement(properties, "property", name="corpus_sha256", value=report["corpus_sha256"])
    coverage = report.get("coverage")
    if coverage is not None:
        for key in ("complete", "expected", "observed", "covered"):
            ET.SubElement(properties, "property", name="coverage." + key, value=str(coverage[key]).lower())

        if coverage.get("scope") == "query_plan":
            for key in ("scope", "plan_sha256"):
                ET.SubElement(properties, "property", name="coverage." + key, value=coverage[key])

    counts = Counter()
    tests = failures = 0
    for row in report["results"]:
        case_id = row["case_id"]
        counts[case_id] += 1
        # Include a trial index, even for singles, for stable and unique names.
        node = ET.SubElement(suite, "testcase", classname="asof_guard.observation",
                             name=f"{case_id}#{counts[case_id]}")
        tests += 1
        if not row["passed"]:
            failures += 1
            reasons = ", ".join(row["issues"]) or "REGRESSION_FAILED"
            failure = ET.SubElement(node, "failure", message=reasons, type="EvidenceRegression")
            failure.text = reasons

    if coverage is not None:
        for key, reason in (("missing_case_ids", "MISSING_OBSERVATION"),
                            ("unexpected_case_ids", "UNEXPECTED_OBSERVATION")):
            for case_id in coverage[key]:
                node = ET.SubElement(suite, "testcase", classname="asof_guard.coverage",
                                     name=f"{reason}:{case_id}")
                failure = ET.SubElement(node, "failure", message=reason, type="CoverageRegression")
                failure.text = reason
                failures += 1
                tests += 1

    for node in (root, suite):
        node.attrib.update(tests=str(tests), failures=str(failures), errors="0", skipped="0")
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode", xml_declaration=True)


def markdown_summary(report: dict[str, Any]) -> str:
    """Summarize a trusted grade_suite result for a CI job summary.

    Completeness is explicit; a subset pass is not an exhaustive pass.
    Include aggregate counts and fixed issue codes, not raw observations,
    fact names, source IDs, or query dates. Aggregates and the corpus digest
    may still be sensitive; review them before publishing.
    """
    summary = report["summary"]
    coverage = report.get("coverage")
    failed = summary["passed"] != summary["total"] or (
        coverage is not None and not coverage["complete"])
    status = "FAIL" if failed else ("PASS (observations only)" if coverage is None else "PASS")
    value_only = sum(row["value_ok"] and not row["evidence_ok"] for row in report["results"])
    lines = [
        "# AsOf Guard evidence regression",
        "",
        f"**Result: {status}**",
        "",
        f"Corpus SHA-256: `{report['corpus_sha256']}`",
        "",
        "| Observation metric | Count |",
        "| --- | ---: |",
        f"| Total | {summary['total']} |",
        f"| Full passes | {summary['passed']} |",
        f"| Correct values | {summary['value_correct']} |",
        f"| Correct evidence | {summary['evidence_correct']} |",
        f"| Correct value, incorrect evidence | {value_only} |",
        "",
        "## Explicit query-plan coverage" if coverage and coverage.get("scope") == "query_plan"
        else "## Boundary coverage",
        "",
    ]
    if coverage is None:
        lines.append("Not checked. Only the supplied observations were graded.")
    else:
        if coverage.get("scope") == "query_plan":
            lines.extend([f"Query plan SHA-256: `{coverage['plan_sha256']}`", ""])
        lines.extend([
            "| Coverage metric | Count |",
            "| --- | ---: |",
            f"| Expected | {coverage['expected']} |",
            f"| Observed unique cases | {coverage['observed']} |",
            f"| Covered | {coverage['covered']} |",
            f"| Missing | {len(coverage['missing_case_ids'])} |",
            f"| Unexpected | {len(coverage['unexpected_case_ids'])} |",
            "",
            f"Coverage: {'complete' if coverage['complete'] else 'incomplete'}.",
        ])
    issues = Counter(issue for row in report["results"] for issue in row["issues"])
    if issues:
        lines.extend(["", "## Observation issue counts", "",
                      "| Issue code | Count |", "| --- | ---: |"])
        lines.extend(f"| `{code}` | {count} |" for code, count in sorted(issues.items()))
        lines.extend(["", "An observation may have multiple issue codes."])
    return "\n".join(lines) + "\n"


def comparison_junit_xml(report: dict[str, Any]) -> str:
    """Render compare_suites results as an incremental, not absolute, CI gate.

    Counts are gate checks, not candidate observation pass counts. Record
    baseline and candidate absolute summaries as properties. No raw query,
    answer, source ID or value is emitted; hashes and aggregates remain
    potentially sensitive.
    """
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite", name="asof-guard-no-new-regressions")
    properties = ET.SubElement(suite, "properties")
    ET.SubElement(properties, "property", name="corpus_sha256", value=report["corpus_sha256"])
    ET.SubElement(properties, "property", name="gate", value="no_new_value_or_evidence_regressions")
    counts = {"tests": 0, "failures": 0}

    def check(name, reason=None):
        node = ET.SubElement(suite, "testcase", classname="asof_guard.incremental", name=name)
        counts["tests"] += 1
        if reason:
            failure = ET.SubElement(node, "failure", message=reason, type="IncrementalRegression")
            failure.text = reason
            counts["failures"] += 1

    for side in ("baseline", "candidate"):
        item = report[side]
        for key, value in item["summary"].items():
            ET.SubElement(properties, "property", name=f"{side}.{key}", value=str(value))
        cov = item["coverage"]
        for key in ("complete", "expected", "observed", "covered"):
            ET.SubElement(properties, "property", name=f"{side}.coverage.{key}", value=str(cov[key]).lower())
        if cov.get("scope") == "query_plan":
            ET.SubElement(properties, "property", name=f"{side}.plan_sha256", value=cov["plan_sha256"])
        for key, reason in (("missing_case_ids", "MISSING_OBSERVATION"),
                            ("unexpected_case_ids", "UNEXPECTED_OBSERVATION")):
            for case_id in cov[key]:
                check(f"{side}:{case_id}:{reason}", reason)

    if report["comparable"]:
        for row in report["changed_cases"]:
            regressions = [dimension.upper() + "_REGRESSION"
                           for dimension in ("value", "evidence") if row["changes"].get(dimension) == "regressed"]
            if regressions:
                check(row["case_id"], ", ".join(regressions))
        if report["no_regressions"]:
            check("no_new_value_or_evidence_regressions")
    else:
        check("comparison_requires_complete_coverage", "INCOMPLETE_COMPARISON")

    for node in (root, suite):
        node.attrib.update(tests=str(counts["tests"]), failures=str(counts["failures"]), errors="0", skipped="0")
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode", xml_declaration=True)


def context_junit_xml(report: dict[str, Any]) -> str:
    """Render the independent-context gate, including both coverage scopes.

    Gate checks include observed responses and separate missing/unexpected
    coverage rows, so XML failure totals need not equal failed response totals.
    Unknown context IDs are hashed rather than emitted as untrusted text.
    No raw source IDs, query data, answers or values are rendered.
    """
    from hashlib import sha256

    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite", name="asof-guard-context")
    properties = ET.SubElement(suite, "properties")

    def prop(name, value):
        ET.SubElement(properties, "property", name=name,
                      value=str(value).lower() if isinstance(value, bool) else str(value))

    prop("corpus_sha256", report["corpus_sha256"])
    prop("gate", "complete_evidence_and_context")
    prop("all_passed", report["all_passed"])
    if report.get("matched_capture_id"):
        prop("matched_capture_id", True)
    if report.get("require_known_context"):
        prop("require_known_context", True)
    if report.get("require_eligible_fact_context"):
        prop("require_eligible_fact_context", True)
    for key, value in report["summary"].items():
        prop("summary." + key, value)
    tests = failures = 0

    def check(name, classname, reason=None):
        nonlocal tests, failures
        node = ET.SubElement(suite, "testcase", classname=classname, name=name)
        tests += 1
        if reason:
            failure = ET.SubElement(node, "failure", message=reason, type="ContextRegression")
            failure.text = reason
            failures += 1

    for row in report["results"]:
        reasons = None if row["passed"] else ", ".join(row["issues"]) or "REGRESSION_FAILED"
        check(row["case_id"], "asof_guard.context_observation", reasons)

    for side, label in (("observation_coverage", "OBSERVATION"), ("context_coverage", "CONTEXT")):
        cov = report[side]
        for key in ("complete", "expected", "observed", "covered", "scope", "plan_sha256"):
            if key in cov:
                prop(side + "." + key, cov[key])
        for case_id in cov["missing_case_ids"]:
            reason = "MISSING_" + label
            check(reason + ":" + case_id, "asof_guard.context_coverage", reason)
        for case_id in cov["unexpected_case_ids"]:
            reason = "UNEXPECTED_" + label
            # A context capture can contain arbitrary identifiers. Hash all
            # unexpected IDs so neither raw text nor XML-invalid controls leak.
            digest = sha256(case_id.encode("utf-8")).hexdigest()
            check(reason + ":" + digest, "asof_guard.context_coverage", reason)

    for node in (root, suite):
        node.attrib.update(tests=str(tests), failures=str(failures), errors="0", skipped="0")
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode", xml_declaration=True)


def context_markdown_summary(report: dict[str, Any]) -> str:
    """Summarize a trusted grade_context_suite result for a human CI review.

    Render the absolute gate result, ordinary and context-aware counts,
    separate coverage scopes and aggregate fixed issue codes. Do not render
    raw answers, query dates, fact names, source IDs, or case IDs (including
    arbitrary unexpected IDs). Digests and aggregates may still be sensitive.
    """
    summary = report["summary"]
    observations = report["observation_coverage"]
    contexts = report["context_coverage"]
    rejected = sum(row["base_passed"] and not row["passed"]
                   for row in report["results"])
    status = "PASS" if report["all_passed"] else "FAIL"
    lines = [
        "# AsOf Guard evidence + context regression",
        "",
        f"**Result: {status}**",
        "",
        f"Corpus SHA-256: `{report['corpus_sha256']}`",
        "",
        "| Observation metric | Count |",
        "| --- | ---: |",
        f"| Observed responses | {summary['total']} |",
        f"| Ordinary value + evidence passes | {summary['base_passed']} |",
        f"| Correct values | {summary['value_correct']} |",
        f"| Correct evidence | {summary['evidence_correct']} |",
        f"| Context present and all cited IDs visible | {summary['citations_in_context']} |",
        f"| Combined passes | {summary['passed']} |",
        f"| Ordinary pass, combined failure | {rejected} |",
        "",
        "Membership includes captured abstentions with no citations. It does not prove causal use.",
        "",
        "## Explicit query-plan coverage" if observations.get("scope") == "query_plan"
        else "## Boundary coverage",
        "",
    ]
    if report.get("require_known_context"):
        lines.insert(lines.index(f"| Combined passes | {summary['passed']} |"),
                     f"| All visible evidence IDs known by cutoff | {summary['known_context_passed']} |")
        lines.insert(lines.index("Membership includes captured abstentions with no citations. It does not prove causal use."),
                     "Strict knowledge gate enabled: unknown and future context IDs fail.")
    if report.get("require_eligible_fact_context"):
        lines.insert(lines.index(f"| Combined passes | {summary['passed']} |"),
                     f"| All same-fact context revisions eligible | {summary['eligible_fact_context_passed']} |")
        lines.insert(lines.index("Membership includes captured abstentions with no citations. It does not prove causal use."),
                     "Strict fact-eligibility gate also rejects known but ineligible same-fact context.")
    if report.get("matched_capture_id"):
        lines.extend(["Matching capture ID verified (identifier omitted).", ""])
    if observations.get("scope") == "query_plan":
        lines.extend([f"Query plan SHA-256: `{observations['plan_sha256']}`", ""])
    lines.extend([
        "| Capture | Expected | Observed | Covered | Missing | Unexpected | Status |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ])
    for name, cov in (("Observations", observations), ("Contexts", contexts)):
        coverage_status = "complete" if cov["complete"] else "incomplete"
        lines.append(
            f"| {name} | {cov['expected']} | {cov['observed']} | {cov['covered']} | "
            f"{len(cov['missing_case_ids'])} | {len(cov['unexpected_case_ids'])} | {coverage_status} |"
        )
    lines.extend(["", "Both captures must cover the complete trusted query scope."])
    issues = Counter(issue for row in report["results"] for issue in row["issues"])
    if issues:
        lines.extend(["", "## Observation issue counts", "",
                      "| Issue code | Count |", "| --- | ---: |"])
        lines.extend(f"| `{code}` | {count} |" for code, count in sorted(issues.items()))
        lines.extend(["", "An observation may have multiple issue codes. Coverage failures are listed separately."])
    return "\n".join(lines) + "\n"


def comparison_markdown_summary(report: dict[str, Any]) -> str:
    """Render a trusted paired comparison without case identifiers or raw data.

    A passing incremental gate is not an absolute pass. Never render
    transitions if either capture lacks complete coverage.
    """
    old, new = report["baseline"], report["candidate"]
    status = "PASS (no new regressions)" if report["no_regressions"] else "FAIL"
    lines = [
        "# AsOf Guard incremental evidence regression",
        "",
        f"**Result: {status}**",
        "",
        "Incremental gate only; pre-existing failures may remain.",
        "",
        f"Corpus SHA-256: `{report['corpus_sha256']}`",
        "",
        "| Observation metric | Baseline | Candidate |",
        "| --- | ---: | ---: |",
    ]
    for label, key in (("Total", "total"), ("Full passes", "passed"),
                       ("Correct values", "value_correct"), ("Correct evidence", "evidence_correct")):
        lines.append(f"| {label} | {old['summary'][key]} | {new['summary'][key]} |")
    lines.extend(["", "## Coverage", ""])
    if old["coverage"].get("scope") == "query_plan":
        lines.extend([f"Query plan SHA-256: `{old['coverage']['plan_sha256']}`", ""])
    lines.extend([
        "| Capture | Expected | Observed | Covered | Missing | Unexpected | Status |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ])
    for label, item in (("Baseline", old), ("Candidate", new)):
        cov = item["coverage"]
        status = "complete" if cov["complete"] else "incomplete"
        lines.append(f"| {label} | {cov['expected']} | {cov['observed']} | {cov['covered']} | "
                     f"{len(cov['missing_case_ids'])} | {len(cov['unexpected_case_ids'])} | {status} |")
    if not report["comparable"]:
        lines.extend(["", "No paired transitions computed: both captures must cover the complete trusted scope."])
    else:
        lines.extend(["", "## Paired case transitions", "",
                      "| Dimension | Improved | Regressed | Unchanged |",
                      "| --- | ---: | ---: | ---: |"])
        for label, name in (("Value", "value"), ("Evidence", "evidence"), ("Full pass", "full")):
            count = report["transitions"][name]
            lines.append(f"| {label} | {count['improved']} | {count['regressed']} | {count['unchanged']} |")
        lines.extend(["", "A new value or evidence failure fails the gate even when aggregate pass counts do not change."])
    return "\n".join(lines) + "\n"


def context_comparison_markdown_summary(report: dict[str, Any]) -> str:
    """Render aggregate paired context results without raw case identifiers."""
    old, new = report["baseline"], report["candidate"]
    result = "PASS (no new regressions)" if report["no_regressions"] else "FAIL"
    lines = ["# AsOf Guard incremental evidence + context regression", "",
             f"**Result: {result}**", "",
             "Incremental gate only; pre-existing failures may remain.", "",
             f"Corpus SHA-256: `{report['corpus_sha256']}`", "",
             "| Observation metric | Baseline | Candidate |", "| --- | ---: | ---: |"]
    for label, key in (("Total", "total"), ("Ordinary passes", "base_passed"),
                       ("Correct values", "value_correct"), ("Correct evidence", "evidence_correct"),
                       ("Citations in context", "citations_in_context"), ("Combined passes", "passed")):
        lines.append(f"| {label} | {old['summary'][key]} | {new['summary'][key]} |")
    if report.get("require_known_context"):
        lines.append(f"| All visible evidence IDs known by cutoff | {old['summary']['known_context_passed']} | "
                     f"{new['summary']['known_context_passed']} |")
    if report.get("require_eligible_fact_context"):
        lines.append(f"| All same-fact context revisions eligible | {old['summary']['eligible_fact_context_passed']} | "
                     f"{new['summary']['eligible_fact_context_passed']} |")
    if report.get("require_known_context"):
        lines.extend(["", "Strict knowledge gate enabled on both captures."])
    if report.get("require_eligible_fact_context"):
        lines.extend(["", "Strict fact-eligibility gate enabled on both captures."])
    lines.extend(["", "## Coverage", ""])
    if "matched_capture_ids" in report:
        matches = report["matched_capture_ids"]
        lines.extend([f"Matching capture IDs: baseline {matches['baseline']}, candidate {matches['candidate']} (identifiers omitted).", ""])
    cov = old["observation_coverage"]
    if cov.get("scope") == "query_plan":
        lines.extend([f"Query plan SHA-256: `{cov['plan_sha256']}`", ""])
    lines.extend(["| Capture | Expected | Observed | Covered | Missing | Unexpected | Status |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | --- |"])
    for side, item in (("Baseline", old), ("Candidate", new)):
        for label, key in (("observations", "observation_coverage"), ("contexts", "context_coverage")):
            cov = item[key]
            status = "complete" if cov["complete"] else "incomplete"
            lines.append(f"| {side} {label} | {cov['expected']} | {cov['observed']} | {cov['covered']} | "
                         f"{len(cov['missing_case_ids'])} | {len(cov['unexpected_case_ids'])} | {status} |")
    if not report["comparable"]:
        lines.extend(["", "No paired transitions computed: all four captures must cover the complete trusted scope."])
    else:
        lines.extend(["", "## Paired case transitions", "",
                      "| Dimension | Improved | Regressed | Unchanged |", "| --- | ---: | ---: | ---: |"])
        dimensions = [("Value", "value"), ("Evidence", "evidence"), ("Context membership", "context")]
        if report.get("require_known_context"):
            dimensions.append(("Context knowledge", "knowledge"))
        if report.get("require_eligible_fact_context"):
            dimensions.append(("Same-fact context eligibility", "fact_eligibility"))
        for label, name in dimensions + [("Combined pass", "full")]:
            count = report["transitions"][name]
            lines.append(f"| {label} | {count['improved']} | {count['regressed']} | {count['unchanged']} |")
        lines.extend(["", "A new value, evidence or membership failure fails the gate even if aggregate scores stay equal."])
        if report.get("require_known_context"):
            lines.append("New context knowledge failures also fail the gate, including uncited evidence.")
        if report.get("require_eligible_fact_context"):
            lines.append("New ineligible same-fact context failures also fail the gate.")
    return "\n".join(lines) + "\n"


def context_comparison_junit_xml(report: dict[str, Any]) -> str:
    """Render paired context gate checks, hashing arbitrary extra context IDs."""
    from hashlib import sha256

    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite", name="asof-guard-context-no-new-regressions")
    props = ET.SubElement(suite, "properties")
    tests = failures = 0

    def prop(name, value):
        ET.SubElement(props, "property", name=name, value=str(value).lower() if isinstance(value, bool) else str(value))

    def check(name, reason=None):
        nonlocal tests, failures
        node = ET.SubElement(suite, "testcase", classname="asof_guard.context_incremental", name=name)
        tests += 1
        if reason:
            failures += 1
            ET.SubElement(node, "failure", message=reason, type="IncrementalContextRegression").text = reason

    prop("corpus_sha256", report["corpus_sha256"])
    prop("gate", "no_new_value_evidence_or_context_regressions")
    prop("no_regressions", report["no_regressions"])
    for side, match in report.get("matched_capture_ids", {}).items():
        prop(f"{side}.matched_capture_id", match)
    dimensions = ("value", "evidence", "context")
    if report.get("require_known_context"):
        prop("require_known_context", True)
        dimensions += ("knowledge",)
    if report.get("require_eligible_fact_context"):
        prop("require_eligible_fact_context", True)
        dimensions += ("fact_eligibility",)
    for side in ("baseline", "candidate"):
        item = report[side]
        for key, value in item["summary"].items():
            prop(f"{side}.{key}", value)
        for kind in ("observation_coverage", "context_coverage"):
            cov = item[kind]
            for key in ("complete", "expected", "observed", "covered", "scope", "plan_sha256"):
                if key in cov:
                    prop(f"{side}.{kind}.{key}", cov[key])
            for key, reason in (("missing_case_ids", "MISSING_CASE"), ("unexpected_case_ids", "UNEXPECTED_CASE")):
                for case_id in cov[key]:
                    digest = sha256(case_id.encode("utf-8")).hexdigest()
                    check(f"{side}:{kind}:{digest}:{reason}", reason)
    if report["comparable"]:
        for row in report["changed_cases"]:
            regressed = [name.upper() + "_REGRESSION" for name in dimensions
                         if row["changes"].get(name) == "regressed"]
            if regressed:
                check(row["case_id"], ", ".join(regressed))
        if report["no_regressions"]:
            check("no_new_value_evidence_or_context_regressions")
    else:
        check("comparison_requires_complete_coverage", "INCOMPLETE_COMPARISON")
    for node in (root, suite):
        node.attrib.update(tests=str(tests), failures=str(failures), errors="0", skipped="0")
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode", xml_declaration=True)


def repeated_markdown_summary(report: dict[str, Any]) -> str:
    """Render a trusted repeat-suite report as aggregate-only CI Markdown.

    Omit corpus/plan digests, query data, case IDs, capture IDs and values.
    Counts may still be sensitive; review before sharing.
    """
    summary = report["summary"]
    status = "PASS" if report["all_passed"] else "FAIL"
    lines = [
        "# AsOf Guard repeated evidence gate", "",
        f"**Result: {status}**", "",
        f"Capture trials: {report['observed_trials']} / {report['expected_trials']} expected.",
        f"Distinct tagged trials: {report['tagged_trials']}.",
        ("Acquisition IDs required." if report["require_capture_id"]
         else "Acquisition IDs optional (legacy captures allowed)."),
        f"Expected cases per trial: {report['expected_cases_per_trial']}.",
        f"Observed rows: {summary['total']} / {report['expected_observations']} expected.",
        f"Coverage: {'complete' if report['coverage_complete'] else 'incomplete'}.", "",
        "| Observation metric | Count |", "| --- | ---: |",
    ]
    for label, key in (("Observed responses", "total"), ("Correct values", "value_correct"),
                       ("Correct evidence", "evidence_correct"), ("Full passes", "passed")):
        lines.append(f"| {label} | {summary[key]} |")
    lines.extend(["", "## Trial coverage", "",
                  "| Trial | Missing | Unexpected | Full passes |",
                  "| ---: | ---: | ---: | ---: |"])
    for row in report["trial_results"]:
        coverage = row["coverage"]
        lines.append(f"| {row['trial']} | {len(coverage['missing_case_ids'])} | "
                     f"{len(coverage['unexpected_case_ids'])} | "
                     f"{row['summary']['passed']} / {row['summary']['total']} |")
    lines.extend(["", "## Per-case stability", ""])
    stability = report["stability"]
    if not report["coverage_complete"] or stability is None:
        lines.append("Not computed: exact trial count and complete coverage are required.")
    else:
        lines.extend(["| Stability metric | Cases |", "| --- | ---: |"])
        for label, key in (("Always passed", "always_passed"), ("Never passed", "never_passed"),
                           ("Intermittent full pass", "intermittent_full"),
                           ("Intermittent correct value", "intermittent_value"),
                           ("Intermittent correct evidence", "intermittent_evidence")):
            lines.append(f"| {label} | {stability[key]} |")
    lines.extend(["", "Distinct acquisition IDs catch accidental reuse, not proof of independent model calls.",
                  "Aggregate counts may still be sensitive; review before sharing."])
    return "\n".join(lines) + "\n"


def repeated_context_markdown_summary(report: dict[str, Any]) -> str:
    """Render a trusted repeated-context result as aggregate-only CI Markdown.

    Deliberately omit digests, case keys, query data, capture IDs, raw output,
    and both missing/unexpected ID lists. Counts can still be sensitive.
    """
    status = "PASS" if report["all_passed"] else "FAIL"
    strict = report["require_known_context"]
    summary = report["summary"]
    lines = [
        "# AsOf Guard repeated evidence + context gate", "",
        f"**Result: {status}**", "",
        f"Capture pairs: {report['observed_trials']} / {report['expected_trials']} expected.",
        f"Distinct matched capture pairs: {report['tagged_trials']}.",
        f"Expected cases per trial: {report['expected_cases_per_trial']}.",
        f"Combined rows: {report['observed_rows']} / {report['expected_rows']} expected.",
        f"Coverage: {'complete' if report['coverage_complete'] else 'incomplete'}.", "",
        "| Observation metric | Count |", "| --- | ---: |",
    ]
    metrics = [
        ("Observed responses", "total"), ("Correct values", "value_correct"),
        ("Correct evidence", "evidence_correct"),
        ("Ordinary value + evidence passes", "base_passed"),
        ("Context membership passes", "citations_in_context"),
    ]
    if strict:
        metrics.append(("Known-by-cutoff context passes", "known_context_passed"))
    if report.get("require_eligible_fact_context"):
        metrics.append(("Same-fact eligible context passes", "eligible_fact_context_passed"))
    metrics.append(("Combined passes", "passed"))
    lines.extend(f"| {label} | {summary[key]} |" for label, key in metrics)
    lines.extend(["", "Strict knowledge gate: enabled." if strict else
                  "Strict knowledge gate: disabled (membership only).", ""])
    if report.get("require_eligible_fact_context"):
        lines.extend(["Strict same-fact context eligibility gate: enabled.", ""])
    lines.extend(["## Trial coverage", "",
                  "| Trial | Observation missing | Observation unexpected | Context missing | Context unexpected | Combined passes |",
                  "| ---: | ---: | ---: | ---: | ---: | ---: |"])
    for row in report["trial_results"]:
        obs, ctx = row["observation_coverage"], row["context_coverage"]
        lines.append(
            f"| {row['trial']} | {len(obs['missing_case_ids'])} | "
            f"{len(obs['unexpected_case_ids'])} | {len(ctx['missing_case_ids'])} | "
            f"{len(ctx['unexpected_case_ids'])} | {row['summary']['passed']} / {row['summary']['total']} |"
        )
    lines.extend(["", "## Per-case stability", ""])
    stability = report["stability"]
    if not report["coverage_complete"] or stability is None:
        lines.append("Not computed: exact trial count and complete coverage of both captures are required.")
    else:
        lines.extend(["| Stability metric | Cases |", "| --- | ---: |"])
        dimensions = [
            ("Always passed", "always_passed"), ("Never passed", "never_passed"),
            ("Intermittent combined pass", "intermittent_full"),
            ("Intermittent correct value", "intermittent_value"),
            ("Intermittent correct evidence", "intermittent_evidence"),
            ("Intermittent membership", "intermittent_membership"),
        ]
        if strict:
            dimensions.append(("Intermittent known-by-cutoff context", "intermittent_knowledge"))
        if report.get("require_eligible_fact_context"):
            dimensions.append(("Intermittent same-fact eligibility", "intermittent_fact_eligibility"))
        lines.extend(f"| {label} | {stability[key]} |" for label, key in dimensions)
    lines.extend(["", "Matching distinct capture IDs catch accidental reuse, not proof of independent model calls.",
                  "Aggregate counts may still be sensitive; review before sharing."])
    return "\n".join(lines) + "\n"
