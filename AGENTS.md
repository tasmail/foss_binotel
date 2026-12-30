# AGENTS.md

Rules for AI coding agents and humans working in this repository. The app is the telephony part of item 8 of
`docs/roadmap-ukraine-gaps.md` in `tasmail/erpnext-infra`; the rules of that repository's `AGENTS.md` apply here too.

## Scope

The app connects Binotel with Frappe CRM v16 on top of its standard records: calls are `CRM Call Log`, users are `CRM
Telephony Agent` with one custom field, the button is a `CRM Form Script`. The only DocType is `Binotel Settings`. Do not add
a feature, a setting, a DocType or an endpoint without the owner's word.

## How work is done

1. **Analysis**, a written **plan** and its **independent review**.
2. **Implementation** on a branch, as a pull request; nothing is pushed to `main`.
3. The pull request is reviewed on its exact head by an independent reviewer; a later commit needs a new review.
4. **Merge** and **deploy** only on the owner's command, QA before production.

## Rules

- **English everywhere** in the repository. No AI attribution, no `Co-Authored-By`, no session links.
- **The webhooks are open to guests.** Every request passes `webhooks.is_allowed` first; a private address is never accepted,
  listed or not. "Who is calling" only reads.
- **No secrets and no personal data in logs**: an Error Log entry names the call id, never the key, a number or a name.
- **Fixtures are fiction**: numbers like `0670000001`, no real account, no recorded request with real data.
- Customer texts carry no technical detail beyond what the administrator must type.
- What is not tried with a real account is listed in the README under "Not confirmed yet".

## Code conventions

- Frappe and CRM v16, Python `>=3.10`, `dependencies = []`; tabs, line length 110 (`ruff format`).
- Commit messages: one imperative English sentence without a prefix.
- `foss_binotel/binotel_api/` never imports Frappe and has the unit tests; the rest runs in the integration job of CI.
- After a change of a form script or the custom field, edit `foss_binotel/fixtures/` (imported on install and migrate).
- Every visible text has a row in `uk.csv`, `ru.csv` and `de.csv`, unless Frappe or the CRM already translate it.
