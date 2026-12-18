# earsburning privacy policy

Effective 18 December 2026. Contact: privacy@earsburning.app

earsburning helps software teams find public conversations where people ask for a tool like theirs. This policy explains what we collect, why, who processes it and how to delete it.

## What we collect

| Data | Source | Purpose |
| --- | --- | --- |
| Email address and a salted password hash | You, at sign-up | Sign-in and one-time verification codes |
| Session cookie `eb_session` (7 days, HttpOnly) | Our server | Keeping you signed in. We use no advertising or tracking cookies. |
| Product profile: product name, website URL, description, search phrases, competitors and communities | You, during onboarding | Searching for relevant conversations |
| Feed decisions: pass, watch, ready, replied and pass reasons | You, in the feed | Showing your progress and improving ranking for your account |
| Public posts that match your phrases: post ID, text, link, time and the matched phrase | Hacker News, Reddit, Stack Exchange, Lemmy, Threads and X through their public or official APIs | Showing your feed |
| Landing page visits: page path, time, browser user agent and a random visit ID | Your browser | Measuring interest in the product. We do not store IP addresses in these events. |
| Service logs and performance metrics | Our server | Security, troubleshooting and reliability |

We do not collect profiles of the people who wrote public posts. For Threads and X we keep only the post fields listed above, not usernames, followers or media.

## How we use Threads and X data

We search Threads and X with the official APIs for the phrases you saved. A post is kept only when its text contains one of your phrases. You see it in your private feed with a link to the original. earsburning never posts, replies, likes or sends messages on Threads, X or any other platform. Data from these platforms is not sold, shared with other customers or used to train models.

## Who processes data for us

- Amazon Web Services (Frankfurt, eu-central-1): hosting, database, logs.
- Resend: sending verification emails.
- Anthropic: optional drafting of your product profile from the website and description you enter. Only that text is sent.
- Meta (Threads API) and X Corp. (X API): receive our search phrases when we search their public posts.

## Retention

- Account, profile and decisions: until you delete your account.
- Collected posts: replaced on each refresh of your feed and removed when you change your phrases or delete your account.
- Service logs: 14 days. Database backups: 7 days. Landing visit events: kept until the pilot measurement ends, at most 12 months.

## Your rights and deletion

You can ask for a copy, correction or deletion of your data at any time. Follow the [data deletion instructions](data-deletion.md). We answer within 30 days.

## Security

Traffic uses HTTPS. Passwords are stored only as salted hashes. API tokens for third-party platforms are kept in AWS Secrets Manager and are never shown to users.

## Children

earsburning is a business tool and is not intended for anyone under 16.

## Changes

We will update the effective date above and describe material changes on this page.
