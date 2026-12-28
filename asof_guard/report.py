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
