"""Unit tests for the detection rules. Run: python3 -m unittest discover -s detector -v"""
import json
import unittest
from pathlib import Path

import analyze

HERE = Path(__file__).parent
CONFIG = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
COMMITS = analyze.load_main_commits(HERE / "samples" / "main_commits.txt")
RECORDS = {r["eventID"]: r for r in analyze.load_records(HERE / "samples")}

EXPECTED = {
    "sample-01": set(),                                                   # pipeline, commit on main
    "sample-02": set(),                                                   # pipeline updates trail
    "sample-03": {"R2_COMMIT_NOT_ON_MAIN"},                               # pipeline role, unknown commit
    "sample-04": {"R1_CHANGE_OUTSIDE_PIPELINE", "R5_SG_OPEN_TO_WORLD"},   # console opens SSH
    "sample-05": {"R3_CONSOLE_LOGIN_NO_MFA"},
    "sample-06": {"R3_ROOT_USAGE"},
    "sample-07": {"R1_CHANGE_OUTSIDE_PIPELINE", "R4_LOGGING_TAMPER"},     # StopLogging
    "sample-08": {"R1_CHANGE_OUTSIDE_PIPELINE", "R5_S3_EXPOSURE"},        # public bucket policy
    "sample-09": {"R1_CHANGE_OUTSIDE_PIPELINE", "R3_ACCESS_KEY_CREATED"},
    "sample-10": set(),                                                   # AWS service call
    "sample-11": set(),                                                   # read-only call
    "sample-12": {"R1_CHANGE_OUTSIDE_PIPELINE"},                          # failed attempt (low)
}


class RuleTests(unittest.TestCase):
    def test_every_sample(self):
        self.assertEqual(set(RECORDS), set(EXPECTED))
        for event_id, expected in EXPECTED.items():
            with self.subTest(event_id=event_id):
                rules = {rule for rule, _ in analyze.evaluate(RECORDS[event_id], CONFIG, COMMITS)}
                self.assertEqual(rules, expected)

    def test_failed_attempt_is_low(self):
        hits = analyze.evaluate(RECORDS["sample-12"], CONFIG, COMMITS)
        self.assertIn(("R1_CHANGE_OUTSIDE_PIPELINE", "low"), hits)

    def test_unknown_session_name(self):
        rec = json.loads(json.dumps(RECORDS["sample-01"]))
        rec["userIdentity"]["arn"] = rec["userIdentity"]["arn"].replace("gha-e7748b2", "manual-test")
        rules = {rule for rule, _ in analyze.evaluate(rec, CONFIG, COMMITS)}
        self.assertEqual(rules, {"R2_PIPELINE_SESSION_UNKNOWN"})


if __name__ == "__main__":
    unittest.main()
