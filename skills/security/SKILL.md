---
name: security
description: Review a diff or PR for concrete security regressions at trust boundaries.
---

# Review the trust boundary

Follow the project's documented trust boundaries. Untrusted inputs (such as
external data, uploads, or unauthenticated requests) can reach changed paths.
Trace the changed input through existing controls. If they already protect
the operation, **ACCEPT**. Skip redundant checks and generic hardening.

Report only a reachable, material exposure or unauthorized action **introduced
or exposed by the diff**. Ignore pre-existing issues in untouched code. Check
prior discussion and issues. Cite the file and line, input and consequence.
First consider removing unnecessary access or data, then reusing an existing
control. Preserve safeguards that still serve a purpose.

Use the requested format and flag material verification gaps. Keep secrets
private. Review source read-only. Never probe live systems, post or open issues.
