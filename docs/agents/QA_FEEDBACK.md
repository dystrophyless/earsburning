# Managed QA evidence and recovery

The managed earsburning runner records Intake against the Issue fingerprint,
the accepted plan and consistency review, and the verified sessions for each
completed Dev wave. An approving QA session must be independent of those
sessions. Its evidence includes one passing row for every criterion and at
least one successful independent check. The runner compares the reviewed
digest with a fresh candidate snapshot before allowing delivery. Delivery
binds the reviewed file set to the commit it publishes. A newer Dev wave
invalidates the previous QA approval.

Each failed QA round records one comment on its originating Issue before the
runner reopens any tasks or escalates. The comment identifies the round, the
failed original criteria when available, the check statuses, and the next
action. Public comments may include criterion wording from the original Issue.
If the Issue delegates criteria to the accepted specification, the comment uses
criterion numbers and fixed finding descriptions. Dev still receives the
delegated criteria and QA findings internally. The runner excludes agent output
and command arguments from comments. A retry uses a fresh QA session and
requires a candidate digest that differs from the failed round.

The private journal stores the round identity and intended transition before
posting. If the runner is interrupted or the write outcome is uncertain,
resume checks the original Issue for the stable comment marker before
continuing. A verified marker completes the saved transition once. A confirmed
rejection can permit one further post after a fresh comment lookup. An
uncertain outcome with no verified marker remains blocked for the operator to
reconcile. Inspect the existing Issue and the private trace before taking
action. Continue on the original Issue, branch and PR when they already
exist. Retiring an interrupted QA node records a failure to report on resume.

Offline proof uses an in-process comment transport. The fake GitHub regression
tests exercise transitions and recovery without touching GitHub.
Manually opened PRs use the separate required GitHub check. Review the
existing PR and its actual verification records when assessing older work.
