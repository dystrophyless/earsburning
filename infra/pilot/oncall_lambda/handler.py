"""Read-only AI on-call responder for earsburning production alarms (#208).

Invoked by the alert Lambda with {"alarm": <CloudWatch alarm JSON>} (or through
a function URL hook). Gathers the last 15 minutes of evidence with read-only
calls, redacts it, optionally asks a model for a diagnosis packet and returns
{"summary": "..."} (about 1500 characters). The whole run stays under BUDGET
seconds because the caller waits 20 s. Nothing here writes to AWS or GitHub.

Model secret (optional, ONCALL_MODEL_SECRET_ARN): JSON
{"model_id": "...", "key": "...", "url": "<optional>"}; provider approach copied
from discover/model.py (Anthropic Messages API).
"""
import json
import os
import re
import time
import urllib.request

BUDGET = 17.0  # seconds, total
WINDOW = 900  # seconds of evidence
LIMIT = 1500
REPO_COMMITS = "https://api.github.com/repos/dystrophyless/earsburning/commits?per_page=5"
MODEL_URL = "https://api.anthropic.com/v1/messages"
SYSTEM = (
    "You are the read-only on-call assistant for the earsburning production service. "
    "From the redacted evidence write a packet of at most 1200 characters with exactly these lines: "
    "Suspected root cause; Affected endpoint; Recent commit summary; Recommended rollback/fix; "
    "Confidence (low/medium/high). Say so when evidence is missing. Never invent facts."
)

QUERIES = {
    "top_errors": "fields msg | filter level = 'ERROR' or status >= 500 | stats count(*) as n by msg | sort n desc | limit 5",
    "paths_5xx": "fields path | filter status >= 500 | stats count(*) as n by path | sort n desc | limit 5",
    "slow": "fields path, trace_id, duration_ms | filter duration_ms > 1000 | sort duration_ms desc | limit 5",
}

_REDACTIONS = (
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[\w.~+/=-]{8,}"), r"\1 [token]"),
    (re.compile(r"(?i)\b(authorization|cookie|set-cookie|x-api-key|api[_-]?key|token|secret|password|passwd|session)"
                r"(\"?\s*[:=]\s*\"?)[^\s\",;&}]+"), r"\1\2[redacted]"),
    (re.compile(r"\b(?:ghp|gho|ghs|github_pat|sk|xox[a-z]|AKIA|ASIA)[\w-]{10,}"), "[token]"),
    (re.compile(r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*"), "[jwt]"),
    (re.compile(r"\b[0-9a-fA-F]{32,}\b"), "[hex]"),
    (re.compile(r"[A-Za-z0-9+/_-]{40,}={0,2}"), "[blob]"),
    (re.compile(r"(\bhttps?://[^\s?\"']+|/[\w./-]*)\?[^\s\"']*"), r"\1"),
)


def redact(text):
    """Remove emails, tokens, cookies, long hex/base64 strings and query strings."""
    text = str(text)
    for pattern, repl in _REDACTIONS:
        text = pattern.sub(repl, text)
    return text


def redact_all(value):
    if isinstance(value, dict):
        return {redact(k): redact_all(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_all(v) for v in value]
    return redact(value) if isinstance(value, str) else value


class Clock:
    def __init__(self, budget=BUDGET, now=time.monotonic):
        self.now, self.end = now, now() + budget

    def left(self):
        return self.end - self.now()


def safe(fn, *args, **kwargs):
    """Evidence collection is best effort: return (value, None) or (None, error name)."""
    try:
        return fn(*args, **kwargs), None
    except Exception as exc:  # noqa: BLE001
        return None, type(exc).__name__


def logs_insights(logs, group, clock, now, sleep=time.sleep):
    """Run the fixed queries; return {name: [row dict]}. Stops polling when the budget is spent."""
    ids = {}
    for name, query in QUERIES.items():
        ids[name] = logs.start_query(logGroupName=group, startTime=int(now) - WINDOW, endTime=int(now),
                                     queryString=query, limit=10)["queryId"]
    out = {}
    pending = dict(ids)
    while pending and clock.left() > 9:
        for name, qid in list(pending.items()):
            res = logs.get_query_results(queryId=qid)
            if res.get("status") in ("Complete", "Failed", "Cancelled", "Timeout"):
                out[name] = [{f["field"]: f["value"] for f in row if f["field"] != "@ptr"}
                             for row in res.get("results", [])]
                del pending[name]
        if pending:
            sleep(0.7)
    return out


def xray_summaries(xray, now):
    start, end = now - WINDOW, now
    out = []
    for flt in ("responsetime > 1", "fault = true OR error = true"):
        res = xray.get_trace_summaries(StartTime=start, EndTime=end, FilterExpression=flt, Sampling=False)
        out += [{"id": t.get("Id"), "duration": t.get("Duration"), "http": t.get("Http", {}).get("HttpStatus"),
                 "url": t.get("Http", {}).get("HttpURL")} for t in res.get("TraceSummaries", [])[:3]]
    return out


def alarm_metric(cw, alarm_name, now):
    desc = cw.describe_alarms(AlarmNames=[alarm_name], AlarmTypes=["MetricAlarm"]).get("MetricAlarms", [])
    if not desc:
        return None
    alarm = desc[0]
    queries = alarm.get("Metrics")
    if not queries:
        queries = [{"Id": "m", "ReturnData": True, "MetricStat": {
            "Metric": {"Namespace": alarm["Namespace"], "MetricName": alarm["MetricName"],
                       "Dimensions": alarm.get("Dimensions", [])},
            "Period": alarm["Period"], "Stat": alarm.get("Statistic") or alarm.get("ExtendedStatistic")}}]
    from datetime import datetime, timezone
    res = cw.get_metric_data(MetricDataQueries=[{k: v for k, v in q.items() if k != "AccountId"} for q in queries],
                             StartTime=datetime.fromtimestamp(now - WINDOW, timezone.utc),
                             EndTime=datetime.fromtimestamp(now, timezone.utc))
    series = [(r.get("Label"), [round(v, 3) for v in r.get("Values", [])][:15]) for r in res.get("MetricDataResults", [])]
    return {"threshold": alarm.get("Threshold"), "series": series}


def ecs_state(ecs, cluster, service):
    svc = ecs.describe_services(cluster=cluster, services=[service])["services"][0]
    deployments = [{"status": d.get("status"), "rollout": d.get("rolloutState"), "task_def": d.get("taskDefinition", "").split("/")[-1],
                    "running": d.get("runningCount"), "desired": d.get("desiredCount"), "created": str(d.get("createdAt"))}
                   for d in svc.get("deployments", [])]
    sha = None
    if svc.get("deployments"):
        td = ecs.describe_task_definition(taskDefinition=svc["deployments"][0]["taskDefinition"])["taskDefinition"]
        for c in td.get("containerDefinitions", []):
            if c.get("name") == "app" or sha is None:
                tag = c.get("image", "").rsplit(":", 1)[-1] if ":" in c.get("image", "") else ""
                if re.fullmatch(r"[0-9a-f]{7,40}", tag):
                    sha = tag
    return {"deployments": deployments, "release_sha": sha}


def github_commits(opener=urllib.request.urlopen, timeout=3):
    req = urllib.request.Request(REPO_COMMITS, headers={"Accept": "application/vnd.github+json", "User-Agent": "earsburning-oncall"})
    with opener(req, timeout=timeout) as res:
        data = json.loads(res.read(500_000))
    return [{"sha": c["sha"][:7], "date": c["commit"]["committer"]["date"],
             "msg": c["commit"]["message"].splitlines()[0][:100]} for c in data]


def read_model(secret_arn, secrets):
    if not secret_arn:
        return None
    cfg = json.loads(secrets.get_secret_value(SecretId=secret_arn)["SecretString"])
    if not cfg.get("model_id") or not cfg.get("key"):
        return None
    return cfg


def ask_model(cfg, evidence, timeout, post=None):
    body = {"model": cfg["model_id"], "max_tokens": 700, "system": SYSTEM,
            "messages": [{"role": "user", "content": evidence}]}
    headers = {"content-type": "application/json", "x-api-key": cfg["key"], "anthropic-version": "2023-06-01"}
    req = urllib.request.Request(cfg.get("url") or MODEL_URL, data=json.dumps(body).encode(), headers=headers, method="POST")
    if post:
        reply = post(req, timeout)
    else:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            reply = json.loads(res.read(1_000_000))
    return "".join(p["text"] for p in reply["content"] if p.get("type") == "text").strip()


def trim(text, limit=LIMIT):
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 3] + "..."


def evidence_text(alarm_name, ev):
    """Deterministic compact evidence (already redacted by the caller)."""
    lines = [f"Alarm: {alarm_name}"]
    q = ev.get("logs") or {}
    for key, label in (("top_errors", "Top errors"), ("paths_5xx", "5xx paths"), ("slow", "Slow requests")):
        rows = q.get(key)
        if rows:
            lines.append(label + ": " + "; ".join(", ".join(f"{k}={v}" for k, v in r.items()) for r in rows[:3]))
    if ev.get("traces"):
        lines.append("Traces: " + "; ".join(f"{t['id']} {t.get('duration')}s {t.get('http')}" for t in ev["traces"][:4]))
    m = ev.get("metric")
    if m:
        lines.append(f"Metric (threshold {m['threshold']}): " + "; ".join(f"{lbl}={vals[:6]}" for lbl, vals in m["series"]))
    e = ev.get("ecs")
    if e:
        d = e["deployments"]
        lines.append("Deploy: " + ", ".join(f"{x['task_def']} {x['status']}/{x['rollout']} {x['running']}/{x['desired']}" for x in d)
                     + (f"; release {e['release_sha']}" if e.get("release_sha") else ""))
    if ev.get("commits"):
        lines.append("Main: " + "; ".join(f"{c['sha']} {c['msg']}" for c in ev["commits"][:3]))
    if ev.get("errors"):
        lines.append("Unavailable: " + ", ".join(sorted(ev["errors"])))
    return "\n".join(lines)


def diagnose(alarm, clients, environ, now=None, clock=None, commits=github_commits, model=ask_model, sleep=time.sleep):
    now = now or time.time()
    clock = clock or Clock()
    name = (alarm or {}).get("AlarmName", "unknown") if isinstance(alarm, dict) else "unknown"
    ev, errors = {}, {}

    def collect(key, fn, *args, **kwargs):
        value, err = safe(fn, *args, **kwargs)
        if err:
            errors[key] = err
        ev[key] = value

    cluster, service = environ.get("ECS_CLUSTER", ""), environ.get("ECS_SERVICE", "")
    collect("ecs", ecs_state, clients["ecs"], cluster, service)
    collect("metric", alarm_metric, clients["cloudwatch"], name, now)
    collect("traces", xray_summaries, clients["xray"], now)
    collect("commits", commits, timeout=min(3, max(0.5, clock.left() / 6)))
    collect("logs", logs_insights, clients["logs"], environ.get("LOG_GROUP", "/earsburning/app"), clock, now, sleep)
    ev["errors"] = errors
    text = redact(evidence_text(name, redact_all(ev)))

    cfg, _ = safe(read_model, environ.get("ONCALL_MODEL_SECRET_ARN", ""), clients["secretsmanager"]) if clock.left() > 6 else (None, None)
    if cfg:
        out, err = safe(model, cfg, text, max(1.0, clock.left() - 1.5))
        if out:
            return {"summary": trim(redact(out))}
    return {"summary": trim(text)}


def make_clients():
    import boto3  # Provided by the Lambda runtime; imported lazily for tests.
    cfg = boto3.session.Config(connect_timeout=2, read_timeout=5, retries={"max_attempts": 1})
    return {n: boto3.client(n, config=cfg) for n in ("logs", "xray", "cloudwatch", "ecs", "secretsmanager")}


def handler(event, context, clients=None, environ=os.environ, **kw):
    alarm = (event or {}).get("alarm", event)
    if isinstance(event, dict) and isinstance(event.get("body"), str):  # function URL
        alarm = json.loads(event["body"]).get("alarm", {})
    result = diagnose(alarm, clients or make_clients(), environ, **kw)
    return result
