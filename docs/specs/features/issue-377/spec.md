# Move production to one low-cost Lightsail server

## Goal

Founders visiting earsburning.app cannot use the product: the domain does not resolve because the old AWS account is lost. The owner needs production back on a new AWS account at the lowest practical cost. When done, a founder can open https://earsburning.app, sign up with an emailed code, set up a product with AI drafts, see a feed from Hacker News, Stack Exchange and Lemmy, and sign in again later. It all runs on one small server with daily off-server backups, the ended pricing experiment records nothing, and the repository no longer deploys or describes the old setup as current.

## Acceptance criteria

Criteria marked **(live)** are checked on the real server and domain.

- [ ] **(live)** `https://earsburning.app/` serves the landing page with a certificate that a standard browser trusts.
- [ ] **(live)** HTTP requests and requests for `www.earsburning.app` redirect permanently to `https://earsburning.app`, connections below TLS 1.2 are refused, and HTTPS responses send HSTS.
- [ ] The certificate renews without manual action, shown by a successful renewal rehearsal.
- [ ] **(live)** A new visitor can sign up with a code received by email, complete onboarding, reach the feed, sign out and sign in again.
- [ ] **(live)** Onboarding produces an AI-drafted product profile and competitor suggestions, and a post in the feed offers an AI reply draft.
- [ ] **(live)** A saved product receives feed items from the free sources, both after saving and on the later scheduled refresh, with no Reddit, social or payment keys configured.
- [ ] If the AI service fails or returns an error, the founder can still finish onboarding by hand and sees an error message in place of a draft.
- [ ] A release with the email key, sender address or AI key missing stops with a clear message and leaves the running version unchanged; sign-up never silently falls back to registration without an emailed code.
- [ ] The existing limits on sign-up, sign-in and emailed codes count each visitor's real address, and a forwarding header sent by the visitor does not change which address is counted.
- [ ] The health address answers 200 only when the app can reach its database, and answers with an error when the database is stopped.
- [ ] The landing page looks and is laid out as before, and no visit, click or plan choice on it is sent or stored.
- [ ] The plan window on the landing page no longer says that interest is confirmed or recorded, and no text asks the visitor to reply to an invitation.
- [ ] An old invitation link opens the normal landing page without an error, and the former event address records nothing.
- [ ] The pilot results state that counting ended before 31 December 2026 because the old data is unreachable, and use only figures already recorded in the repository.
- [ ] Only web traffic on ports 80 and 443 is open to everyone; administrative access is restricted, and the database and internal services cannot be reached from the internet.
- [ ] After a server reboot the site, the database, scheduled collection and backups resume without manual action.
- [ ] Accounts and products survive a release and a reboot.
- [ ] A database backup is created every day, stored privately and encrypted outside the server, and kept for 14 days.
- [ ] The credential kept on the server for backups cannot delete or irreversibly overwrite earlier backups and gives no other access to the AWS account.
- [ ] A backup restored into an empty database, following the written steps, yields a working app where an account from before the backup can sign in.
- [ ] **(live)** The owner receives a message when the site is unreachable from outside, and another when it recovers, through a free external monitor.
- [ ] The owner receives a message when a day passes without a successful backup.
- [ ] **(live)** An AWS budget alert for $20 of monthly spend, counted before credits, is configured with the owner's email, and the owner has received a test budget email from a temporary lower threshold.
- [ ] Application and server logs are capped in size, so continued logging cannot fill the disk.
- [ ] Logs contain no passwords, emailed codes, session tokens or service keys.
- [ ] Production changes only after an explicit owner action or approval; merging to `main` alone deploys nothing.
- [ ] A release applies forward-only database changes before the new version starts, and stops without switching versions if they fail.
- [ ] A release whose new version fails its health check leaves or restores the previous version and reports the failure.
- [ ] **(live)** Mail to `privacy@earsburning.app` reaches the owner's mailbox, and mail to an unused address does not.
- [ ] **(live)** Sign-up code emails pass SPF or DKIM together with DMARC, checked in the headers of a received message.
- [ ] No automated run in the repository signs in to, plans against or deploys to the old AWS setup, on pull request, push or manual start.
- [ ] The old setup's infrastructure definitions, AWS-only functions, standing and temporary DEV, and cloud load-test stand are removed, together with tests that cover only them.
- [ ] The checks that still apply to the new setup (secret scanning, code security scanning, image vulnerability scanning, application and browser tests) run and pass on the pull request.
- [ ] Current documentation describes only the new server, including setup from an empty account, release, rollback, restore and monthly cost; earlier proofs, drill reports and decisions remain and are marked as history.

## Out of scope

- Recovering or importing old accounts, feeds or experiment data.
- Reddit and social collection, the paid scraping service, payments and subscriptions, and the fit-check percentage.
- A cloud DEV or preview environment, including the DEV preview link in phone messages.
- The `app.`, `api.`, `obs.` and `dev.` addresses, and the test mailbox on `test.earsburning.app`.
- A load balancer, web application firewall, managed database, automatic scaling, standby server or release with guaranteed zero downtime.
- Trace collection, dashboards, the AI on-call responder, failure drills and cloud load testing.
- Any change to the landing page's design or layout, or to the app's screens.
- Removing optional AWS support inside the application that the new server does not switch on.
- The earlier landing experiment and the local load tests.
- Deleting anything in the old AWS account.

## Constraints

- One AWS Lightsail instance of about 2 GB (about $12 a month) runs Docker Compose with nginx, the app, background collection and PostgreSQL. HTTPS uses Let's Encrypt. Backups go to S3.
- Recurring AWS cost stays near $15 a month or less. Email and AI usage are billed by their providers and are not included.
- No paid service is added beyond the server, backup storage and the existing email and AI providers. A DNS service, if needed, must be free.
- Secrets never enter the repository, images, automated-run logs or command output shown in documentation. The owner enters them; the privacy mailbox address is never written into the repository.
- Creating cloud resources, changing DNS at Name.com, entering keys and each release need the owner's action or approval. Uncertain remote changes are checked before any retry.
- Recreating DNS must keep inbound privacy mail and outbound sign-up mail working (ADR 0023).
- The single server is an accepted risk: it can have short downtime during releases, and data written since the last backup can be lost if the server is lost.
- Decisions that this change replaces are superseded by a new decision record, not rewritten.
- Repository text uses role names only and keeps the product name in lowercase.
- Live criteria that wait for the owner leave the work partial; it is not reported as finished until they pass.

Track: standard
UI class: minor
