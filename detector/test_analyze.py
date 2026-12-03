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


def _instance_role_event(source, name):
    """A write made by the Hermes instance role (session name = instance ID)."""
    return {
        "eventVersion": "1.09", "eventType": "AwsApiCall", "readOnly": False,
        "eventSource": f"{source}.amazonaws.com", "eventName": name,
        "eventTime": "2026-12-04T03:00:00Z", "eventID": f"inst-{name}",
        "sourceIPAddress": "203.0.113.10",
        "userIdentity": {
            "type": "AssumedRole",
            "arn": "arn:aws:sts::111122223333:assumed-role/cloudlab-web/i-0abc123def4567890",
            "sessionContext": {"sessionIssuer": {"type": "Role", "userName": "cloudlab-web"}},
        },
    }


class InstanceRoleTests(unittest.TestCase):
    def test_ssm_agent_heartbeat_is_not_an_alert(self):
        for source, name in [("ssm", "UpdateInstanceInformation"),
                             ("ec2messages", "AcknowledgeMessage"),
                             ("ssmmessages", "CreateControlChannel")]:
            with self.subTest(event=name):
                self.assertEqual(analyze.evaluate(_instance_role_event(source, name), CONFIG, COMMITS), [])

    def test_instance_role_changing_infra_is_r1_high(self):
        # e.g. a prompt-injected agent tries to use the instance credentials
        for source, name in [("ssm", "PutParameter"), ("ec2", "AuthorizeSecurityGroupIngress")]:
            with self.subTest(event=name):
                hits = analyze.evaluate(_instance_role_event(source, name), CONFIG, COMMITS)
                self.assertIn(("R1_CHANGE_OUTSIDE_PIPELINE", "high"), hits)


def _ssm_session_event(name, identity):
    """One of the events CloudTrail records when someone opens an SSM session."""
    return {
        "eventVersion": "1.09", "eventType": "AwsApiCall", "readOnly": False,
        "eventSource": "ssm.amazonaws.com", "eventName": name,
        "eventTime": "2026-12-03T12:58:16Z", "eventID": f"ssm-{name}-{identity.get('type')}",
        "sourceIPAddress": "203.0.113.20", "userIdentity": identity,
    }


class SsmSessionTests(unittest.TestCase):
    """Each Session Manager session logs StartSession plus three data-channel events.
    Only StartSession names the person, so the channel events are noise."""

    def test_start_session_by_a_person_is_r1_high(self):
        rec = _ssm_session_event("StartSession", {"type": "IAMUser", "userName": "pann"})
        self.assertIn(("R1_CHANGE_OUTSIDE_PIPELINE", "high"), analyze.evaluate(rec, CONFIG, COMMITS))

    def test_data_channel_events_are_not_alerts(self):
        instance = {
            "type": "AssumedRole",
            "arn": "arn:aws:sts::111122223333:assumed-role/cloudlab-web/i-0abc123def4567890",
            "sessionContext": {"sessionIssuer": {"type": "Role", "userName": "cloudlab-web"}},
        }
        for name, identity in [("CreateDataChannel", instance),
                               ("OpenDataChannel", {"type": "AssumedRole"}),
                               ("OpenDataChannel", {"type": "IAMUser"})]:
            with self.subTest(event=name, principal=identity.get("type")):
                self.assertEqual(analyze.evaluate(_ssm_session_event(name, identity), CONFIG, COMMITS), [])


if __name__ == "__main__":
    unittest.main()
