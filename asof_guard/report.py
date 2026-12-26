"""Serialize graded suite results as portable JUnit-style XML."""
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
