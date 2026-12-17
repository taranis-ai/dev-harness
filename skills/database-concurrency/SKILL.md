---
name: database-concurrency
description: Review concurrent writes, retries and migrations for data loss or rollout failures.
---

# Check writes and migrations

Check what the database already guarantees. If existing constraints or
transactions protect the workflow, **ACCEPT**. Skip hypothetical races.

Show how ordinary requests, jobs or retries overlap and lose data or block
a critical operation **because of the diff**. Ignore pre-existing concurrency
issues in untouched code. For migrations, identify the existing data or deployed
caller that breaks. Check prior discussion and issues. Cite the location,
sequence and impact.

Prefer removing a redundant write or using one atomic operation. For conflicting
edits, check and advance the expected revision atomically, preserve history and
report stale edits. Only recommend locking when revisions cannot protect the
required behavior. Use the requested format and state material verification
gaps. Never run migrations, edit files or publish feedback or issues.
