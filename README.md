# Dev Harness

Use a [standalone skill](#use-a-skill-on-its-own) for one focused task or
[run the harness](#run-the-harness) for parallel reviews, triage, saved
reports and isolated fixes. Both use the same seven skills.

## Use a skill on its own

Each folder in [`skills/`](skills/) contains a complete `SKILL.md`. Pick the
role you need. A single folder works without Python, the harness or any other
skill.

| Skill | Example request |
| --- | --- |
| [reviewer](skills/reviewer/SKILL.md) | `$reviewer Review my local changes for regressions in report exports.` |
| [security](skills/security/SKILL.md) | `$security Review how this PR handles content from external feeds.` |
| [tester](skills/tester/SKILL.md) | `$tester Would our tests catch missing rows in a CSV export?` |
| [api-compatibility](skills/api-compatibility/SKILL.md) | `$api-compatibility Check this response change against the worker and frontend.` |
| [database-concurrency](skills/database-concurrency/SKILL.md) | `$database-concurrency Check whether simultaneous edits can lose analyst notes.` |
| [scope-triage](skills/scope-triage/SKILL.md) | `$scope-triage Triage the feedback on this PR and check existing issues before drafting follow-ups.` |
| [fixer](skills/fixer/SKILL.md) | `$fixer Fix only the lost-update finding below and run the relevant checks.` |

For Codex, run this from the dev-harness checkout to install just the
reviewer. Substitute any other role from the table to install that skill.

```sh
role=reviewer
skill_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skill_dir"
if [ ! -e "$skill_dir/$role" ]; then
    cp -R "skills/$role" "$skill_dir/"
fi
```

Start a new session in the project you want to review and use the matching
example request. The copy command leaves existing files untouched.

You can also ask an agent with access to this checkout to read a skill directly.

> Read `/path/to/dev-harness/skills/reviewer/SKILL.md` and apply it to my staged changes.

Give the agent the change or PR to inspect. For triage, include the feedback
and access to the relevant issues. For fixes, specify the findings you want
addressed. The standalone fixer edits the checkout you give it. Use
[`harness fix`](#fix-findings-in-an-isolated-worktree) for an isolated
worktree and a patch. Reviews and triage are read-only.

## Run the harness

The CLI uses LangGraph to run the skills through Codex, Claude Code, or
Google's Antigravity CLI. It uses the provider's existing authentication
and writes reports outside the repository under review. No separate API key,
server or database is required.

### Overview

```mermaid
flowchart TD
    subgraph Inputs["Inputs & Configuration"]
        SRC["Local diff or<br/>GitHub PR (--pr)"]
        CFG["Personal config<br/>~/.config/dev-harness"]
        PROF["Project profile<br/>local or projects/"]
    end

    subgraph S1["Stage 1: Parallel read-only reviewers"]
        REV["reviewer"]
        SEC["security"]
        OPT["Specialists<br/>tester · db · api"]
    end

    subgraph S2["Stage 2: Scope triage (read-only)"]
        TRI["scope-triage<br/>fix_now · issue · drop"]
    end

    subgraph Out["Saved run (~/.local/state/dev-harness/)"]
        REP["review.md &<br/>per-role reports"]
        GH["GitHub drafts<br/>inline · comment · issues"]
        CHK["checkpoint.sqlite3"]
    end

    SRC --> S1
    CFG --> S1
    PROF --> S1
    REV --> TRI
    SEC --> TRI
    OPT --> TRI
    TRI --> REP
    TRI --> GH
    TRI --> CHK
```

```mermaid
flowchart LR
    RUN["harness review<br/>--pr or local"] --> REP["Inspect<br/>review.md"]
    REP -->|"Share"| PUB["harness publish<br/>interactive upload"]
    REP -->|"Fix locally"| FIX["harness fix<br/>isolated worktree"]
    FIX --> PATCH["fix.patch or<br/>--branch"]
    PUB -->|"After push"| REREV["Bounded PR re-review<br/>posted findings + fixes"]
    PATCH -->|"Verify"| FU["harness review<br/>--follow-up"]
```

### Demos

**1. Review open PR threads and create a pending GitHub review**

![harness review --pr identifies one open bug and one addressed thread. The user confirms a pending review with harness publish last.](docs/demo/review-publish.gif)

**2. Apply an isolated fix and verify it with a follow-up review**

![harness fix generates a patch to reject expired sessions. After git apply, harness review --follow-up marks the finding addressed.](docs/demo/fix-followup.gif)

Both demos run the CLI with simulated GitHub and provider responses.
To record them with [VHS](https://github.com/charmbracelet/vhs) and FFmpeg,
run `uv sync`, then `vhs docs/demo/review.tape` and `vhs docs/demo/fix.tape` from the repository root.

### Installation & shell setup

1. **Install `uv` and sign in to at least one supported provider CLI:**
   - **Codex** (`provider: codex`): `codex login`
   - **Claude Code** (`provider: claude`): run `claude` once to sign in
   - **Antigravity CLI** (`provider: agy`): [Antigravity CLI setup](https://antigravity.google/docs/getting-started/?tab=cli) (if installed to `~/.local/bin`, make sure `~/.local/bin` is on your `PATH`)

2. **Install the `harness` CLI from this checkout:**

   ```sh
   uv sync
   uv tool install --editable .
   ```

   `uv sync` sets up the project's local `.venv` (for development and tests).
   `uv tool install --editable .` installs the global `harness` executable into
   `uv`'s bin directory (`~/.local/bin` by default; check with
   `uv tool dir --bin`). Keep this checkout in place because the editable
   installation loads configuration, workflows, and skills from it.

3. **Make sure the `uv` tool bin directory is on your shell `PATH`:**

   ```sh
   uv tool update-shell
   ```

   Alternatively, add `export PATH="$HOME/.local/bin:$PATH"` to your shell
   profile (such as `~/.zshrc` or `~/.bashrc`). Then open a new shell (or run
   `source ~/.zshrc`; in an already-open `zsh` session where `~/.local/bin` is
   already on `PATH`, run `rehash` if zsh cached an earlier lookup).

4. **Verify the installation and run a review:**

   ```sh
   which harness
   harness doctor
   cd /path/to/taranis-ai
   harness info
   harness review --provider codex
   ```

   If your shell still reports `harness: command not found`, confirm `dev-harness`
   appears in `uv tool list` (otherwise re-run `uv tool install --editable .`
   from this checkout) and verify that `uv tool dir --bin` is present in
   `echo "$PATH"`.

Use `--provider codex`, `--provider claude`, or `--provider agy` to override the
provider for a run. For Antigravity, run `agy models` to list the exact model
IDs available to your account (for example `gemini-4-neon-medium`).

Use `--repo /path/to/repo` from anywhere, or `--base origin/main` to override
the base. Generic repositories default to `origin/main`. No changes are pushed
or committed.

## Choose review agents

**The best code is no code.** All seven skills follow
[The Grug Brained Developer](https://grugbrain.dev/) in treating complexity
as a cost. Ask what breaks if we ship today. An empty patch and zero new
tickets are good outcomes when the review finds nothing to fix.

Assume analysts act in good faith. For newly discovered issues, report only
a realistic critical failure or material harm to an analyst. For a real bug,
try removing the cause or reusing an existing path before adding logic.
If a CSV export silently drops records after the first 100, removing the
limit may be the whole fix.

By default, `harness review` runs `reviewer` and `security` in parallel, then
runs `scope-triage` to check scope, drop noise and duplicates, and separate
blockers from consequential work that can ship independently. Pass
`--no-triage` to skip the stage-2 triage step. For Taranis AI,
changes to database or worker write paths also select `database-concurrency`.
Changes to APIs, shared schemas, or their consumers select `api-compatibility`.
Use `tester` to check whether existing tests protect the changed workflow.

When there are findings and `origin` points to GitHub, triage uses `gh` to
read the numbers and titles of open issues and the 50 most recently updated
closed issues. This also applies to local reviews. Only the triage provider
receives this list. It compares symptoms and root causes across different
wording, the PR discussion, linked issues and other proposed drafts. Already
tracked follow-ups get an issue reference in `scope-triage.md`. A blocker in
the current change still warrants a fix. Without a GitHub origin or a
successful lookup, review continues without new issue drafts.

Use `--agent ROLE` to choose the lineup for a local or PR review. The harness
always includes `reviewer`. Once you name a role, the other defaults and path
rules are skipped. Repeat the option for each role you want.

```sh
harness review --agent reviewer                  # reviewer alone
harness review --agent security --agent tester   # reviewer, security, and tester
harness review --pr 1325 --agent api-compatibility
```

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

Every PR reviewer receives the description, conversation, submitted reviews,
and inline comments and replies. Pending reviews and their draft comments stay
out of the discussion. The discussion includes each thread's resolved
and outdated status and is saved alongside the reports as `pr-discussion.json`.
Reviewers check earlier feedback against the current code. The run stops if
the discussion cannot be loaded or the fetched PR head has changed.

The general reviewer checks every unresolved inline thread, including
outdated threads, and each finding in submitted review summaries. Replies
provide context. The harness tracks CodeRabbit architecture findings and
additional comments individually. For other summaries it uses top-level
Markdown list items or plain-text paragraphs. Each assessment in `review.md`
links to the original review or thread and explains the decision. Missing or duplicate
assessments make the run incomplete. Use `harness resume <run-id>` to retry.
Unverified feedback prevents **ACCEPT**.

Valid requests within the PR scope default to `fix_now`, even for minor
defects and documented repository conventions. Duplicate requests can share
one fix. To drop an open request, triage must explain why it is invalid,
already addressed, an accepted tradeoff or outside the PR scope. The reviewer
also checks feedback on follow-ups, full reviews and runs with `--no-triage`.

`harness review` records decisions locally and leaves GitHub threads unchanged.
Run `harness fix <run-id>` to generate a patch from the saved findings.

## Resume a review or follow up after fixes

Each review prints a run ID before starting the providers. If a reviewer fails
or the process stops, you can resume from any directory.

```sh
harness resume <run-id>
```

The harness saves the selected roles and each completed result. Resume retries
failed or unfinished roles and rebuilds the combined report in the same directory.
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
it includes tracked uncommitted edits. Without `--agent`, a follow-up uses the
defaults and path rules for the current diff. You can choose a fresh lineup
with `harness review --follow-up <run-id> --agent ROLE`. Either way, any role
with an outstanding finding also runs, even if its changed file was reverted.
If that role has been removed from the workflow, `reviewer` takes over its
findings. Open `review.md` to see which findings are addressed, accepted as
reasonable tradeoffs, still open, or unverified, along with new findings.
A further follow-up carries open and unverified findings forward. The earlier
run keeps its reports. Both commands run without questions.

Each run directory holds its input fingerprint in `checkpoint.sqlite3` and
the role results in `checkpoints/`. A follow-up can use the completed portion of
an interrupted run. Earlier Markdown-only runs lack the saved inputs and
structured results these commands require. Start a fresh review to establish a
checkpoint for that branch or PR.

## Personal configuration (Setup & Onboarding)

Create `~/.config/dev-harness/config.yaml` (or use `XDG_CONFIG_HOME`). Supported
provider names are `codex`, `claude`, and `agy`.

### Minimal setup (recommended for getting started)

To use one provider and model across all roles, two lines are enough:

```yaml
default_provider: agy
default_model: gemini-4-neon-medium
```

Omit `default_model` to use the provider CLI's own default model. For Antigravity,
run `agy models` to see the exact model IDs available to your account.

### Per-role overrides

You can also mix providers or models per role under `agents:` for any role in
`workflows/review.yaml` (`reviewer`, `security`, `tester`,
`database-concurrency`, `api-compatibility`, `scope-triage`, and `fixer`):

```yaml
default_provider: codex
default_model: gpt-6.2-astra
timeout: 1800
agents:
  security:
    provider: codex
    model: gpt-5.6-sol
    daybreak: true
  tester:
    provider: agy
    model: gemini-4-neon-medium
  database-concurrency:
    provider: claude
```

Each role can take a provider name or a mapping with `provider` and `model`.
Omit `provider` to use `default_provider`, and omit `model` to inherit
`default_model` (when the role uses `default_provider`) or the provider CLI's
own default model (when the role uses a different provider).

Set `daybreak: true` on the Codex `security` role to request Daybreak Blue using
your existing account access. Every other Codex reviewer explicitly requests
standard access. Switching a role to another provider with `--provider` selects
that provider's default model. A switch to Codex uses standard access.

Set `model` (or `default_model` with `default_provider: agy`) to an exact model
ID from `agy models` (such as `gemini-4-neon-medium` or `gemini-4-neon-high`).

Reports live under `~/.local/state/dev-harness` (or `XDG_STATE_HOME`). The
combined report shows configured model overrides, and a failed role points to
its individual report for details. Run from any terminal or IDE task.

On Linux (`notify-send`) and macOS (`osascript`), the harness shows one desktop
notification after it saves the report for a review, follow-up, or retry. It
names the repository and PR, gives the report path, and indicates if a reviewer
failed. `harness doctor` shows whether the platform notifier is available. Set
`DEV_HARNESS_NO_NOTIFY=1` to disable notifications; headless or SSH sessions
skip notifications automatically and still write the report.

## Review reports

The combined `review.md` shows **ACCEPT** when all selected checks returned
structured results and no blockers, unresolved scope concerns or unverified
assessments remain. Separate follow-ups can coexist with acceptance. Dropped
items stay in the individual reports. Acceptance never submits a GitHub review.

Each reviewer writes a Markdown report. In `review.md`, findings from different
reviewers with the same repository-relative file, line, and issue category are
shown once. The combined entry uses the highest-severity version and links to
each reviewer's evidence and recommendation. Findings with different locations
or categories stay separate, as do ambiguous matches where a reviewer reports
multiple findings with the same key. If a reviewer sends an unstructured
response, the combined report includes its text under that reviewer's result.

Run the interactive publisher from any directory. Use `last` to choose a review
by number, or supply a specific run ID.

```sh
harness publish last
harness publish <run-id>
```

The numbered list shows up to five reviews with unpublished drafts across
terminals, newest report first. Each row shows the local report time, PR number
or checkout path, and available actions. The numbers stay fixed while you
choose. Press Enter or `q` to cancel. The single-action flags also filter the list.

The harness prompts for each available action in order.

1. **Follow-up issues** (`--issues-only`). Inspect or edit each proposal from
   `github-issues.md` and `github-issues.json`. Before creating an issue, the
   harness checks open titles again. You can reuse a matching issue in the PR
   comment without modifying it. An exact match ignores case and whitespace
   and prevents duplicate creation. Similar titles prompt you to check whether
   the work is distinct. A failed lookup stops creation. When a new issue
   identifies a parent, the harness links it as a sub-issue.
2. **Pending review** (`--review-only`). Findings that require changes on lines
   in the diff go into `github-inline.md` and `github-inline.json`. Inspect and
   submit the inline threads from **Files changed** on GitHub. You can also
   upload the pending review manually with the `gh api` command in the draft.
3. **PR conversation comment** (`--comment-only`). The harness previews the full
   text from `github-comment.md` with links to created or reused issues.
   **Additional findings outside the diff** covers changes away from the reviewed
   lines. **Follow-ups** groups deferred findings
   by issue, keeping skipped proposals under their titles. Confirming posts
   the comment immediately, even while the inline review is pending.

Press `y` to confirm, `n` or Enter to skip, or `q` to stop. Use `e` to edit an
issue or the PR comment before confirming. The editor comes from `VISUAL`,
then `EDITOR`, with `vim` as the fallback. To select a single action, pass one
of the flags above. The harness records successful actions in
`published.json` and skips them on retries. For older runs that already
uploaded a review with its summary, the harness skips the separate comment.

`github-review.md` contains retained findings as a single pasteable
review and links to the source lines at the reviewed commit.
Keep `review.md` for local references, reviewer summaries, and diagnostics.
A clean PR review produces a standalone **ACCEPT** draft.

## Repository profiles

Profiles select repository-specific context from normalized Git remote URLs.
They define the canonical remote, base branch, architectural context, threat
model, and the paths that activate specialist reviewers.

The harness searches two locations in order:
1. `~/.config/dev-harness/projects/<name>/config.yaml` (or `$XDG_CONFIG_HOME/dev-harness/projects/<name>/config.yaml`) — for private repositories or local overrides that should not be committed to `dev-harness`.
2. `projects/<name>/config.yaml` in this checkout — for shared public repository profiles.

```yaml
git_remotes:
  - github.com/example/project
base: origin/main
context: >-
  Describe the stack, trust boundaries, and cross-cutting constraints reviewers must know.
```

## Adding more roles

Each role in [`workflows/review.yaml`](workflows/review.yaml) loads the
Markdown body of `skills/<role-name>/SKILL.md` from this checkout. The YAML
header helps standalone clients discover the skill. The harness sends the
body directly to the provider and adds the task context and JSON schema.
It needs no separate skill installation or second prompt file.

1. **Create a standalone skill** such as `skills/performance/SKILL.md`.
   Match the folder and `name` to the role. Include the input, decision
   criteria and expected result. Honor a caller's output format when supplied.

   ```markdown
   ---
   name: performance
   description: Review a change for slowdowns in high-traffic workflows.
   ---

   Inspect the diff and its callers read-only. Report a slowdown only when
   measurements show material impact on a real workflow. Look for work to
   remove before proposing a cache. Use the requested format or say ACCEPT
   when no action is needed.
   ```

2. **Register the role** in `workflows/review.yaml`
   - under `agents:` to run it on every review by default, or
   - under `optional_agents:` to select it on demand with `--agent <role-name>`
     or automatically via path rules.
3. **To activate a role by changed paths**, add Git pathspecs for the role
   under `review_paths:` in a repository profile (`projects/<name>/config.yaml`).
4. **To assign a provider or model**, configure `agents:<role-name>:` in
   `~/.config/dev-harness/config.yaml`.

For a custom role using the old `agents/<role-name>.md` layout, move its
instructions into the new skill file and add the YAML header. Keep the same
workflow name and provider settings. After changing a skill's instructions,
start a fresh review or use `harness review --follow-up <run-id>`.

The workflow supports three role types:

- **Stage-1 review roles** (`agents` and `optional_agents`): Read-only reviewers
  that run in parallel and return structured findings.
- **Stage-2 triage role** (`triage: scope-triage`): Runs after stage 1 to check
  PR scope, classify findings (`fix_now`, `follow_up_issue`, `drop`), and draft
  follow-up issues.
- **Write role** (`fixer: fixer`): Runs via `harness fix <run-id>` in an
  isolated Git worktree to apply fixes and export a patch or local branch.

Built-in finding categories are `correctness`, `security`, `concurrency`,
`performance`, `compatibility`, `coverage`, and `maintainability`. If a new
review role needs an additional category, extend `Finding.category` in
`src/harness/reports.py`.

## Fix findings in an isolated worktree

To let the `fixer` write role address `fix_now` findings from a saved review
without modifying your active checkout:

```sh
harness fix <run-id>
harness fix <run-id> --finding 1 --finding 3
harness fix <run-id> --branch fix/pr-1325
harness fix <run-id> --no-shell
```

`harness fix` creates a temporary Git worktree (replaying local tracked edits
or fetching the PR head), runs `fixer` with workspace write permissions and
test execution enabled by default (`--no-shell` restricts it to file edits),
and exports `fix.patch` plus `fixer.md` under `<run-dir>/fixes/`. Nothing is
pushed automatically; apply the patch locally with `git apply`, or pass
`--branch` to commit the fix onto a new local branch (for example, as a
sub-branch targeting a colleague's PR branch).

For PRs, `fixer.md` includes the thread and summary assessments from the
saved review, triage decisions and fixer outcomes.
The report distinguishes a fix in the patch from work left unassigned.
Use `harness review --follow-up <run-id>` to check the latest pushed
changes and any threads posted since the original review.

## Next steps

1. Create the personal configuration above and choose one default provider.
2. Confirm `harness info` recognizes the Taranis AI checkout and its base branch.
3. Run one review on a small real feature branch and inspect the individual and
   combined reports.
4. Adjust the relevant `SKILL.md` and project context from that evidence.

Editor integrations are future work.

## Scope and limitations

The graph runs the selected reviewers in parallel and consolidates their findings
locally. Reviews include tracked staged, unstaged and branch changes relative
to the merge base, but not untracked files. Keep the checkout stable while a
review runs.

The harness streams prompts and diffs through stdin. If a review or triage
prompt would exceed Codex's 1,048,576-character limit, the harness directs
Codex to inspect the diff by path in the checkout. Resume still checks the
full diff for changes. For review and triage
roles, Codex requests a read-only sandbox, Claude restricts built-in tools to
read-only inspection, and Antigravity runs in plan mode inside its terminal
sandbox with file writes, shell commands, web access, and MCP tools denied. For
`harness fix`, the fixer runs in an isolated temporary Git worktree with
workspace write access (and test execution enabled unless `--no-shell` is set).
Local permissions, plugins, and hooks can affect tool access.
Only use trusted repositories and agent configurations, and verify effective
permissions before use. Source, PR discussion and private prompts may be
transmitted to the selected provider. Existing subscription eligibility and
limits apply. No API keys are managed by the harness. Do not treat its output
as a merge gate.
