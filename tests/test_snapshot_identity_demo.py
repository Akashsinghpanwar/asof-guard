import unittest

from examples.snapshot_identity_demo import replay, snapshots


class SnapshotIdentityDemoTests(unittest.TestCase):
    def test_replay(self):
        result = replay()
        self.assertEqual(result["cases"], 9)
        self.assertEqual(result["scores"], {
            "mutable_logical_id": {"value": 9, "strict": 9},
            "latest_availability_id": {"value": 9, "strict": 4},
            "correct_availability_id": {"value": 9, "strict": 9},
        })
        self.assertTrue(result["expected_editions_match"])
        self.assertTrue(result["hash_only_rollback_refused"])
        self.assertEqual(result["missing_dates_refused"], ["known_on", "effective_from"])
        self.assertEqual(result["logical_record_count"], 1)
        self.assertEqual(result["availability_record_count"], 3)

    def test_unchanged_content_reuses_identity_but_rollback_opens_new_episode(self):
        rows = [s["records"][0]["source_id"] for s in snapshots("availability") if s["records"]]
        self.assertEqual(rows[0], rows[1])
        self.assertEqual(rows[2], rows[3])
        self.assertNotEqual(rows[0], rows[2])
        self.assertNotEqual(rows[0], rows[4])
        self.assertEqual(rows[0].split(":")[1], rows[4].split(":")[1])
