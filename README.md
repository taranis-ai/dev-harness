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

## Review a GitHub pull request

Install GitHub CLI (`gh`) and authenticate with `gh auth login --hostname github.com`.

```sh
harness review --repo ~/code/taranis-ai --pr 1325
```

The harness fetches the PR from GitHub `origin` and compares it with the local
base ref from the project profile (`origin/master` for Taranis AI). Update that
ref with `git fetch origin` when needed, or select another ref with `--base`.
The PR runs in a detached worktree inside a unique report directory. If the
worktree path already exists, setup stops with an error. The harness removes its
worktree when the run exits and keeps the reports. If Git refuses cleanup, the
harness prints the path so you can inspect it.

Every PR reviewer receives the description, conversation, review submissions,
and inline comments and replies. The discussion includes each thread's resolved
and outdated status and is saved alongside the reports as `pr-discussion.json`.
Reviewers check earlier feedback against the current code. The run stops if
the discussion cannot be loaded or the fetched PR head has changed.

## Personal configuration

Create `~/.config/dev-harness/config.yaml` (or use XDG_CONFIG_HOME):

```yaml
default_provider: codex
timeout: 1800
agents:
  reviewer:
    model: gpt-6.2-astra
  security: claude
```

Each role can take a provider name or a mapping with `provider` and `model`.
Omit `provider` to use `default_provider`, and omit `model` to use the provider
CLI's configured model. If `--provider` switches a role to another provider,
that role uses the new provider's default model. Codex access settings such as
Daybreak are managed separately in Codex.

Reports live under `~/.local/state/dev-harness` (or `XDG_STATE_HOME`). The
combined report shows configured model overrides, and a failed role points to
its individual report for details. Run from any terminal or IDE task.

## Review reports

Each reviewer writes a Markdown report. In `review.md`, findings from different
reviewers with the same repository-relative file, line, and issue category are
shown once. The combined entry uses the highest-severity version and links to
each reviewer's evidence and recommendation. Findings with different locations
or categories stay separate, as do ambiguous matches where a reviewer reports
multiple findings with the same key. If a reviewer sends an unstructured
response, the combined report includes its text under that reviewer's result.

For PR reviews, open `github-inline.md` when the CLI prints its path. Follow
each location link to **Files changed**, click the **+** on that line, and paste
the comment beneath the link. Add the comments to a pending review so coworkers
can resolve each thread independently. Paste any **Review body** section into
the review summary when submitting. The harness writes this draft when at least
one finding matches a right-side line in GitHub's diff for the reviewed head.

`github-review.md` contains all deduplicated findings as a single pasteable
review and links to the source lines at the reviewed commit.
Keep `review.md` for local references, reviewer summaries, and diagnostics.
The harness writes a draft when there are structured findings or when every
reviewer confirms an empty findings list.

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

Checkpointing, automated fix loops and editor integrations can wait until the
basic review workflow is useful and reliable.

## Scope and limitations

The graph runs three independent reviewers and consolidates their findings
locally. Reviews include tracked staged, unstaged and branch changes relative
to the merge base, but not untracked files. Keep the checkout stable while a
review runs.

Prompts and diffs are streamed to providers through stdin. Codex requests a
read-only sandbox. Claude restricts built-in tools, but this is not OS-level
isolation, and local plugins, hooks or MCP configuration may affect behavior.
Only use trusted repositories and agent configurations, and verify effective
permissions before use. Source, PR discussion and private prompts may be
transmitted to the selected provider. Existing subscription eligibility and
limits apply. No API keys are managed by the harness. Do not treat its output
as a merge gate.
