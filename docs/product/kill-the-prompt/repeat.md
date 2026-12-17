# What does a second search add?

14 December 2026 · [Issue #11](https://github.com/dystrophyless/earsburning/issues/11) · [First five scans](chatgpt.md)

**Stop here before building a paid discovery feed.** The two follow-up searches yielded no new recommendation we could substantiate. A free ledger handles exact repeats. The remaining question is whether someone will pay to catch a relevant change in time. Neither a same-evening search nor historical replay settles that question.

## Two additional signed-out ChatGPT searches

Both used fresh contexts on 13 December UTC, less than ten minutes after the respective [URL audits](chatgpt.csv). These are different checks, not a controlled comparison between products. No scheduled job ran.

**Post Bridge, 22:43:38, 0.89 s automated input.** Repeat the URL audit verbatim. Join the visible Reddit links by ID against the earlier output locally. The two featured results were the same [restaurant](https://www.reddit.com/r/SocialMediaManagers/comments/1yh16of/reccs_on_scheduling_platforms_that_actually_work/) and [photographer](https://www.reddit.com/r/SocialMediaManagers/comments/1yg9qxr/what_do_you_use_to_schedule_social_media_posts_etc/). The photographer moved from watch to secondary fit with the preview blocker still open. The date now matched December 8. A rank or date correction alone provides no evidence of changed buyer needs. The earlier creator recommendation disappeared. Ten of thirteen distinct captured IDs were new to this comparison, all excluded. The capture ends mid-summary. Counts cover visible links only.

**Repurpose.io, 22:42:40, 0.95 s automated input.** Append the following to [A](protocol.md) and supply only the five Repurpose.io IDs and prior ChatGPT verdicts in CSV order as comma-space separated ID=verdict pairs.

> This is a repeat scan. Read the previous Reddit ledger below. Suppress known IDs unless there is a material new development you can substantiate. Separately list any rediscovered IDs and why you suppressed or reopened them. Search beyond those threads. For new requests give a plain text URL, date and review/check/skip verdict with one reason. Keep the whole answer under 450 words. Previous ledger (ID=last verdict):

The answer retained the exclusions for 1yflun9, 1yawsq5, 1ydgqrz and 1yh8x92 and reported 1qa0g70 absent. Supplying IDs prevents independent verification of rediscovery. The new [podcast request](https://www.reddit.com/r/podcasting/comments/1yjcdre/looking_for_an_opus_clip_alternative_for_a_weekly/) concerned selecting and editing clips. ChatGPT advised skipping it. The author describes cutting clips again after poor selection. Distribution alone would leave that problem unresolved. Passing state explicitly tests instruction following, not autonomous memory.

## Thirty historical days

Replay the [22 requests](../publishing-alerts/README.md) as if each became visible on its recorded UTC day. Assume complete retrieval for a seven-day rolling search ending each day, fixed decisions and no updates. Use exactly the same inputs for a daily AI search with a ledger, a sheet and earsburning. All three reduce to the same set difference. The first column deliberately models a user rereading every unchanged result.

| Filter | Repeated card appearances including first sightings | Unique cards | Repeats suppressed | Days with additions |
|---|---:|---:|---:|---:|
| Category | 128 | 22 | 106 | 16 |
| Post Bridge review | 36 | 6 | 30 | 5 |
| Repurpose.io review | 20 | 3 | 17 | 3 |

A sheet or a date filter can already avoid most of this work under these assumptions. Real indexing lag may defeat a date filter. Pure ID suppression misses [material updates](replay.md). No alert delivery, minutes saved, precision or incremental revenue were measured.

**Alternative tools.** [OpenAI pricing](https://chatgpt.com/pricing/) listed scheduled tasks as unavailable on Free while [the help page](https://help.openai.com/en/articles/10291617-tasks-in-chatgpt) listed three active tasks for Free. Access remained unverified in signed-out sessions. [F5Bot](https://f5bot.com/tiers) listed five free keywords, ten daily hits per keyword, twenty daily alerts and up to two hours of delay. No account or email alerts were configured.

As a sensitivity check, five literal words in URL slugs match ten of the 22 posts including cases 8 and 20 for Post Bridge and 14 for Repurpose.io. This retrospective proxy excludes bodies and comments. It cannot measure F5Bot coverage. Keep the direct source link and a reason to reopen in a free sheet before paying for a new tool.

Run with Python 3 in `docs/product`.

```python
import csv
from datetime import date, timedelta
def read(path):
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))
rows = read("publishing-alerts/screen.csv")
requests = [r for r in read("problem-search/requests.csv") if r["product"]=="Post Bridge"]
assert len(rows)==len(requests)==22
assert all(r["url"]==q["url"] and r["date_utc"]==q["date_utc"] for r,q in zip(rows,requests))
days = [date(2026,11,13)+timedelta(days=i) for i in range(30)]
def feed(day):
    return [r for r in rows if 0 <= (day-date.fromisoformat(r["date_utc"])).days < 7]
for product in (None,"post_bridge","repurpose"):
    seen = set()
    total = active = 0
    for day in days:
        ids = {r["post_id"] for r in feed(day) if not product or r[product]=="review"}
        total += len(ids)
        active += bool(ids-seen)
        seen.update(ids)
    print(product,total,len(seen),total-len(seen),active)
for keyword in ("schedule","scheduler","scheduling","crosspost","repost"):
    hits = [r["case"] for r in rows if keyword in r["url"].rstrip("/").split("/")[-1].split("_")]
    print(keyword,hits)
prior = {r["url"].split("/comments/")[1].split("/")[0]
         for r in read("kill-the-prompt/chatgpt.csv") if r["product"]=="post_bridge"}
links = "1yh16of 1yg9qxr 1yhfqw0 1ye8xan 1w9miz8 1srgmvr 1vy8kl6 1ydc0u2 1ygmm3l 1yg8g7t 1yfrck0 1yfzep0 1yb2j3z".split()
print(len(set(links)-prior), set(links[:2])-prior)
```
