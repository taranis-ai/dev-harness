import json
import subprocess
import sys

import pytest
from typer.testing import CliRunner

from harness import cli


@pytest.mark.parametrize('provider_override', ['', 'codex'])
def test_review_selects_models_and_sends_prompt_through_stdin(monkeypatch, tmp_path, provider_override):
    root = tmp_path / 'harness'
    (root / 'agents').mkdir(parents=True)
    (root / 'workflows').mkdir()
    roles = ('reviewer', 'security', 'tester')
    for role in roles:
        (root / 'agents' / f'{role}.md').write_text(role)
    (root / 'workflows' / 'review.yaml').write_text('agents: [reviewer, security, tester]\n')
    config = tmp_path / 'config'
    config.mkdir()
    (config / 'config.yaml').write_text('''
agents:
  reviewer:
    model: gpt-example
  security:
    provider: claude
    model: sonnet
  tester: claude
''')
    repo = tmp_path / 'repo'
    repo.mkdir()

    def fake_git(cwd, *args):
        if args[:2] == ('rev-parse', '--show-toplevel'):
            return str(repo)
        if args[0] == 'merge-base':
            return 'abc123'
        if args[0] == 'diff':
            return 'private diff'
        raise AssertionError(args)

    commands = {}
    migration_lock = {
        'category': 'concurrency', 'path': 'migrations/indexes.py', 'line': 10,
        'severity': 'medium', 'title': 'Prebuilt index still takes a lock',
        'evidence': 'CREATE INDEX requests a lock before checking for an existing index.',
        'recommendation': 'Check the catalog first.',
    }
    reviewer_response = json.dumps({
        'summary': 'Checked startup behavior.',
        'findings': [migration_lock, {
            **migration_lock, 'category': 'coverage', 'title': 'No test for a prebuilt index',
        }],
    })
    security_response = json.dumps({
        'summary': 'Checked concurrent writes.',
        'findings': [{
            **migration_lock, 'severity': 'high', 'title': 'Index migration stalls writes',
            'recommendation': 'Build the index concurrently.',
        }],
    })
    responses = {
        'reviewer': reviewer_response,
        'security': f'```json\n{security_response}\n```',
        'tester': '{"summary": "Incomplete structured response."}',
    }

    def fake_run(args, *, input, **kwargs):
        assert all('private diff' not in arg for arg in args)
        assert 'private diff' in input
        role = input.splitlines()[0]
        commands[role] = (args[0], [arg for arg in args if arg.startswith('--model=')])
        assert 'Return only a JSON object following this schema.' in input
        return subprocess.CompletedProcess(args, 0, stdout=responses[role], stderr='')

    monkeypatch.setattr(cli, 'ROOT', root)
    monkeypatch.setattr(cli, 'CONFIG', config)
    state = tmp_path / 'state'
    monkeypatch.setattr(cli, 'STATE', state)
    monkeypatch.setattr(cli, 'git', fake_git)
    monkeypatch.setattr(cli, 'detect', lambda cwd: ('default', {}))
    monkeypatch.setattr(cli.subprocess, 'run', fake_run)

    options = ['review', '--repo', str(repo)]
    if provider_override:
        options.extend(['--provider', provider_override])
    result = CliRunner().invoke(cli.app, options)

    assert result.exit_code == 0, result.output
    assert commands['reviewer'] == ('codex', ['--model=gpt-example'])
    assert commands['tester'] == (provider_override or 'claude', [])
    assert commands['security'] == (('codex', []) if provider_override else ('claude', ['--model=sonnet']))
    (run_dir,) = state.iterdir()
    combined = (run_dir / 'review.md').read_text()
    assert '## reviewer (codex, model gpt-example) — OK' in combined
    assert '## High — Index migration stalls writes' in combined
    assert 'Prebuilt index still takes a lock' not in combined
    assert 'Reported by [reviewer](reviewer.md), [security](security.md)' in combined
    assert '## Medium — No test for a prebuilt index' in combined
    assert 'Prebuilt index still takes a lock' in (run_dir / 'reviewer.md').read_text()
    assert 'Check the catalog first.' in (run_dir / 'reviewer.md').read_text()
    assert 'Build the index concurrently.' in (run_dir / 'security.md').read_text()
    assert f'Unstructured response.\n\n{responses["tester"]}' in combined
    assert (run_dir / 'tester.md').read_text() == responses['tester']


@pytest.mark.parametrize(('provider_exit', 'leave_file'), [(0, False), (1, False), (0, True)])
def test_review_pr_uses_detached_worktree(monkeypatch, tmp_path, provider_exit, leave_file):
    git = cli.git
    remote = tmp_path / 'remote'
    git(tmp_path, 'init', '-b', 'main', str(remote))
    git(remote, 'config', 'user.name', 'Test')
    git(remote, 'config', 'user.email', 'test@example.com')
    (remote / 'sample.txt').write_text('base\n')
    git(remote, 'add', 'sample.txt')
    git(remote, 'commit', '-m', 'Base')
    git(remote, 'switch', '-c', 'proposed')
    (remote / 'sample.txt').write_text('PR content\n')
    git(remote, 'commit', '-am', 'Proposed change')
    git(remote, 'update-ref', 'refs/pull/123/head', 'HEAD')
    git(remote, 'switch', 'main')

    repo = tmp_path / 'repo'
    git(tmp_path, 'clone', str(remote), str(repo))
    origin = 'https://github.com/example/project.git'
    git(repo, 'remote', 'set-url', 'origin', origin)
    git(repo, 'config', f'url.{remote.as_uri()}.insteadOf', origin)
    git(repo, 'fetch', 'origin', 'main')
    fetch_head = git(repo, 'rev-parse', 'FETCH_HEAD')
    (repo / 'sample.txt').write_text('local edit\n')

    provider_script = f'''
import sys
from pathlib import Path

assert Path.cwd().name == 'worktree'
assert Path('sample.txt').read_text() == 'PR content\\n'
prompt = sys.stdin.read()
assert '+PR content' in prompt
assert 'local edit' not in prompt
if {leave_file!r}:
    Path('unexpected.txt').touch()
print('Provider received PR content.')
sys.exit({provider_exit})
'''
    state = tmp_path / 'state'
    monkeypatch.setattr(cli, 'CONFIG', tmp_path / 'config')
    monkeypatch.setattr(cli, 'STATE', state)
    monkeypatch.setattr(cli, 'command', lambda provider, model: [sys.executable, '-c', provider_script])

    result = CliRunner().invoke(cli.app, ['review', '--repo', str(repo), '--pr', '123'])

    assert result.exit_code == provider_exit, result.output
    assert 'Reviewing PR #123 against origin/main' in result.output
    if provider_exit:
        assert 'reviewer: failed (see reviewer.md)' in result.output
    (run_dir,) = state.iterdir()
    report = (run_dir / 'review.md').read_text()
    assert report.count('Provider received PR content.') == 3
    worktree = run_dir / 'worktree'
    if leave_file:
        assert (worktree / 'unexpected.txt').is_file()
        assert f'Warning: could not remove review worktree at {worktree}' in result.stderr
    else:
        assert not worktree.exists()
        assert str(worktree) not in git(repo, 'worktree', 'list', '--porcelain')
    assert not git(repo, 'for-each-ref', 'refs/dev-harness')
    assert git(repo, 'rev-parse', 'FETCH_HEAD') == fetch_head
    assert git(repo, 'branch', '--show-current') == 'main'
    assert (repo / 'sample.txt').read_text() == 'local edit\n'


def test_pr_checkout_refuses_existing_worktree(tmp_path, capsys):
    worktree = tmp_path / 'worktree'
    worktree.mkdir()

    with pytest.raises(cli.typer.Exit):
        with cli.checkout_pr(tmp_path, 123, tmp_path):
            pytest.fail('An existing checkout must not be reused.')

    assert worktree.is_dir()
    assert f'Review worktree path already exists: {worktree}' in capsys.readouterr().err
