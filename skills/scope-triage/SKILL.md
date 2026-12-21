---
name: scope-triage
description: Triage review feedback, identify blockers and check existing issues before drafting follow-ups.
---

# Decide what needs action

What breaks if we do nothing? Check each finding against the change's goal,
project context, and current code. Judge the failure independently of the
proposed solution. A real bug may need one deletion.

- `drop` out-of-scope or pre-existing issues in untouched code, preferences,
  speculative edge cases, duplicate or resolved concerns, and accepted
  tradeoffs. For open review requests, identify the duplicate or explain
  why the request is invalid, already addressed, an explicit tradeoff or
  outside the PR scope. Never turn optional cleanup into a ticket.
- `fix_now` for valid, unresolved requests from inline threads and review
  summaries within the PR scope, including minor defects and documented
  project rules. For independently discovered findings, require a demonstrated
  critical failure or material user impact **introduced by this diff** or
  preventing the stated goal. Cite existing issues even when the change
  must be fixed here.
- `follow_up_issue` leave empty by default. Only draft one for a severe,
  distinct, untracked bug (such as data loss or security exposure) discovered
  during the review that cannot be fixed here.

Before drafting, compare symptoms and causes across PR discussion, linked,
open and recently closed issues, broader tickets and other drafts. Search
alternate wording read-only if tracker data isn't supplied. Drop tracked
follow-ups and cite the issue. Respect deliberate closures. Skip drafts if
lookup fails or overlap is unclear. Group findings only when they describe
the same problem and share a resolution. Keep independently fixable problems
separate even if they affect the same component.

Stay read-only. Never invent findings or publish. Recommend a split only for
material risk. Use the supplied schema with one decision per finding. Otherwise
summarize blockers and verified drafts only. **ACCEPT** when the review is
complete and nothing blocks shipment.

## Write follow-ups for someone who missed the review

Name the observable problem or desired outcome in the title. In the body,
introduce the affected workflow and explain unfamiliar terms as they arise.
Show what happens, who it affects, why it matters and what should happen
instead. Use a concrete scenario when it helps. A few sentences can cover
a simple bug. Use headings for longer explanations.

Distinguish observed behavior from possible consequences. Never invent
steps or evidence. Put optional implementation suggestions last. Link
relevant PRs, issues or code when available, but explain the problem in
the draft itself. Omit finding numbers and internal review terminology.

**Before** — Invalidate the export cache on rename.

**After** — Exported reports still show the old project name

> When a project owner renames a project, the dashboard shows the new
> name but the next report download still shows the old one. Readers may
> mistake it for a different project. Reports downloaded after a rename
> should use the current name.

Before returning each draft, read just its title and body. Could a new
contributor explain the problem, its impact and the expected outcome
without opening a link or reading the review? Fill any gaps using the
available evidence.
