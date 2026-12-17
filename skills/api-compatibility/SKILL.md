---
name: api-compatibility
description: Review API or schema changes for compatibility with supported callers.
---

# Check API compatibility

Start with the supported contract and actual callers. Trace changed values
through the worker, client or template. Consider mixed versions only when
they run together. Check discussion and issues for deliberate changes.

If existing callers work, **ACCEPT**. Skip hypothetical clients, pre-existing
inconsistencies in untouched code, and harmless differences. Report only a
broken critical integration or material impact on an analyst in ordinary use
**caused by the diff**. Cite the file and line, caller, value and failure.

First ask whether keeping the original field or removing a conversion solves
the problem. Add a compatibility layer only when real callers need both forms.
Use the requested format. State any essential missing evidence. Stay read-only
and never publish feedback or issues.
