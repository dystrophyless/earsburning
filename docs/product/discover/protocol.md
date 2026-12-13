# Discover versus category search · frozen protocol

13 December 2026 · [Approved memo](../../memos/discover-search.md) · [Issue #9](https://github.com/dystrophyless/earsburning/issues/9)

**Question.** At the same reading limit, can a simple filter for intent and fit surface more live choices of tools? This offline proxy tests search only. No replies, generated comments, author profiling, paid access or collection of contact details.

## Archive and scope

Use the [public HN search API](https://hn.algolia.com/api) for a small read-only comparison on indexed Ask HN submissions. The [HN API](https://github.com/HackerNews/API) makes public items available for programmatic access. This does not establish rights for ongoing commercial use. Under [HN guidelines](https://news.ycombinator.com/newsguidelines.html) consider only threads allowing a helpful, disclosed, human response. No promotion or AI-generated reply is tested. Retain references and labels in the repo, omit post text and authors.

Take the last 30 complete UTC days, 13 Nov through 12 Dec 2026 inclusive. Query search_by_date with tags=ask_hn over [1794528000,1797120000), splitting into smaller time ranges for pagination. Verify all pages against reported counts and unique IDs. If incomplete, defer the conclusion. This is a comparison within that index. No assumption that deleted posts, comments, other platforms or other languages are covered. The dates overlap the earlier HN study, so this is exploratory.

## Cohort

Two developer categories chosen for varied ways of asking for a tool. Use five hosted offerings in each. These are product-fit proxies, including large vendors. No inference about team size. The table gives the supported tasks and ranking cues. Require affirmative evidence for any additional hard constraint or mark the pair uncertain. A request solely for an offline or self-hosted solution is outside this hosted comparison.

| Product | Verified use in this comparison | Fit cues (any) |
|---|---|---|
| [Cursor](https://cursor.com/product) | AI coding in an editor | editor, ide, cursor |
| [Zed](https://zed.dev/ai) | AI coding in an editor | editor, ide, zed |
| [Claude Code](https://code.claude.com/docs/en/overview) | Coding agent in the terminal | terminal, cli, claude code |
| [Codex](https://openai.com/codex/) | Coding agent for development tasks | agent, agents, codex |
| [GitHub Copilot](https://github.com/features/copilot) | Coding assistance for a GitHub workflow | github, copilot |
| [Render](https://render.com/docs/web-services) | Deploy a web service from Git | web service, web app, git, render |
| [Railway](https://docs.railway.com/platform) | Deploy an application as a service | service, deploy, railway |
| [Heroku](https://devcenter.heroku.com/articles/getting-started-with-nodejs) | Deploy a Node.js app | node, nodejs, heroku |
| [DigitalOcean App Platform](https://docs.digitalocean.com/products/app-platform/) | Managed app deployment from a repository or container | docker, container, git, digitalocean |
| [Koyeb](https://www.koyeb.com/docs/deploy) | Deploy a web application | deploy, web app, koyeb |

## Matching before any labels

Search title and body at submission, using the available snapshot. Remove HTML tags, decode entities, lowercase, normalize non-alphanumerics to spaces and match whole phrases. Each comma separates alternatives. Keep one submission per root ID. Treat the original question as the decision point, ignoring later answers unless the post itself records a completed choice.

- Coding terms — ai coding, coding agent, coding agents, ai code, ai assistant, ai editor, ai ide, cursor, copilot, codex, claude code, zed, windsurf, vibe coding, code assistant, coding assistant, coding assistants.
- Hosting terms — hosting, host, deploy, deployment, deploying, paas, web server, app platform, fly io, render, digitalocean, heroku, railway, koyeb, vercel, netlify, serverless.
- Choice cues — recommend, recommendations, recommendation, suggest, suggestions, alternative, alternatives, replace, replacement, switch, switching, looking for, best, which, what do you use, what are you using, where do you, anyone using, anyone tried, should i, how do you, better than, vs.
- Strong cues — recommend, recommendations, recommendation, suggestions, alternative, alternatives, replacement, looking for, which, should i, where do you.
- Extra task terms for Discover — coding: code completion, autocomplete, pair programmer, code generation, agentic coding, coding tool, coding tools, codebase. Hosting: run my app, run a web, publish my, container platform, vps, run docker, backend platform, web apps, web services.
- Exclusion cues for Discover — offline only, self hosted only, must be self hosted, local only, i built, we built, i launched, we launched.

**Ordinary search** requires a category term and a choice cue. Sort by newest first. **Discover** requires a category or extra task term and a choice cue, drops exclusions and requires either a strong cue or a product fit cue. Rank by 2 points for any strong cue, 1 for any fit cue and 1 for a category or extra task term in the title. Break ties by recency then descending ID for both methods. Neither method sees the labels. Keep at most 10 per product per method. Do not fill empty slots.

## Blind assessment and decision

Shuffle the union of product–root pairs with method, rank and score hidden. Judge a shared pair once. Require an explicit open choice of solution, fit to all stated requirements and room for a substantive non-promotional reply. Reject generic polls, tool troubleshooting, vendor pitches and retrospective comparisons. Uncertain cases count against precision. Store a short reason. The assessor knows the rules, so masking limits bias without eliminating it.

Count the first eligible date in each root, one root per product. Sum eligible pairs for lift and report distinct threads separately. Report precision as eligible divided by shown, undefined for zero shown. Continue only with ≥5 products having ≥3 eligible roots on distinct days, pooled Discover precision ≥70%, and ≥30% more eligible pairs than ordinary search. A zero baseline makes lift undefined. Report the absolute difference. Incomplete retrieval overrides a negative verdict. Keep the original sample even if empty.
