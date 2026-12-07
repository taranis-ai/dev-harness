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

## Resume a review or follow up after fixes

Each review prints a run ID before starting the providers. If a reviewer fails
or the process stops, you can resume from any directory.

```sh
harness resume <run-id>
```

The harness saves each completed role immediately. Resume retries failed or
unfinished roles and rebuilds the combined report in the same directory.
It compares the current HEAD, tracked diff, review prompts, PR discussion, and
each role's provider, model and access mode with the saved inputs before reusing a
result. If an interrupted PR run leaves a worktree behind, resume uses a fresh
checkout and preserves the earlier worktree for inspection. A follow-up
reviews changes made since the saved run.

```sh
harness review --follow-up <run-id>
```

A follow-up runs a fresh review against the original repository and base.
For a PR it fetches the latest pushed head and discussion. For a local checkout
it includes tracked uncommitted edits. Each previous structured finding goes to
one reviewer for an evidence-backed assessment. Open `review.md` to see which
findings are addressed, still open, or unverified, followed by new findings.
A further follow-up carries open and unverified findings forward. The earlier
run keeps its reports. Both commands run without questions.

Each run directory holds its input fingerprint in `checkpoint.sqlite3` and
the role results in `checkpoints/`. A follow-up can use the completed portion of
an interrupted run. Earlier Markdown-only runs lack the saved inputs and
structured results these commands require. Start a fresh review to establish a
checkpoint for that branch or PR.

## Personal configuration

Create `~/.config/dev-harness/config.yaml` (or use XDG_CONFIG_HOME):

```yaml
default_provider: codex
timeout: 1800
agents:
  reviewer:
    model: gpt-6.2-astra
  security:
    provider: codex
    model: gpt-5.6-sol
    daybreak: true
```

Each role can take a provider name or a mapping with `provider` and `model`.
Omit `provider` to use `default_provider`, and omit `model` to use the provider
CLI's configured model. Set `daybreak: true` on the Codex `security` role to
request Daybreak Blue using your existing account access. Every other Codex
reviewer explicitly requests standard access. Switching a role to another
provider with `--provider` selects that provider's default model. A switch
to Codex uses standard access.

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
Git remote URLs. They define the canonical remote, base branch, architectural
context and the paths that activate specialist reviewers.

```yaml
git_remotes:
  - github.com/example/project
base: origin/main
context: >-
  Describe the stack and the cross-cutting constraints reviewers must know.
```

Agent prompts live under `agents/`. The shared workflow in `workflows/review.yaml`
lists the roles that run on every review under `agents` and the specialists
under `optional_agents`. A project opts into a specialist by listing its Git
pathspecs under `review_paths`. Taranis runs `database-concurrency` for
changes to persistence and worker write paths, and `api-compatibility` for
changes to APIs, shared schemas, and worker or frontend consumers. A specialist
also runs when a follow-up needs it to reassess an earlier finding.

## Next steps

1. Create the personal configuration above and choose one default provider.
2. Confirm `harness info` recognizes the Taranis AI checkout and its base branch.
3. Run one review on a small real feature branch and inspect the individual and
   combined reports.
4. Adjust the shared agent prompts and project context from that evidence.

Automated fix loops and editor integrations are future work.

## Scope and limitations

The graph runs the selected reviewers in parallel and consolidates their findings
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
