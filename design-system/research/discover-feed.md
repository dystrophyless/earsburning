# Discover as one feed: UX study

17 December 2026 · Issue #56 · Prepared for a design that the owner has not approved yet.

The owner rejected the three-column Discover prototype (sidebar, list and a
detail panel) and asked for a single feed of found posts in which Comment
opens an editor under the post. This note records what we looked at, what we
saw and what the feed adopts or rejects.

## Sources

| Source | What we used |
| --- | --- |
| [Bazzly demo, 8 June](https://youtu.be/yrZYlf1WX4g) (3:39) | Key frames reviewed by the independent design critic on 17 Dec 2026, the owner's two screenshots before and after pressing Comment, and our earlier notes in [Inside the Bazzly workflow](../../docs/product/bazzly-workflow/workflow.md) |
| [Bazzly help: finding and acting on opportunities](https://www.bazzly.ai/help/finding-and-acting-on-opportunities) | Card anatomy, Skip and Comment behaviour, tabs, stale-post banner (read 17 Dec 2026) |
| [Octolens docs](https://octolens.com/docs) and [Octolens 2 announcement](https://octolens.com/blog/introducing-octolens-2) | A mentions feed with saved views and delivery to Slack, email and webhooks |
| [F5Bot](https://f5bot.com/) | Keyword alerts by email; each alert is a link to the thread |
| Reddit and Hacker News reply boxes | Reply opens in place under the item being answered |
| Owner's screenshot of our prototype (commit 58a6d85) | The rejected three-column layout |

The Bazzly frames are third-party material. They are described here, not
copied into the repository.

## Observations

**Video review by the independent design critic** (Chrome, key frames of the demo):

| Time | Observed |
| --- | --- |
| [00:50–00:52](https://youtu.be/yrZYlf1WX4g?t=50) | One column. Community, author, age → title with a link → body → Show more on long posts → source badge, counts, classification, Skip and Comment. A green Match 95/94/90% at the top right. Tabs, sort and a stale-posts warning above the feed. |
| [00:53–00:54](https://youtu.be/yrZYlf1WX4g?t=53) | Comment opens an **empty** editor inside the card, under the actions. The next card moves down; the post stays above the field. Keyboard focus in the field cannot be confirmed from the frames. |
| [00:55–00:58](https://youtu.be/yrZYlf1WX4g?t=55) | Generation is a separate Draft reply action: a Drafting… spinner, then the text appears gradually. |
| [01:26](https://youtu.be/yrZYlf1WX4g?t=86), [01:49](https://youtu.be/yrZYlf1WX4g?t=109) | Go back / Add to queue, then a Reply Queue with Queued, Posted and Removed. Queuing does not confirm publication. |

Not confirmed in the viewed frames: pressing Skip or Show more, automatic movement to the next post, and any mobile interface.

**Bazzly, before Comment (≈00:52, owner's screenshot).** A sidebar of twelve destinations, then
one column of white cards on a gray page. Each card reads top to bottom:
community, author and age; title with an external-link icon; two to three
lines of the body with Show more; a footer with a source badge, upvote and
comment counts, a classification chip ("Is looking for a product like
yours"), then Skip and a dark Comment button on the right. A green "95% Match"
pill sits top right. Above the feed: tabs with counts, a sort menu and a
"stale opportunities" line.

**Bazzly, after Comment (owner's screenshot, about a second later).** The card grows in place. A text field with
a suggested reply appears directly under the footer, followed by Draft reply,
a settings icon and two posting buttons ("Post via my account", "Post via
high-karma account"). A toast confirms the generated reply. The next card is
pushed down; nothing else moves.

**Bazzly help.** Skip removes a card at once with no undo; only the bulk
"skip stale" action has a five-second undo. Comment "opens the composer
inline, directly beneath the card". Match colour is green, orange or red by
percentage. Posting options include a paid warmed-up account and paid
upvotes.

**Octolens and F5Bot.** Both treat results as a stream: a feed or an email of
links. The unit is the mention, and the action happens at the source.

**Reddit and Hacker News.** Founders already answer in these places; the reply
box opening in place under the text is the pattern they know.

**Our rejected prototype.** The list and the detail repeat the same post, so
the eye moves between two places to make one decision. The selected-row ink
stripe, the segmented tabs, the bordered product select and three to four
badges per row look like a component kit rather than a reading tool. The
evidence table and posting facts sit above the post, so the post itself is
the fourth thing read.

## What the feed adopts

1. **One column, the post as the unit.** No second panel. Reading, deciding and
   writing happen on the same card.
2. **Source and essence first.** Community, author and age; the title; the
   first lines of the post. One plain sentence says what the person needs and
   whether the product covers it.
3. **Details on request.** Requirements with evidence, activity and where the
   reply would go open under the card only when asked.
4. **Comment opens the editor under the post; drafting is a separate action.** Focus goes to the field; Suggest a draft never replaces typed text without asking. Hiding
   it keeps the draft and the reader's place in the feed, and returns focus to
   Comment, which then reads "Continue draft".
5. **Skip and Save next to Comment,** both with Undo, unlike Bazzly's single
   skip.

## What the feed rejects

- **Match percentages and coloured scores.** The evidence does not support a
  calibrated probability (design review, Pass 4). The fit sentence states facts.
- **Classification chips, source badges and vote counts in the footer.** One
  activity line replaces them; nothing is a badge unless it changes a decision.
- **Paid or provider posting, upvotes and "Post via my account" before a
  connection exists.** No source or posting connection is cleared. The editor
  says the founder posts in the thread themselves and offers Copy and open,
  then Mark as replied.
- **Bazzly's brand, wording and layout details.** earsburning keeps its own
  tokens, Inter, the burn-red activity dot and calm copy.

## Open questions for the owner

- Whether the feed should be ordered by newest or by fit once real data exists.
- Whether posting from earsburning should ever appear; today it is out of scope.
