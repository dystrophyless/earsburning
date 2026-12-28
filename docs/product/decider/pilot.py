"""Reproduce the decision-model pilot for #149.

    python docs/product/decider/pilot.py evaluate
    OPENROUTER_API_KEY=... python docs/product/decider/pilot.py score

`score` fetches public Ask HN posts by ID, asks the model two typed questions
per product-thread pair, writes and flushes each row to scores.partial.csv next
to scores.csv, skips pairs already saved there on restart, and replaces
scores.csv only when every pair is done. `evaluate` prints metrics from
scores.csv. Post text is fetched at run time and never stored.
"""
import csv
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAIRS = HERE.parent / "discover" / "pairs.csv"
SCORES = HERE / "scores.csv"
MODEL = "perplexity/pplx-decider-flash-v1.3:free"
PRODUCTS = {
    "Claude Code": "Anthropic's agentic AI coding assistant that runs in the terminal and IDEs and edits code across a repository.",
    "Codex": "OpenAI's AI coding agent available as a CLI, IDE extension and cloud agent that writes and edits code.",
    "Cursor": "An AI-first code editor (a fork of VS Code) with built-in chat, autocomplete and coding agents.",
    "GitHub Copilot": "GitHub's AI coding assistant for VS Code, JetBrains and other editors, with completions, chat and an agent mode.",
    "Zed": "A fast, open-source code editor with built-in AI assistance, agent editing and real-time collaboration.",
    "DigitalOcean App Platform": "A managed platform-as-a-service on DigitalOcean that builds and hosts web apps, APIs and workers from a Git repository.",
    "Heroku": "A managed platform-as-a-service that deploys and runs web apps from Git with add-ons such as Postgres.",
    "Render": "A cloud platform that hosts web services, static sites, background workers, cron jobs and managed Postgres from Git.",
    "Koyeb": "A serverless platform that deploys web apps, APIs and GPU workloads globally from Git or Docker images.",
    "Railway": "A deployment platform that provisions and hosts apps, databases and services from Git with usage-based pricing.",
}
QUESTIONS = {
    "request": {
        "type": "choice",
        "instructions": "What is the author of this post doing?",
        "criteria": {
            "request": "Asking for recommendations, alternatives or a tool/product to use, and has not yet settled on one",
            "other": "Anything else: sharing work, announcing, discussing, complaining, asking a how-to or support question, or already decided",
        },
    },
    "fit": {
        "type": "noul",
        "instructions": "Would the product described under 'product' be a relevant, on-topic recommendation in reply to this post? "
                        "It must match the task the author needs, and it must not be the tool the author already uses and wants to replace.",
        "criteria": {
            "true": "The product directly addresses what the author is asking for",
            "false": "The product is off-topic, is the author's current tool they want to leave, or the post asks for nothing",
        },
    },
}


def post(thread_id):
    with urllib.request.urlopen(f"https://hn.algolia.com/api/v1/items/{thread_id}", timeout=20) as f:
        item = json.load(f)
    text = html.unescape(re.sub("<[^>]+>", " ", item.get("text") or ""))
    return (item.get("title") or "") + "\n\n" + " ".join(text.split())[:1500]


def decide(key, product, text):
    body = json.dumps({"model": MODEL, "questions": QUESTIONS,
                       "state": {"product": f"{product}: {PRODUCTS[product]}", "post": text}}).encode()
    for attempt in range(6):
        request = urllib.request.Request("https://openrouter.ai/api/v1/decisions", data=body, headers={
            "Content-Type": "application/json", "Authorization": "Bearer " + key})
        try:
            with urllib.request.urlopen(request, timeout=60) as f:
                return json.load(f)["answers"]
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503) or attempt == 5:
                raise
            time.sleep(10 * (attempt + 1))


def score():
    key = os.environ["OPENROUTER_API_KEY"]
    with PAIRS.open(encoding="utf-8", newline="") as f:
        pairs = list(csv.DictReader(f))
    partial = SCORES.with_name("scores.partial.csv")
    done = set()
    has_header = partial.exists() and partial.stat().st_size > 0
    if has_header:
        with partial.open(encoding="utf-8", newline="") as f:
            done = {(r["product"], r["thread_id"]) for r in csv.DictReader(f)}
    texts = {}
    with partial.open("a", newline="", encoding="utf-8") as f:
        out = csv.writer(f, lineterminator="\n")
        if not has_header:
            out.writerow(["product", "thread_id", "eligible", "p_request", "p_fit"])
            f.flush()
        for row in pairs:
            thread_id = re.search(r"id=(\d+)", row["thread"])[1]
            if (row["product"], thread_id) in done:
                continue
            if thread_id not in texts:
                texts[thread_id] = post(thread_id)
            answers = decide(key, row["product"], texts[thread_id])
            out.writerow([row["product"], thread_id, row["eligible"],
                          f"{answers['request']['probabilities']['request']:.4f}", f"{answers['fit']['noul']:.4f}"])
            f.flush()
            done.add((row["product"], thread_id))
            time.sleep(3)
    os.replace(partial, SCORES)


def evaluate():
    rows = [dict(r, eligible=int(r["eligible"]), p_request=float(r["p_request"]), p_fit=float(r["p_fit"]))
            for r in csv.DictReader(SCORES.open(encoding="utf-8"))]
    positives = sum(r["eligible"] for r in rows)
    print(f"pairs={len(rows)} eligible={positives} threads={len({r['thread_id'] for r in rows})}")
    for name, value in (("p_fit", lambda r: r["p_fit"]), ("p_request*p_fit", lambda r: r["p_request"] * r["p_fit"])):
        yes = [value(r) for r in rows if r["eligible"]]
        no = [value(r) for r in rows if not r["eligible"]]
        auc = sum((p > n) + 0.5 * (p == n) for p in yes for n in no) / (len(yes) * len(no))
        ranked = [r["eligible"] for r in sorted(rows, key=value, reverse=True)]
        chosen = [r for r in rows if value(r) >= 0.5]
        hits = sum(r["eligible"] for r in chosen)
        print(f"{name}: AUC={auc:.3f} precision@10={sum(ranked[:10]) / 10:.2f} "
              f"threshold 0.5: selected={len(chosen)} precision={hits / max(1, len(chosen)):.2f} recall={hits / positives:.2f}")


if __name__ == "__main__":
    {"score": score, "evaluate": evaluate}[sys.argv[1] if len(sys.argv) > 1 else "evaluate"]()
