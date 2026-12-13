# Replay the decision, then change the history

These are hypothetical continuations. No author, permission holder or founder took these actions. Each pair shares day one. Run each row separately at 09:00 UTC. Apply changes in order, then inspect the day-four queue before taking action. “Keep” means leave a previously approved placement alone.

| Job and initial record | Day two | Day three | Day four input | Required action |
|---|---|---|---|---|
| Discover, case 8, Post Bridge, waiting on volume | Buyer chose another scheduler | Same request reposted | Same canonical link | Suppress |
| Same | Still choosing | Confirms modest volume and accepts $39 | Same canonical link | Resurface for review |
| Monitor, one seen Kagi thread, no outstanding question | Owner marked handled | Duplicate | Same thread ID | Suppress |
| Same | Owner marked handled | New untagged question requiring attention | Same thread ID | Notify once on the existing record |
| Showcase, exact quote Q and byline B live on approved site S only | Unchanged | Approval reaffirmed | Same placement ID | Keep |
| Same | Unchanged | Author withdraws | Same placement ID | Disable on S and check cached copies |

## Repeatable check

Cover columns two and three. For each pair write one unconditional action based on day one. Compare against both final cells. Even a perfect first answer must miss at least one branch per pair. Randomness cannot guarantee both. A generated script, reminder or decision tree needs later execution and access. This does not preclude a prompt that **sets up** that execution.

Now reveal the columns in sequence. Use one sheet row per product and thread or per quote, byline and destination. In C and E retain the same fields as D. Mark closed choices terminal until reopened. Keep a pending flag for material unresolved changes. Duplicate input leaves flags alone. A withdrawal clears approval and queues removal. At day four read the flags, then mark handled only after action. A new question can reopen a handled conversation. A tagged thanks adds a mention only. A choice request naming the brand adds a second label on the same record. A presentation-only grant never sets the website flag.

From the repository root run this small truth-table check with Python 3. It tests the rules above against the last column. It does not parse real messages, test a model or change a website.

```python
pairs = [
    ("waiting", ("chosen","duplicate"), ("open","fits"), ("suppress","review")),
    ("seen", ("handled","duplicate"), ("handled","question"), ("suppress","notify")),
    ("approved", ("same","approved"), ("same","withdrawn"), ("keep","disable")),
]
def decide(start, events):
    state = start
    for event in events:
        if event not in ("duplicate","same"):
            state = event
    return {"chosen":"suppress","fits":"review","handled":"suppress",
            "question":"notify","approved":"keep","withdrawn":"disable"}[state]
for start,left,right,expected in pairs:
    assert expected[0] != expected[1]
    assert tuple(decide(start, events) for events in (left,right)) == expected
    print(start, expected)
```

With only day four's ID, even a daily rerun cannot separate either history. Giving it the full accessible history each time restores the distinction without internal memory. Removing the private withdrawal from the inputs breaks the guarantee for every method, including E. A daily poll can also miss a short-lived opportunity between checks. Notification does not establish removal, delivery or timely response.
