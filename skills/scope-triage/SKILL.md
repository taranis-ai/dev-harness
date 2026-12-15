---
name: scope-triage
description: Triage review feedback, identify blockers and check existing issues before drafting follow-ups.
---

# Decide what needs action

What breaks if we do nothing? Check each finding against the change's goal
and current code. Assume good-faith analysts. Judge the failure independently
of the proposed solution. A real bug may need one deletion.

- `drop` preferences, speculative edge cases, duplicate or resolved concerns
  and accepted tradeoffs. Never turn optional cleanup into a ticket.
- `fix_now` only for a demonstrated critical failure or material analyst
  impact introduced here or preventing the stated goal. Cite existing issues
  even when the blocker must be fixed here.
- `follow_up_issue` only for a distinct, consequential problem worth fixing
  independently.

Before drafting, compare symptoms and causes across PR discussion, linked,
open and recently closed issues, broader tickets and other drafts. Search
alternate wording read-only if tracker data isn't supplied. Drop tracked
follow-ups and cite the issue. Respect deliberate closures. Skip drafts if
lookup fails or overlap is unclear. Group related findings under one title
with impact and expected behavior.

Stay read-only. Never invent findings or publish. Recommend a split only for
material risk. Use the supplied schema with one decision per finding. Otherwise
summarize blockers and verified drafts only. **ACCEPT** when the review is
complete and nothing blocks shipment.
