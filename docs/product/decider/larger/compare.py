"""Compare the decision model with dictionary rules on the labeled set for #165.

    python docs/product/decider/larger/compare.py rules
    OPENROUTER_API_KEY=... python docs/product/decider/larger/compare.py model [limits|plain]
    python docs/product/decider/larger/compare.py evaluate

Post text is fetched by ID into EB_CACHE (default: a temp directory), used for scoring and
never written to the repository. `model` appends to scores_<variant>.csv and resumes after an
interruption; it paces calls about 3 s apart and backs off on 429.
"""
import csv
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)), sys.path.insert(0, str(HERE.parent))
import pilot  # noqa: E402
import posts  # noqa: E402
from profiles import PROFILES  # noqa: E402

CACHE = os.environ.get("EB_CACHE") or str(Path(tempfile.gettempdir()) / "eb-decider-cache")
THRESHOLD = {"model": 0.5, "rules": 0.4, "both": 0.5, "p_fit": 0.5}


def labels():
    rows = list(csv.DictReader((HERE / "posts.csv").open(encoding="utf-8")))
    for r in rows:
        r["request"] = int(r["request"])
        r["excluded"] = set(filter(None, r["excluded"].split(";")))
        r["blocked"] = set(filter(None, r["blocked"].split(";")))
    return rows


def eligible(product, row):
    return int(row["request"] == 1 and row["need"] == PROFILES[product]["category"]
               and product not in row["excluded"] and product not in row["blocked"])


def hard_mismatch(product, row):
    return int(row["request"] == 1 and row["need"] == PROFILES[product]["category"] and not eligible(product, row))


def pairs():
    return [(r, p) for r in labels() for p in PROFILES]


# ---- dictionary rules -------------------------------------------------------------------
REQUEST = re.compile(
    r"alternativ|recommend|looking for|\bsuggest|\bany (good |other |free )?(app|tool|software|alternative|way|solution)"
    r"|is there (a|an|any)|which (app|tool|software|one|\w+ )|what('s| is| are) (the |a )?(best|good|your)|best .{0,40}\?"
    r"|\breplace|switch(ing)? (from|away)|instead of|better than|\bi need (a|an)\b|\bhelp me\b|should i (use|pick|get)", re.I)


def has(term, text):
    return re.search(r"(?<![a-z0-9])" + re.escape(term), text) is not None


def rule_score(product, text):
    profile = PROFILES[product]
    title, low = text.split("\n", 1)[0].lower(), text.lower()
    request = 1.0 if REQUEST.search(title + " " + low[:300]) else 0.15
    topic = sum(2 if has(t, title) else 1 for t in profile["capability"] if has(t, low))
    topic += sum(1 for t in profile["competitors"] if has(t, low))
    if has(product.split()[0].lower(), low):
        topic += 1
    name = re.escape(product.split()[0].lower())
    leaving = re.search(rf"(alternativ\w* (to|for|of) {name})|({name} alternativ)|(replac\w* {name})|(leav\w* {name})"
                        rf"|(instead of {name})|(switch\w* (from|away from) {name})|(better than {name})|(ditch\w* {name})", low)
    limit = any(has(t, low) for t in profile["limit_terms"])
    gate = 0.0 if leaving or limit else 1.0
    return request * (topic / (topic + 2)) * gate, int(bool(leaving or limit))


def rules():
    out = HERE / "scores_rules.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["post", "product", "rule_score", "rule_blocked", "latency_us"])
        for row in labels():
            text = posts.cached(row["post"], CACHE)
            for product in PROFILES:
                t = time.perf_counter()
                score, blocked = rule_score(product, text)
                w.writerow([row["post"], product, f"{score:.4f}", blocked, round((time.perf_counter() - t) * 1e6)])


# ---- decision model ---------------------------------------------------------------------
def load_key():
    if "OPENROUTER_API_KEY" not in os.environ:
        for line in Path(os.environ["OPENROUTER_ENV"]).read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "OPENROUTER_API_KEY":
                os.environ[name.strip()] = value.strip().strip("'\"")
    return os.environ["OPENROUTER_API_KEY"]


def decide(key, state):
    body = json.dumps({"model": pilot.MODEL, "questions": pilot.QUESTIONS, "state": state}).encode()
    for attempt in range(8):
        request = urllib.request.Request("https://openrouter.ai/api/v1/decisions", data=body, headers={
            "Content-Type": "application/json", "Authorization": "Bearer " + key})
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=60) as f:
                data = json.load(f)
            return data, (time.perf_counter() - started) * 1000
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503) or attempt == 7:
                raise
            wait = int(error.headers.get("Retry-After") or 0) if error.code == 429 else 0
            time.sleep(max(wait, 10 * 2 ** min(attempt, 4)))
        except (urllib.error.URLError, TimeoutError):
            if attempt == 7:
                raise
            time.sleep(10)


def model(variant="limits"):
    key = load_key()
    out = HERE / f"scores_{variant}.csv"
    done = set()
    if out.exists():
        done = {(r["post"], r["product"]) for r in csv.DictReader(out.open(encoding="utf-8"))}
    new = not out.exists()
    with out.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        if new:
            w.writerow(["post", "product", "p_request", "p_fit", "latency_ms", "input_tokens", "output_tokens", "cost"])
        for row, product in pairs():
            if (row["post"], product) in done:
                continue
            profile = PROFILES[product]
            description = profile["description"] + (" " + profile["limits"] if variant == "limits" else "")
            data, ms = decide(key, {"product": f"{product}: {description}", "post": posts.cached(row["post"], CACHE)})
            a, u = data["answers"], data.get("usage", {})
            w.writerow([row["post"], product, f"{a['request']['probabilities']['request']:.4f}", f"{a['fit']['noul']:.4f}",
                        round(ms), u.get("input_tokens", ""), u.get("output_tokens", ""), u.get("cost", "")])
            f.flush()
            time.sleep(3)


# ---- evaluation -------------------------------------------------------------------------
def auc(rows, key):
    yes = [key(r) for r in rows if r["eligible"]]
    no = [key(r) for r in rows if not r["eligible"]]
    return sum((p > n) + 0.5 * (p == n) for p in yes for n in no) / (len(yes) * len(no))


def at(rows, key, threshold):
    chosen = [r for r in rows if key(r) >= threshold]
    hits = sum(r["eligible"] for r in chosen)
    total = sum(r["eligible"] for r in rows)
    return len(chosen), hits / max(1, len(chosen)), hits / total


def precision_at(rows, key, k=10):
    top = sorted(rows, key=lambda r: (-key(r), r["post"], r["product"]))[:k]
    return sum(r["eligible"] for r in top) / k


def load(variant="limits"):
    lab = {r["post"]: r for r in labels()}
    rule = {(r["post"], r["product"]): r for r in csv.DictReader((HERE / "scores_rules.csv").open(encoding="utf-8"))}
    mod = {(r["post"], r["product"]): r for r in csv.DictReader((HERE / f"scores_{variant}.csv").open(encoding="utf-8"))}
    rows = []
    for (post, product), m in mod.items():
        r = rule[(post, product)]
        row = lab[post]
        pr, pf, gate = float(m["p_request"]), float(m["p_fit"]), 1 - int(r["rule_blocked"])
        rows.append(dict(post=post, product=product, eligible=eligible(product, row), hard=hard_mismatch(product, row),
                         p_fit=pf, model=pr * pf, rules=float(r["rule_score"]), both=pr * pf * gate,
                         latency=float(m["latency_ms"]), tokens=int(m["input_tokens"] or 0), cost=float(m["cost"] or 0),
                         rule_us=float(r["latency_us"])))
    return rows


def evaluate(variant="limits"):
    rows = load(variant)
    pos = sum(r["eligible"] for r in rows)
    print(f"variant={variant} pairs={len(rows)} posts={len({r['post'] for r in rows})} eligible={pos} "
          f"hard_mismatch={sum(r['hard'] for r in rows)}")
    for name in ("p_fit", "model", "rules", "both"):
        key = lambda r, n=name: r[n]  # noqa: E731
        n, p, rec = at(rows, key, THRESHOLD[name])
        hard = sum(r["hard"] for r in rows if r[name] >= THRESHOLD[name])
        per = [precision_at([r for r in rows if r["product"] == pr], key) for pr in PROFILES]
        best = max(((2 * q * c / (q + c) if q + c else 0, t) for t in [i / 20 for i in range(1, 20)]
                    for _, q, c in [at(rows, key, t)]), default=(0, 0))
        print(f"{name:7} AUC={auc(rows, key):.3f} thr={THRESHOLD[name]} selected={n} precision={p:.2f} recall={rec:.2f} "
              f"p@10={precision_at(rows, key):.2f} mean-per-product-p@10={sum(per) / len(per):.2f} "
              f"hard-mismatch-selected={hard} bestF1={best[0]:.2f}@{best[1]:.2f}")
    lat = sorted(r["latency"] for r in rows)
    print(f"model latency ms median={lat[len(lat) // 2]:.0f} p90={lat[int(len(lat) * .9)]:.0f} "
          f"input tokens/pair={sum(r['tokens'] for r in rows) / len(rows):.0f} cost total=${sum(r['cost'] for r in rows):.4f} "
          f"rules latency us median={sorted(r['rule_us'] for r in rows)[len(rows) // 2]:.0f}")
    for pr in PROFILES:
        sub = [r for r in rows if r["product"] == pr]
        print(f"  {pr}: eligible={sum(r['eligible'] for r in sub)} AUC model={auc(sub, lambda r: r['model']):.3f} "
              f"rules={auc(sub, lambda r: r['rules']):.3f} both={auc(sub, lambda r: r['both']):.3f}")
    return rows


def errors(variant="limits", count=4):
    rows = load(variant)
    for name in ("model", "rules", "both"):
        thr = THRESHOLD[name]
        fp = sorted((r for r in rows if r[name] >= thr and not r["eligible"]), key=lambda r: -r[name])[:count]
        fn = sorted((r for r in rows if r[name] < thr and r["eligible"]), key=lambda r: r[name])[:count]
        print(f"--- {name} false positives / false negatives")
        for tag, group in (("FP", fp), ("FN", fn)):
            for r in group:
                print(f"{tag} {r['product']} {r['post']} score={r[name]:.2f} hard={r['hard']}")


def url(post):
    kind, *rest = post.split(":")
    if kind == "hn":
        return f"https://news.ycombinator.com/item?id={rest[0]}"
    if kind == "se":
        return f"https://{rest[0]}.stackexchange.com/questions/{rest[1]}"
    return f"https://{rest[0]}/post/{rest[1]}"


def spotcheck(seed="165"):
    """Ten eligible and ten ineligible pairs on request posts, drawn with a fixed seed."""
    import random
    rng = random.Random(int(seed))
    request_pairs = [(r, p) for r, p in pairs() if r["request"]]
    yes = [x for x in request_pairs if eligible(x[1], x[0])]
    no = [x for x in request_pairs if not eligible(x[1], x[0])]
    pick = rng.sample(yes, 10) + rng.sample(no, 10)
    rng.shuffle(pick)
    for i, (r, p) in enumerate(pick, 1):
        print(f"{i}. [{r['post']}]({url(r['post'])}) | {p} | eligible={eligible(p, r)}")


if __name__ == "__main__":
    cmd, *args = sys.argv[1:] or ["evaluate"]
    {"rules": rules, "model": model, "evaluate": evaluate, "errors": errors, "spotcheck": spotcheck}[cmd](*args)
