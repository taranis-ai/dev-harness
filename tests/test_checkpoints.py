import json
import sqlite3
import subprocess

from typer.testing import CliRunner

from harness import cli
from harness.checkpoints import ReviewRun, outstanding_findings
from harness.github import ReviewFeedback
from harness.reports import (
    ConsolidatedFinding,
    Finding,
    ReviewerResult,
    ReviewOutput,
    Severity,
    TriageResult,
    filter_issue_drafts,
    parse_review,
    parse_triage,
    render_combined_report,
    render_follow_up,
    render_github_review,
    retain_review_feedback,
)


def test_resume_and_follow_up_across_local_edits(monkeypatch, tmp_path, harness_root):
    repo = tmp_path / 'repo'
    cli.git(tmp_path, 'init', '-b', 'main', str(repo))
    tracked = repo / 'library.py'
    tracked.write_text('base\n')
    cli.git(repo, 'add', tracked.name)
    cli.git(repo, '-c', 'user.name=Test', '-c', 'user.email=test@example.com', 'commit', '-m', 'Base')
    tracked.write_text('change\n')
    state = tmp_path / 'state'
    (harness_root / 'workflows/review.yaml').write_text('agents: [reviewer, security]\noptional_agents: [tester]')
    monkeypatch.setattr(cli, 'STATE', state)
    monkeypatch.setattr(cli, 'ROOT', harness_root)
    monkeypatch.setattr(cli, 'CONFIG', tmp_path / 'config')

    finding = {
        'category': 'correctness', 'path': 'library.py', 'line': 1, 'severity': 'medium',
        'title': 'Incorrect result', 'evidence': 'The result changed.', 'recommendation': 'Use the baseline value.',
    }
    clean_review = {'summary': 'Reviewed.', 'findings': []}
    replies = {'reviewer': clean_review, 'security': clean_review, 'tester': None}
    calls = []
    real_run = subprocess.run

    def fake_provider(args, **kwargs):
        if args[0] != 'codex':
            return real_run(args, **kwargs)
        prompt = kwargs['input']
        role = prompt.splitlines()[0]
        calls.append((role, prompt))
        reply = replies[role]
        return subprocess.CompletedProcess(args, int(reply is None), stdout=json.dumps(reply), stderr='provider error')

    monkeypatch.setattr(subprocess, 'run', fake_provider)
    runner = CliRunner()
    first = runner.invoke(cli.app, ['review', '--repo', str(repo), '--base', 'main', '--agent', 'tester'])
    assert first.exit_code == 1, first.output
    (parent,) = state.iterdir()
    assert f'harness resume {parent.name}' in first.output
    cached = (parent / 'checkpoints/reviewer.json').read_bytes()

    calls.clear()
    skill = harness_root / 'skills/reviewer/SKILL.md'
    original = skill.read_text()
    skill.write_text(original + 'Check imports.\n')
    stale = runner.invoke(cli.app, ['resume', parent.name])
    assert stale.exit_code == 1 and 'Review inputs changed' in stale.output
    assert not calls
    skill.write_text(original)

    replies['tester'] = {'summary': 'Reviewed coverage.', 'findings': [finding]}
    resumed = runner.invoke(cli.app, ['resume', parent.name])
    assert resumed.exit_code == 0, resumed.output
    assert [role for role, _ in calls] == ['tester']
    assert (parent / 'checkpoints/reviewer.json').read_bytes() == cached
    original_report = (parent / 'review.md').read_bytes()
    calls.clear()
    with sqlite3.connect(parent / 'checkpoint.sqlite3') as active_writer:
        active_writer.execute('BEGIN IMMEDIATE')
        busy = runner.invoke(cli.app, ['resume', parent.name])
        assert busy.exit_code == 1 and 'already active' in busy.output
    assert not calls

    # Reverting the entire diff still needs a follow-up assessment of the earlier finding.
    tracked.write_text('base\n')
    stale = runner.invoke(cli.app, ['resume', parent.name])
    assert stale.exit_code == 1 and f'harness review --follow-up {parent.name}' in stale.output
    assert not calls
    assert (parent / 'review.md').read_bytes() == original_report

    incomplete = runner.invoke(cli.app, ['review', '--follow-up', parent.name, '--agent', 'reviewer'])
    assert incomplete.exit_code == 1, incomplete.output
    assert {role for role, _ in calls} == {'reviewer', 'tester'}
    child, = set(state.iterdir()) - {parent}
    assert '**Unverified** — Incorrect result' in (child / 'review.md').read_text()
    assert '# ACCEPT' not in (child / 'review.md').read_text()
    assert (parent / 'review.md').read_bytes() == original_report
    calls.clear()
    replies['tester'] = {
        'summary': 'Checked current source.', 'findings': [],
        'assessments': [{'number': 1, 'status': 'addressed', 'evidence': 'library.py:1 again returns the baseline value.'}],
    }
    resumed_child = runner.invoke(cli.app, ['resume', child.name])
    assert resumed_child.exit_code == 0, resumed_child.output
    assert len(calls) == 1 and calls[0][0] == 'tester' and finding['title'] in calls[0][1]
    report = (child / 'review.md').read_text()
    assert parent.name in report and '**Addressed** — Incorrect result' in report
    assert '# ACCEPT' in report
    assert 'library.py:1 again returns the baseline value.' in report
    assert (parent / 'review.md').read_bytes() == original_report

    calls.clear()
    follow_up = runner.invoke(cli.app, ['review', '--follow-up', child.name])
    assert follow_up.exit_code == 0, follow_up.output
    assert {role for role, _ in calls} == {'reviewer', 'security'}


def test_legacy_markdown_run_reports_how_to_start_a_checkpoint(monkeypatch, tmp_path):
    (tmp_path / 'older-run').mkdir()
    (tmp_path / 'older-run' / 'review.md').write_text('A previous review.')
    monkeypatch.setattr(cli, 'STATE', tmp_path)
    for args in [['resume', 'older-run'], ['review', '--follow-up', 'older-run']]:
        result = CliRunner().invoke(cli.app, args)
        assert result.exit_code == 2 and 'Start a new harness review.' in result.output


def test_follow_up_distinguishes_new_still_open_and_unverified_findings():
    old = Finding.model_validate_json(json.dumps({
        'category': 'correctness', 'path': 'a.py', 'line': 1, 'severity': 'low',
        'title': 'Off by one', 'evidence': 'The count starts at one.', 'recommendation': 'Start at zero.',
    }))
    unknown = old.model_copy(update={'title': 'Older deployment behavior'})
    moved = old.model_copy(update={'line': 7})
    new = old.model_copy(update={'line': 10, 'title': 'New count bug'})
    response = {
        'summary': 'Rechecked the counting logic.', 'findings': [f.model_dump(mode='json') for f in (moved, new)],
        'assessments': [
            {'number': 1, 'status': 'still_open', 'current_finding': 1, 'evidence': 'The counter moved to a.py:7.'},
            {'number': 2, 'status': 'unverified', 'evidence': 'The target deployment version is unknown.'},
        ],
    }
    run = ReviewRun(repo='.', base='main', pr=None, provider='', previous={'reviewer': [old, unknown]})
    review = parse_review(json.dumps(response), 2)
    assert review is not None
    result = ReviewerResult(role='reviewer', provider_label='codex', ok=True, report='', review=review)
    report = render_follow_up(run.previous, [result]) + render_combined_report([result], follow_up=True)
    new_section, remaining = report.split('# Still-open findings')
    assert f'**Unverified** — {unknown.title}' in new_section
    assert new.title in new_section and old.title not in new_section
    assert old.title in remaining and '`a.py:7`' in remaining
    assert outstanding_findings(run, {'reviewer': result}) == {'reviewer': [moved, new, unknown]}

    response['findings'] = []
    assert parse_review(json.dumps(response), 2) is None  # The still-open finding has no current location.
    response['assessments'] = [dict(response['assessments'][1], number=1)]
    uncertain = parse_review(json.dumps(response), 1)
    assert uncertain is not None
    result.review = uncertain
    assert render_github_review([result], github_blob_url='') is None
    assert '# ACCEPT' not in render_combined_report([result], follow_up=True)

    response['assessments'] = [
        {'number': 1, 'status': 'addressed', 'evidence': 'The count starts at zero.'},
        {'number': 2, 'status': 'accepted', 'evidence': 'Only unsupported deployments use that path.'},
    ]
    result.review = parse_review(json.dumps(response), 2)
    assert outstanding_findings(run, {'reviewer': result}) == {}
    assert f'**Accepted** — {unknown.title}' in render_follow_up(run.previous, [result])
    assert '# ACCEPT' in render_combined_report([result], follow_up=True)
    assert 'ACCEPT' in render_github_review([result], github_blob_url='')


def test_pr_threads_and_previous_findings_require_separate_complete_assessments():
    response = {
        'summary': 'Rechecked the PR.', 'findings': [],
        'assessments': [{'number': 1, 'status': 'addressed', 'evidence': 'The count starts at zero.'}],
        'thread_assessments': [
            {'comment_id': 9, 'status': 'unverified', 'evidence': 'Deployment version unknown.'},
            {'comment_id': 8, 'status': 'accepted', 'evidence': 'The caller deliberately rounds down.'},
        ],
    }
    feedback = ReviewFeedback([8, 9], {})
    review = parse_review(json.dumps(response), 1, feedback)
    assert review is not None
    result = ReviewerResult(role='reviewer', provider_label='codex', ok=True, report='', review=review)
    assert '# ACCEPT' not in render_combined_report([result])
    assert render_github_review([result], github_blob_url='') is None
    assert parse_review(json.dumps(response), 2, feedback) is None
    assert parse_review(json.dumps(response), 1, ReviewFeedback([8, 10], {})) is None
    check = response['thread_assessments'][0]
    check['comment_id'] = 8
    assert parse_review(json.dumps(response), 1, feedback) is None
    check.update(comment_id=9, evidence='   ')
    assert parse_review(json.dumps(response), 1, feedback) is None
    check.update(status='still_open', evidence='Count is stale.', current_finding=1)
    assert parse_review(json.dumps(response), 1, feedback) is None


def test_summary_only_review_requires_each_item_once_and_unverified_prevents_acceptance():
    feedback = ReviewFeedback([], {'9:1': 'Check the count.', '9:2': 'Check the caller.'})
    first = {'summary_id': '9:1', 'status': 'addressed', 'evidence': 'The count starts at zero.'}
    response = {'summary': 'Rechecked.', 'findings': [], 'summary_assessments': [first]}
    assert parse_review(json.dumps(response), feedback=feedback) is None
    response['summary_assessments'].append(first)
    assert parse_review(json.dumps(response), feedback=feedback) is None
    response['summary_assessments'][1] = {'summary_id': '9:2', 'status': 'unverified', 'evidence': 'Caller unavailable.'}
    review = parse_review(json.dumps(response), feedback=feedback)
    assert review is not None
    result = ReviewerResult(role='reviewer', provider_label='codex', ok=True, report='', review=review)
    assert '# ACCEPT' not in render_combined_report([result], feedback=feedback)
    assert render_github_review([result], github_blob_url='') is None


def test_triage_validation_and_outstanding_findings_filtering():
    f1 = Finding.model_validate_json(json.dumps({
        'category': 'correctness', 'path': 'a.py', 'line': 1, 'severity': 'high',
        'title': 'Real bug', 'evidence': 'Breaks flow.', 'recommendation': 'Fix it.',
    }))
    f2 = f1.model_copy(update={'line': 2, 'title': 'Pre-existing cleanup'})
    f3 = f1.model_copy(update={'line': 3, 'title': 'Nitpick'})
    review = parse_review(json.dumps({'summary': 'Checked.', 'findings': [f.model_dump(mode='json') for f in (f1, f2, f3)]}))
    result = ReviewerResult(role='reviewer', provider_label='codex', ok=True, report='', review=review)

    invalid = json.dumps({
        'scope_summary': 'In scope.',
        'decisions': [
            {'finding_number': 1, 'disposition': 'follow_up_issue', 'reason': 'Missing issue_index.'},
        ],
        'follow_up_issues': [],
    })
    assert parse_triage(invalid, 1) is None

    valid = json.dumps({
        'scope_summary': 'Mostly in scope.',
        'decisions': [
            {'finding_number': 1, 'disposition': 'fix_now', 'reason': 'Introduced here.'},
            {'finding_number': 2, 'disposition': 'follow_up_issue', 'reason': 'Pre-existing.', 'issue_index': 1},
            {'finding_number': 3, 'disposition': 'drop', 'reason': 'Nitpick.'},
        ],
        'follow_up_issues': [
            {'title': 'Cleanup helper', 'body': 'Refactor pre-existing helper.', 'labels': ['cleanup'], 'parent_issue': 42},
        ],
    })
    triage = parse_triage(valid, 3)
    assert triage is not None
    self_reference = json.loads(valid)
    self_reference['decisions'][2]['duplicate_of'] = 3
    assert parse_triage(json.dumps(self_reference), 3) is None
    triage_result = TriageResult(role='scope-triage', provider_label='codex', ok=True, report='', triage=triage)
    run = ReviewRun(repo='.', base='main', pr=None, provider='')
    assert outstanding_findings(run, {'reviewer': result}, triage_result) == {'reviewer': [f1]}
    report = render_combined_report([result], triage=triage_result)
    assert f1.title in report and f3.title not in report and '# ACCEPT' not in report

    triage.decisions[0].disposition = 'drop'
    assert '# ACCEPT' in render_combined_report([result], triage=triage_result)
    triage_result.ok = False
    assert '# ACCEPT' not in render_combined_report([result], triage=triage_result)


def test_review_feedback_keeps_the_original_of_a_duplicate_and_respects_explicit_exclusions():
    finding = Finding(category='maintainability', path='a.py', line=1, severity=Severity.LOW,
                      title='Unexplained keyword-only argument', evidence='Project convention.', recommendation='Remove the marker.')
    items = [
        ConsolidatedFinding(finding, ('security',), False),
        ConsolidatedFinding(finding, ('reviewer',), True, thread_ids=(55,)),
        ConsolidatedFinding(finding, ('reviewer',), True, summary_ids=('66:1',)),
    ]
    triage = parse_triage(json.dumps({
        'scope_summary': 'One existing issue.',
        'decisions': [
            {'finding_number': 1, 'disposition': 'drop', 'reason': 'No runtime impact.'},
            {'finding_number': 2, 'disposition': 'drop', 'duplicate_of': 1, 'reason': 'Same function.'},
            {'finding_number': 3, 'disposition': 'drop', 'exclusion': 'out_of_scope', 'reason': 'Unchanged legacy caller.'},
        ],
    }), len(items))
    retain_review_feedback(triage, items)
    assert [decision.disposition for decision in triage.decisions] == ['fix_now', 'drop', 'drop']


def test_only_checked_and_untracked_follow_ups_become_drafts():
    triage = parse_triage(
        json.dumps(
            {
                'scope_summary': 'In scope.',
                'decisions': [
                    {
                        'finding_number': n,
                        'disposition': 'follow_up_issue',
                        'reason': 'Separate failure.',
                        'issue_index': n,
                    }
                    for n in (1, 2)
                ],
                'follow_up_issues': [
                    {'title': title, 'body': 'Details.'} for title in ('Lost edits', 'Failed import', 'Unrelated')
                ],
            }
        ),
        2,
    )
    filter_issue_drafts(triage, {'open': {42: 'LOST edits'}, 'recently_closed': {}})
    assert [draft.title for draft in triage.follow_up_issues] == ['Failed import']
    first, second = triage.decisions
    assert first.disposition == 'drop' and '#42' in first.reason
    assert second.issue_index == 1

    filter_issue_drafts(triage, None)
    assert not triage.follow_up_issues and second.disposition == 'drop'


def test_follow_ups_share_one_pr_comment_without_a_pending_review(tmp_path):
    findings = [
        Finding(category='maintainability', path='a.py', line=line, severity=Severity('low'),
                title=title, evidence='Duplicated logic.', recommendation='Extract helper.')
        for line, title in [(1, 'Duplicate parser'), (20, 'Duplicate formatter')]
    ]
    result = ReviewerResult(
        role='reviewer', provider_label='codex', ok=True, report='',
        review=ReviewOutput(summary='Checked.', findings=findings),
    )
    triage = TriageResult(
        role='scope-triage', provider_label='codex', ok=True, report='',
        triage={
            'scope_summary': 'Existing duplication.',
            'decisions': [
                {'finding_number': n, 'disposition': 'follow_up_issue', 'reason': 'Pre-existing.', 'issue_index': 1}
                for n in (1, 2)
            ],
            'follow_up_issues': [{'title': 'Extract helpers', 'body': 'Consolidate parsing and formatting.'}],
        },
    )
    url = 'https://github.com/example/project/blob/abc'
    run = ReviewRun(repo=tmp_path, base='main', pr=42, provider='', pr_url='https://github.com/example/project/pull/42')
    command = cli.write_reports(run, tmp_path, [result], url, run.pr_url, {'a.py': [(1, 3)]}, triage=triage)
    assert command is None
    assert not list(tmp_path.glob('github-inline.*'))
    comment = (tmp_path / 'github-comment.md').read_text()
    assert 'Requested changes' not in comment
    assert comment.count('Extract helpers') == 1
    for finding in findings:
        assert finding.title in comment
        assert f'{url}/a.py#L{finding.line}' in comment
    assert (tmp_path / 'github-review.md').read_text() == comment


def test_follow_up_uses_incremental_diff_and_strict_prompt(monkeypatch, tmp_path, harness_root):
    repo = tmp_path / 'repo'
    cli.git(tmp_path, 'init', '-b', 'main', str(repo))
    (repo / 'base.txt').write_text('base\n')
    cli.git(repo, 'add', 'base.txt')
    cli.git(repo, '-c', 'user.name=Test', '-c', 'user.email=test@example.com', 'commit', '-m', 'Base')
    cli.git(repo, 'switch', '-c', 'feature')
    (repo / 'first.py').write_text('first_commit_value = 1\n')
    cli.git(repo, 'add', 'first.py')
    cli.git(repo, '-c', 'user.name=Test', '-c', 'user.email=test@example.com', 'commit', '-m', 'First change')

    state = tmp_path / 'state'
    (harness_root / 'workflows/review.yaml').write_text('agents: [reviewer]\n')
    monkeypatch.setattr(cli, 'STATE', state)
    monkeypatch.setattr(cli, 'ROOT', harness_root)
    monkeypatch.setattr(cli, 'CONFIG', tmp_path / 'config')

    finding = {
        'category': 'correctness', 'path': 'first.py', 'line': 1, 'severity': 'medium',
        'title': 'Wrong initial value', 'evidence': 'Uses 1.', 'recommendation': 'Use 2.',
    }
    prompts = []
    replies = [
        {'summary': 'Initial review.', 'findings': [finding]},
        {'summary': 'Follow-up.', 'findings': [], 'assessments': [{'number': 1, 'status': 'addressed', 'evidence': 'Fixed.'}]},
        {'summary': 'Full follow-up.', 'findings': [], 'assessments': [{'number': 1, 'status': 'addressed', 'evidence': 'Fixed.'}]},
    ]
    real_run = subprocess.run

    def fake_run(args, **kwargs):
        if args[0] != 'codex':
            return real_run(args, **kwargs)
        prompts.append(kwargs['input'])
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(replies.pop(0)), stderr='')

    monkeypatch.setattr(subprocess, 'run', fake_run)
    runner = CliRunner()
    first = runner.invoke(cli.app, ['review', '--repo', str(repo), '--base', 'main', '--no-triage'])
    assert first.exit_code == 0, first.output
    (parent,) = state.iterdir()
    assert '+first_commit_value = 1' in prompts[0]
    assert 'Commit messages since' in prompts[0] and 'First change' in prompts[0]

    # Push a second commit addressing the finding.
    (repo / 'second.py').write_text('second_commit_fix = 2\n')
    cli.git(repo, 'add', 'second.py')
    cli.git(repo, '-c', 'user.name=Test', '-c', 'user.email=test@example.com', 'commit', '-m', 'Fix finding')

    follow_up = runner.invoke(cli.app, ['review', '--follow-up', parent.name, '--no-triage'])
    assert follow_up.exit_code == 0, follow_up.output
    assert 'Do NOT re-review unchanged parts of the PR' in prompts[1]
    assert '+second_commit_fix = 2' in prompts[1]
    assert '+first_commit_value = 1' not in prompts[1]

    full_follow_up = runner.invoke(cli.app, ['review', '--follow-up', parent.name, '--no-triage', '--full'])
    assert full_follow_up.exit_code == 0, full_follow_up.output
    assert 'Do NOT re-review unchanged parts of the PR' not in prompts[2]
    assert '+first_commit_value = 1' in prompts[2]
    assert '+second_commit_fix = 2' in prompts[2]
