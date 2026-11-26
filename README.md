# Dev Harness — local prototype

IDE-independent parallel review with LangGraph and existing coding-agent CLIs.

## Start

Install uv and authenticate Codex (`codex login`) or Claude Code using its normal login flow. From this directory:

```sh
uv sync
uv tool install --editable .
harness doctor
cd /path/to/taranis-ai
harness info
harness review --provider codex
```

Use `--repo /path/to/repo` from anywhere, or `--base origin/main` to override the base. Generic repositories default to origin/main. No changes are pushed or committed. The editable installation must retain this checkout because it loads configuration from it.

## Personal configuration

Create `~/.config/dev-harness/config.yaml` (or use XDG_CONFIG_HOME):

```yaml
default_provider: codex
timeout: 1800
agents:
  security: claude
```

Remove the agents override if you only have one provider. CLI --provider overrides all roles. Reports live under ~/.local/state/dev-harness (or XDG_STATE_HOME). Run from any terminal or IDE task.

## Scope and limitations

The graph runs three independent reviewers and concatenates their reports; no AI deduplication, JSON findings, checkpointing or automated fixes yet. Reviews include tracked staged/unstaged and branch changes relative to the merge base, not untracked files. Keep the checkout stable while reviewing. Large diffs may exceed OS argument limits; a later version should stream prompts through stdin. Codex requests a read-only sandbox; Claude restricts built-in tools but this is not an OS-level sandbox, and local plugins/hooks/MCP configuration may affect behavior. Only use trusted repositories and agent configurations; verify effective permissions before use. Source and private prompts may be transmitted to the chosen provider. Existing subscription eligibility and limits apply. No API keys are managed by the harness. This prototype has not been tested with live agents. Do not treat review output as a merge gate.
