# Dev Harness

A CLI-first, IDE-independent harness for running parallel reviews through the
coding-agent tools developers already use. Editor integrations may call the
CLI, but are not part of the core architecture.

The local prototype uses LangGraph to run provider-independent Markdown agents
through Codex or Claude Code. It uses each tool's existing authentication and
writes reports outside the repository under review. It does not require an API
key, server or database.

## Start

Install uv and authenticate Codex (`codex login`) or Claude Code using its
normal login flow. From this directory:

```sh
uv sync
uv tool install --editable .
harness doctor
cd /path/to/taranis-ai
harness info
harness review --provider codex
```

Use `--repo /path/to/repo` from anywhere, or `--base origin/main` to override
the base. Generic repositories default to `origin/main`. No changes are pushed
or committed. The editable installation must retain this checkout because it
loads configuration from it.

## Personal configuration

Create `~/.config/dev-harness/config.yaml` (or use XDG_CONFIG_HOME):

```yaml
default_provider: codex
timeout: 1800
agents:
  security: claude
```

Remove the `agents` override if you only have one provider. CLI `--provider`
overrides all roles. Reports live under `~/.local/state/dev-harness` (or
`XDG_STATE_HOME`). Run from any terminal or IDE task.

## Repository profiles

Profiles under `projects/` select repository-specific context from normalized
Git remote URLs. Configure only facts that improve every review: the canonical
remote, base branch and short architectural context.

```yaml
git_remotes:
  - github.com/example/project
base: origin/main
context: >-
  Describe the stack and the cross-cutting constraints reviewers must know.
```

Repositories without a matching profile use the generic defaults. Agent prompts
live under `agents/`; `workflows/review.yaml` selects which ones run. Keep both
shared and provider-independent.

## Next steps

1. Create the personal configuration above and choose one default provider.
2. Confirm `harness info` recognizes the Taranis AI checkout and its base branch.
3. Run one review on a small real feature branch and inspect the individual and
   combined reports.
4. Adjust the shared agent prompts and project context from that evidence.
5. Only then add structured findings and a lead reviewer to consolidate them.

Checkpointing, automated fix loops, worktree isolation and editor integrations
can wait until the basic review workflow is useful and reliable.

## Scope and limitations

The graph runs three independent reviewers and concatenates their reports; there
is no AI deduplication, structured finding schema, checkpointing or automated
fixing yet. Reviews include tracked staged, unstaged and branch changes relative
to the merge base, but not untracked files. Keep the checkout stable while a
review runs.

Large diffs may exceed OS argument limits; a later version should stream prompts
through stdin. Codex requests a read-only sandbox. Claude restricts built-in
tools, but this is not OS-level isolation, and local plugins, hooks or MCP
configuration may affect behavior. Only use trusted repositories and agent
configurations, and verify effective permissions before use. Source and private
prompts may be transmitted to the selected provider. Existing subscription
eligibility and limits apply. No API keys are managed by the harness. This
prototype has not been tested with live agents. Do not treat its output as a
merge gate.
