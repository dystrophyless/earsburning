UI: none

# Plan for #379: deploy in Mumbai

## Approach

This changes settings and documents only. It adds no code paths, workflows or provider upgrade.

For sign-in, the guide uses `aws login`, then hands Terraform the session's temporary credentials:

```powershell
aws login --profile earsburning
aws configure export-credentials --profile earsburning --format powershell | Invoke-Expression
```

```sh
eval "$(aws configure export-credentials --profile earsburning --format env)"
```

AWS says external tools [may not be supported](https://docs.aws.amazon.com/accounts/latest/reference/connect-ai-coding-tool.html) by the new sign-in, so the guide does not rely on Terraform reading the session itself. No long-lived key is created.

## Files

| File | Change |
| --- | --- |
| `infra/server/aws/main.tf` | Default region `ap-south-1`; bundle `small_3_1` |
| `infra/server/aws/tests/server.tftest.hcl` | With no region given, assert region `ap-south-1`, zone `ap-south-1a`, `ubuntu_24_04`, `small_3_1` |
| `infra/server/backup.env.example` | `AWS_DEFAULT_REGION=ap-south-1` |
| `infra/server/test_release.py` | Update the region fixtures; add one assertion that the example file's default is `ap-south-1` |
| `infra/server/test_backup.py`, `test_stack.py` | Update the region fixtures |
| `docs/infra/server.md` | See below |
| `README.md`, `docs/specs/ARCHITECTURE.md` | Mumbai (`ap-south-1`), `small_3_1` |
| `docs/legal/privacy.md` | "Amazon Web Services (Mumbai, ap-south-1)"; effective 26 December 2026 |
| `docs/HANDOFF.md` | In the single-server row: Mumbai, `small_3_1`, Free plan and `aws login` instead of "paid AWS plan" |
| `docs/adr/0025-production-on-one-lightsail-server.md` | Edit below |

## Server guide changes

- **Introduction and cost:** Mumbai and `small_3_1`.
- **Section 1, account and sign-in:**
  - Account signed in with AWS Builder ID; only `ap-south-1` is allowed.
  - AWS CLI 2.32.0 or later, `aws login`, then the export command above in the same terminal as Terraform.
  - The exported credentials are short-lived: run the export again if Terraform reports they expired. Never save or paste them.
  - No root user and no administrator access key.
  - Free plan: when the credits or the term end, AWS closes the account, the site stops, and the server and backups become unreachable. Before then, upgrade, or download the latest database backup and keep a private copy of `terraform.tfstate`.
- **Sections 2 and 3:** default region `ap-south-1`; point to the sign-in step.
- **Section 8:** download a backup with `aws s3 cp s3://<bucket>/db/<file> . --profile earsburning --region ap-south-1`.
- **Section 10:** sign in and export again before applying.
- The backup user's key stays the only access key created.

## Interfaces and errors

No script, variable or file format changes. A region other than the allowed one is refused by AWS at apply time; `var.region` stays overridable as before.

## Risks

- The account may also refuse the backup user, its key, Object Lock or the budget. A preview does not prove these, so they show only at the first real creation and become a follow-up.
- On the Free plan, account closure can lose all production data.
- The preview criterion depends on the export step working with this kind of account.

## Verification by criterion

| # | How |
| --- | --- |
| 1 | `terraform test` in `infra/server/aws` |
| 2 | Assertion in `test_release.py` |
| 3 | `git grep -niE "frankfurt\|eu-central-1\|small_3_0"`. Remaining hits must be only history documents, presentation, dated product analyses, the changelog, earlier ADRs and specs, or test fixtures of the optional code and local load tests that do not describe production |
| 4 | Diff of `privacy.md`: only the provider line and date |
| 5–7 | Document review against the list above |
| 8 | Live: follow the guide, run `terraform init` and `terraform plan` with no apply. Record only the plan summary line, with no email, IP or account identifiers. It needs the owner's signed-in session |
| 9 | PR checks, including `server-stack` |
| 10 | Diff contains no workflow changes |

--- ADR: Edit ADR 0025 in place

No new ADR is needed. ADR 0025 is still marked `Proposed`, and only the region and bundle change.

- **Context**, add at the end: "The new account allows only `ap-south-1` and is on the Free plan (#379)."
- **Decision**, first bullet: "One 2 GB Lightsail instance (`small_3_1`) in Mumbai (`ap-south-1`) runs nginx, the app with in-process collection, PostgreSQL and certbot under Docker Compose."
- **Consequences**, add: "The Free plan closes the account when its credits or term end, unless upgraded first."
