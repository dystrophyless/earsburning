# Can ChatGPT find these conversations from a URL alone?

14 December 2026 local time · [Issue #11](https://github.com/dystrophyless/earsburning/issues/11) · [Prompt A](protocol.md) · [Returned URLs](chatgpt.csv)

**Yes for some real requests.** A free signed-out ChatGPT session found a restaurant group replacing its scheduler and a creator struggling to publish finished videos. Neither had a confirmed fit under our earlier screen. The same search for Repurpose.io missed a particularly relevant native publishing workflow. A generic list of discussions is a weak reason to subscribe.

## Runs

Use fresh Chrome contexts at chatgpt.com, no account, one message each. Substitute only the product URL into A. No upload, prior chat, archive, query list or follow-up. Default web interface, backend model unknown. An initial locator timeout sent nothing. Count all five subsequent submissions. Times below are UTC on 13 December. Input measures automated insertion through Enter or click, excluding navigation and template preparation. Processing is the UI's displayed duration, not end-to-end latency.

| Start | Product | Input | UI processing | Reported opportunities |
|---|---|---:|---:|---|
| 22:30:21 | Post Bridge | 0.17 s | 38 s | Four including AI drafts for six accounts, restaurant, frequent creator and agent builder |
| 22:32:02 | Repurpose.io | 0.88 s | 23 s | One conditional restaurant lead, two exclusions |
| 22:32:55 | Post Bridge | 0.88 s | 25 s | Two including a budget-sensitive founder and the restaurant |
| 22:33:58 | Repurpose.io | 0.89 s | 21 s | Zero, five exclusion links |
| 22:34:45 | Post Bridge | 0.89 s | 37 s | Two recommendations, one watch, seven exclusion links |

The original answer captures retained only trailing text and missed embedded link targets. The first run waited about 191 seconds because the completion selector failed. Do not infer missing links in the UI. The [six-account AI workflow](../publishing-alerts/screen.csv) resembles case 20. Its identity is unconfirmed. Do not pool or score those first three runs by ID.

For the last two fresh runs append exactly this formatting request to A, separated by a space.

> Print each discussion URL as plain text in a fenced code block with its date and verdict so I can copy it. Include the URLs of excluded examples too.

The change may affect retrieval. The CSV transcribes the visible URL blocks, including month-only precision for one date. No full transcripts were retained. Fourteen of fifteen public pages returned matching discussion topics through web retrieval. The ModSupport link was inaccessible. Relative timestamps in indexed copies cannot verify exact dates or whether anyone was still choosing at submission time.

## Check against the earlier screen

Use [screen.csv](../publishing-alerts/screen.csv) cases 13–22, the ten requests dated 7–12 December UTC. These complete days overlap both the archive and the rolling week. Omit 6 December because hours are missing and 13 December because the archive ends on the 12th. ChatGPT described its window as 7–14 December. This retrospective intersection is a diagnostic, with no assumption of identical indexing or continued eligibility.

| Post Bridge output | Archive | What the source supports |
|---|---|---|
| [Strong](https://www.reddit.com/r/SocialMediaManagers/comments/1yh16of/reccs_on_scheduling_platforms_that_actually_work/) | 19 · check · Dec 9 | Ten restaurant accounts and problems with Plann. Account capacity alone cannot verify compression, audio pairing or video reliability. |
| [Good](https://www.reddit.com/r/socialmedia/comments/1yi258n/how_do_content_creators_manage_posting_so/) | 21 · check · Dec 11 | Finished videos and frequent posting. The author also needs captions and limited access and considers hiring. |
| [Watch](https://www.reddit.com/r/SocialMediaManagers/comments/1yg9qxr/what_do_you_use_to_schedule_social_media_posts_etc/) | 18 · check · Dec 8 | Feed preview matters. Holding this case makes sense. |

ChatGPT dated both cases 21 and 18 December 14. Both were already in the archive before that date. These are two discrepancies among three matched IDs. Neither changes inclusion here.

The audited Post Bridge output omitted both earlier reviews — [affordable Facebook and Instagram automation](https://www.reddit.com/r/appmarketing/comments/1yg24mm/social_media_tools/) and [AI drafts to calendar](https://www.reddit.com/r/GrowthHacking/comments/1yho3wh/what_social_media_scheduler_are_you_using_if_you/). Repurpose.io omitted its one review, [native TikTok and Instagram to other networks](https://www.reddit.com/r/automation/comments/1yfefwp/crosspost_automatically_when_i_publish_in_the/). That author wants to preserve native effects. Verify formats and delay. ChatGPT did find and correctly separate a [same-account recycling request](https://www.reddit.com/r/GrowthHacking/comments/1yflun9/any_repurposeio_alternative_that_reposts_old/) from cross-platform distribution.

Run from `docs/product` with Python 3.

```python
import csv
def read(name):
    with open(name, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))
archive = {r["post_id"]:r for r in read("publishing-alerts/screen.csv")
           if "2026-12-07" <= r["date_utc"] <= "2026-12-12"}
out = read("kill-the-prompt/chatgpt.csv")
assert len(archive)==10 and len(out)==15
for product in ("post_bridge","repurpose"):
    found = {r["url"].split("/comments/")[1].split("/")[0]:r
             for r in out if r["product"]==product}
    print(product, [(r["case"],found[k]["verdict"],r[product],
                     found[k]["reported_date"]==r["date_utc"])
                    for k,r in archive.items() if k in found])
    print("absent reviews", [r["case"] for k,r in archive.items()
                             if r[product]=="review" and k not in found])
```

Zero of three prior review pairs resurfaced by ID in the two formatting runs. This is neither market recall nor a win for earsburning. The archive used four searches, human screening and a different capture time. A check can still be valuable. No founder judged these results. Before building, test whether fresh alerts beat repeated free searches at equal review time on opportunities founders would actually answer.
