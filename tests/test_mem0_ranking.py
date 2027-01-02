"""Optional actual Mem0 rank-stage replay; never uses a model or live store."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from examples.mem0_ranking.replay import CASES, CANDIDATES, eligible


class Mem0RankingTests(unittest.TestCase):
    def test_application_metadata_matches_independent_boundary_expectations(self):
        for effective, known, expected, value in CASES:
            with self.subTest(effective=effective, known=known):
                q = dict(effective_on="2026-" + effective, known_on="2026-" + known)
                rows = [row for row in CANDIDATES if eligible(row, q)]
                self.assertEqual([row["id"] for row in rows], [expected] if expected else [])
                self.assertEqual(rows[0]["payload"]["value"] if rows else None, value)

    @unittest.skipUnless(importlib.util.find_spec("mem0"), "optional mem0ai not installed")
    def test_real_ranker_and_capture(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            child = """
import socket
from unittest.mock import patch
from examples.mem0_ranking.replay import main
with patch.object(socket.socket, 'connect', side_effect=AssertionError('network not allowed')), patch.object(socket, 'create_connection', side_effect=AssertionError('network not allowed')):
    main()
"""
            run = subprocess.run(
                [sys.executable, "-c", child], cwd=root, text=True,
                env={**os.environ, "HOME": directory, "MEM0_DIR": directory,
                     "MEM0_TELEMETRY": "False"}, capture_output=True, timeout=40)
        self.assertEqual(run.returncode, 0, run.stderr)
        summaries = {name: json.loads(body) for name, body in
                     (line.split(" ", 1) for line in run.stdout.splitlines())}
        self.assertEqual({mode: report["passed"] for mode, report in summaries.items()},
                         {"relevance": 2, "latest": 2, "filter-after-top1": 4,
                          "filter-before-top1": 8})
        self.assertEqual(summaries["latest"]["value_correct"], 4)
        self.assertEqual(summaries["latest"]["known_context_passed"], 3)
        self.assertEqual(summaries["filter-after-top1"]["eligible_fact_context_passed"], 8)
        self.assertEqual(summaries["filter-before-top1"]["total"], 8)
        self.assertTrue(all(report["citations_in_context"] == 8
                            for report in summaries.values()))
