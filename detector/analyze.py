#!/usr/bin/env python3
"""Detective control: read CloudTrail logs and flag changes that did not go
through the approved pipeline, risky sign-ins, logging tampering and exposure.

Usage:
  python3 detector/analyze.py --logs logs/ --config detector/config.json \
      --out alerts.csv [--main-commits main_commits.txt] [--sns-topic-arn ARN]
"""
import argparse
import csv
import gzip
import json
import sys
from collections import Counter
from pathlib import Path

ADMIN_PORTS = {22, 3389}
WORLD = {"0.0.0.0/0", "::/0"}
LOGGING_ALWAYS_CRITICAL = {"StopLogging", "DeleteTrail"}
LOGGING_CHANGES = {"UpdateTrail", "PutEventSelectors", "PutInsightSelectors"}
WRITE_PREFIXES = ("Create", "Delete", "Put", "Update", "Modify", "Attach",
                  "Detach", "Authorize", "Revoke", "Run", "Terminate", "Stop",
                  "Start", "Set", "Add", "Remove", "Associate", "Disassociate",
                  "Enable", "Disable", "Replace", "Reset", "Upload", "Import")


# ---------- loading ----------
def load_records(log_dir):
    """Yield CloudTrail records from every *.json.gz and *.json file under log_dir."""
    files = sorted(Path(log_dir).rglob("*.json.gz")) + sorted(Path(log_dir).rglob("*.json"))
    for path in files:
        opener = gzip.open if path.suffix == ".gz" else open
        try:
            with opener(path, "rt", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError) as err:
            print(f"skip {path}: {err}", file=sys.stderr)
            continue
        for rec in data.get("Records", []):
            yield rec


def load_main_commits(path):
    if not path:
        return None
    with open(path, encoding="utf-8") as fh:
        return [line.strip() for line in fh if line.strip()]


# ---------- identity helpers ----------
def role_name(rec):
    ident = rec.get("userIdentity", {})
    if ident.get("type") != "AssumedRole":
        return None
    issuer = ident.get("sessionContext", {}).get("sessionIssuer", {})
    if issuer.get("userName"):
        return issuer["userName"]
    parts = ident.get("arn", "").split("/")
    return parts[1] if len(parts) >= 3 else None


def session_name(rec):
    parts = rec.get("userIdentity", {}).get("arn", "").split("/")
    return parts[2] if len(parts) >= 3 else ""


def principal_of(rec):
    ident = rec.get("userIdentity", {})
    kind = ident.get("type", "")
    if kind == "Root":
        return "root"
    if kind == "IAMUser":
        return f"user/{ident.get('userName', '?')}"
    if kind == "AssumedRole":
        return f"role/{role_name(rec)}/{session_name(rec)}"
    if kind == "AWSService":
        return f"service/{ident.get('invokedBy', '?')}"
    return f"{kind}:{ident.get('arn') or ident.get('principalId', '?')}"


def is_aws_internal(rec):
    """Calls AWS makes on our behalf: services and service-linked roles."""
    ident = rec.get("userIdentity", {})
    if ident.get("type") == "AWSService" or ident.get("invokedBy"):
        return True
    name = role_name(rec) or ""
    return name.startswith("AWSServiceRoleFor") or "/aws-service-role/" in ident.get("arn", "")


def is_allowed_for_role(rec, cfg):
    """Routine writes a specific role is expected to make, e.g. the SSM agent on the
    Hermes instance reporting in every few minutes. Only R1 honours this list."""
    allowed = cfg.get("allowed_role_events", {}).get(role_name(rec) or "", [])
    source = rec.get("eventSource", "").split(".")[0]
    return f"{source}:{rec.get('eventName', '')}" in allowed or f"{source}:*" in allowed


def is_write(rec):
    if rec.get("eventType") not in ("AwsApiCall", "AwsConsoleAction"):
        return False
    if "readOnly" in rec:
        return rec["readOnly"] is False
    return rec.get("eventName", "").startswith(WRITE_PREFIXES)


# ---------- content checks ----------
def _as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def opens_admin_port_to_world(rec):
    if rec.get("eventName") != "AuthorizeSecurityGroupIngress":
        return False
    params = rec.get("requestParameters") or {}
    perms = (params.get("ipPermissions") or {}).get("items", [])
    for perm in perms:
        proto = str(perm.get("ipProtocol"))
        lo, hi = perm.get("fromPort"), perm.get("toPort")
        ranges = [r.get("cidrIp") for r in (perm.get("ipRanges") or {}).get("items", [])]
        ranges += [r.get("cidrIpv6") for r in (perm.get("ipv6Ranges") or {}).get("items", [])]
        if not WORLD.intersection(ranges):
            continue
        if proto == "-1":
            return True
        if lo is not None and hi is not None and any(lo <= p <= hi for p in ADMIN_PORTS):
            return True
    return False


def policy_allows_public(rec):
    if rec.get("eventName") != "PutBucketPolicy":
        return False
    policy = (rec.get("requestParameters") or {}).get("bucketPolicy")
    if isinstance(policy, str):
        try:
            policy = json.loads(policy)
        except json.JSONDecodeError:
            return False
    for stmt in _as_list((policy or {}).get("Statement")):
        if stmt.get("Effect") == "Allow" and _principal_is_public(stmt.get("Principal")):
            return True
    return False


def _principal_is_public(principal):
    if principal == "*":
        return True
    if isinstance(principal, dict):
        return "*" in _as_list(principal.get("AWS"))
    return False


def acl_is_public(rec):
    if rec.get("eventName") != "PutBucketAcl":
        return False
    text = json.dumps(rec.get("requestParameters") or {})
    return "AllUsers" in text or "AuthenticatedUsers" in text or "public-read" in text


def weakens_public_access_block(rec):
    name = rec.get("eventName")
    if name in ("DeletePublicAccessBlock", "DeleteAccountPublicAccessBlock"):
        return True
    if name in ("PutPublicAccessBlock", "PutAccountPublicAccessBlock"):
        cfg = (rec.get("requestParameters") or {}).get("PublicAccessBlockConfiguration", {})
        return any(value is False for value in cfg.values())
    return False


# ---------- rules ----------
def evaluate(rec, cfg, main_commits):
    """Return a list of (rule, severity) tuples for one record."""
    hits = []
    name = rec.get("eventName", "")
    role = role_name(rec)
    is_pipeline = role in cfg["pipeline_role_names"]
    failed = bool(rec.get("errorCode"))

    # R3: risky identity use
    ident = rec.get("userIdentity", {})
    if ident.get("type") == "Root" and not ident.get("invokedBy"):
        hits.append(("R3_ROOT_USAGE", "critical"))
    if name == "ConsoleLogin":
        response = (rec.get("responseElements") or {}).get("ConsoleLogin")
        mfa = (rec.get("additionalEventData") or {}).get("MFAUsed")
        if response == "Success" and mfa == "No":
            hits.append(("R3_CONSOLE_LOGIN_NO_MFA", "high"))
    if name == "CreateAccessKey" and not failed:
        hits.append(("R3_ACCESS_KEY_CREATED", "medium"))

    # R4: logging tampering
    if name in LOGGING_ALWAYS_CRITICAL:
        hits.append(("R4_LOGGING_TAMPER", "critical"))
    elif name in LOGGING_CHANGES and not is_pipeline:
        hits.append(("R4_LOGGING_TAMPER", "critical"))

    # R5: exposure, whoever made the call
    if opens_admin_port_to_world(rec):
        hits.append(("R5_SG_OPEN_TO_WORLD", "high"))
    if policy_allows_public(rec) or acl_is_public(rec) or weakens_public_access_block(rec):
        hits.append(("R5_S3_EXPOSURE", "high"))

    # R1 / R2: change channel
    if (is_write(rec) and not is_aws_internal(rec) and name not in cfg["ignore_event_names"]
            and not is_allowed_for_role(rec, cfg)):
        if is_pipeline:
            sess = session_name(rec)
            prefix = cfg["pipeline_session_prefix"]
            sha = sess[len(prefix):] if sess.startswith(prefix) else ""
            if not sha:
                hits.append(("R2_PIPELINE_SESSION_UNKNOWN", "high"))
            elif main_commits is not None and not any(c.startswith(sha) or sha.startswith(c)
                                                      for c in main_commits):
                hits.append(("R2_COMMIT_NOT_ON_MAIN", "high"))
        else:
            hits.append(("R1_CHANGE_OUTSIDE_PIPELINE", "low" if failed else "high"))
    return hits


# ---------- output ----------
FIELDS = ["time", "rule", "severity", "event", "principal", "source_ip",
          "user_agent", "error", "event_id"]


SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
MAX_ROWS_IN_EMAIL = 40


def send_summary(topic_arn, counts, rows):
    """Email the counts plus the most severe alerts. The details (who, from which IP) go
    only to the private alert email, never to the public CI log."""
    import boto3  # imported here so local runs do not need AWS credentials
    lines = [f"{rule}: {n}" for rule, n in counts.most_common()]
    worst = sorted(rows, key=lambda r: (SEVERITY_ORDER.get(r["severity"], 9), r["time"]))
    lines += ["", f"Most severe alerts (up to {MAX_ROWS_IN_EMAIL}):"]
    for r in worst[:MAX_ROWS_IN_EMAIL]:
        lines.append(f"{r['time']}  {r['severity']:<8} {r['rule']:<28} {r['event']:<40} "
                     f"{r['principal']}  ip={r['source_ip']}  {r['error']}".rstrip())
    boto3.client("sns").publish(
        TopicArn=topic_arn,
        Subject=f"cloudlab detector: {sum(counts.values())} alert(s)",
        Message="\n".join(lines),
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--logs", required=True, help="folder with CloudTrail .json.gz or .json files")
    ap.add_argument("--config", default="detector/config.json")
    ap.add_argument("--out", default="alerts.csv")
    ap.add_argument("--main-commits", help="file with one commit SHA of main per line")
    ap.add_argument("--sns-topic-arn", help="send a summary to this SNS topic if alerts exist")
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as fh:
        cfg = json.load(fh)
    cfg.setdefault("pipeline_role_names", [])
    cfg.setdefault("pipeline_session_prefix", "gha-")
    cfg.setdefault("ignore_event_names", [])
    cfg.setdefault("ignore_before", "")
    main_commits = load_main_commits(args.main_commits)

    total, counts, by_severity, rows = 0, Counter(), Counter(), []
    with open(args.out, "w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=FIELDS)
        writer.writeheader()
        for rec in load_records(args.logs):
            total += 1
            if cfg["ignore_before"] and rec.get("eventTime", "") < cfg["ignore_before"]:
                continue
            for rule, severity in evaluate(rec, cfg, main_commits):
                counts[rule] += 1
                by_severity[severity] += 1
                row = {
                    "time": rec.get("eventTime", ""),
                    "rule": rule,
                    "severity": severity,
                    "event": f"{rec.get('eventSource', '').split('.')[0]}:{rec.get('eventName', '')}",
                    "principal": principal_of(rec),
                    "source_ip": rec.get("sourceIPAddress", ""),
                    "user_agent": rec.get("userAgent", "")[:120],
                    "error": rec.get("errorCode", ""),
                    "event_id": rec.get("eventID", ""),
                }
                writer.writerow(row)
                rows.append(row)

    print(f"records read: {total}")
    print(f"alerts: {sum(counts.values())}  ->  {args.out}")
    for rule, n in sorted(counts.items()):
        print(f"  {rule:<30} {n}")
    if by_severity:
        print("by severity: " + ", ".join(f"{k}={v}" for k, v in by_severity.most_common()))
    if args.sns_topic_arn and counts:
        send_summary(args.sns_topic_arn, counts, rows)
        print("summary sent to SNS")


if __name__ == "__main__":
    main()
