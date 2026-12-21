import json
import subprocess

import pytest

from harness.github import (
    create_github_issue, create_pending_review, create_pr_comment, fetch_issue_titles,
    fetch_pr_diff_ranges, fetch_pr_discussion, link_sub_issue,
)


def test_issue_lookup_includes_all_open_pages_and_recently_closed(monkeypatch):
    pages = []
    for number in (10, 4):
        issues = {
            'open': {'nodes': [{'number': number, 'title': f'Issue {number}'}]},
            'recently_closed': {'nodes': [{'number': 5, 'title': 'Closed'}]},
        }
        pages.append({'data': {'repository': issues}})
    monkeypatch.setattr('harness.github.github_pages', lambda *args: pages)
    assert fetch_issue_titles('o/r') == {'open': {10: 'Issue 10', 4: 'Issue 4'}, 'recently_closed': {5: 'Closed'}}
    pages[1]['errors'] = [{'message': 'Partial response'}]
    with pytest.raises(ValueError, match='incomplete'):
        fetch_issue_titles('o/r')


def test_fetch_pr_discussion_preserves_paginated_replies_and_thread_status(monkeypatch):
    root = {'node_id': 'root', 'id': 42, 'path': 'story.py', 'original_line': 57, 'body': 'Check the lock order.'}
    reply = {'node_id': 'reply', 'id': 43, 'in_reply_to_id': 42, 'body': 'Updated the caller to match.'}
    pull = {
        'headRefOid': 'abc123', 'title': 'Lock story rows', 'body': 'The reason for the change.',
        'url': 'https://github.com/example/project/pull/123',
        'closingIssuesReferences': {'nodes': [
            {'number': 412, 'title': 'Prevent story deadlocks', 'body': 'Lock rows in consistent order.', 'url': 'https://github.com/example/project/issues/412'},
        ]},
        'reviewThreads': {'nodes': [
            {'isResolved': True, 'isOutdated': True, 'comments': {'nodes': [{'id': 'root'}]}},
        ]},
    }
    responses = {
        'graphql': [{'data': {'repository': {'pullRequest': pull}}}],
        'repos/example/project/issues/123/comments?per_page=100': [[{'body': 'Do we need a retry?'}]],
        'repos/example/project/pulls/123/reviews?per_page=100': [[{'state': 'CHANGES_REQUESTED', 'body': 'See inline.'}]],
        'repos/example/project/pulls/123/comments?per_page=100': [[root], [reply]],
    }

    def fake_run(args, **kwargs):
        assert args[:2] == ['gh', 'api']
        assert '--paginate' in args and '--slurp' in args
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(responses[args[2]]))

    monkeypatch.setattr(subprocess, 'run', fake_run)

    discussion = fetch_pr_discussion('example/project', 123)

    assert discussion['head'] == 'abc123'
    assert discussion['linked_issues'] == [{
        'number': 412, 'title': 'Prevent story deadlocks',
        'body': 'Lock rows in consistent order.', 'url': 'https://github.com/example/project/issues/412',
    }]
    assert discussion['comments'][0]['body'] == 'Do we need a retry?'
    assert discussion['reviews'][0]['state'] == 'CHANGES_REQUESTED'
    root_comment, reply_comment = discussion['inline_comments']
    assert root_comment['resolved'] and root_comment['outdated']
    assert reply_comment['in_reply_to_id'] == root_comment['id']
    assert reply_comment['body'] == 'Updated the caller to match.'

    # A new thread can appear between the GraphQL and REST requests.
    responses['repos/example/project/pulls/123/comments?per_page=100'].append([{'node_id': 'new', 'id': 44}])
    with pytest.raises(ValueError, match='review threads'):
        fetch_pr_discussion('example/project', 123)


def test_inline_ranges_use_reviewed_head_and_right_side_of_each_hunk(monkeypatch):
    file = {'filename': 'new name.txt', 'status': 'renamed', 'blob_url': 'https://github.com/o/r/blob/abc/new%20name.txt',
            'patch': '@@ -1 +2 @@\n-old\n+new\n@@ -12,2 +13,0 @@\n-first\n-second\n@@ -21 +22,2 @@\n context\n+new'}
    pages = [[file], [
        {**file, 'status': 'removed', 'filename': 'deleted'},
        {**file, 'blob_url': 'https://github.com/o/r/blob/later/changed', 'filename': 'changed'},
        {k: v for k, v in file.items() if k != 'patch'},
    ]]
    monkeypatch.setattr('harness.github.github_pages', lambda endpoint: pages)
    assert fetch_pr_diff_ranges('o/r', 1, 'abc') == {'new name.txt': [(2, 2), (22, 23)]}


def test_publish_github_helpers_post_expected_payloads(monkeypatch):
    calls = []

    def fake_run(args, *, input, **kwargs):
        calls.append((args, json.loads(input)))
        endpoint = args[args.index('POST') + 1]
        if endpoint == 'repos/example/project/issues':
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps({
                'number': 500, 'id': 98765, 'html_url': 'https://github.com/example/project/issues/500',
            }))
        if endpoint == 'repos/example/project/issues/412/sub_issues':
            return subprocess.CompletedProcess(args, 0, stdout='{}')
        if endpoint == 'repos/example/project/pulls/123/reviews':
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps({
                'id': 77, 'html_url': 'https://github.com/example/project/pull/123#pullrequestreview-77',
            }))
        if endpoint == 'repos/example/project/issues/123/comments':
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps({
                'id': 78, 'html_url': 'https://github.com/example/project/pull/123#issuecomment-78',
            }))
        raise AssertionError(endpoint)

    monkeypatch.setattr(subprocess, 'run', fake_run)

    created = create_github_issue('example/project', 'Follow-up title', 'Details', ['tech-debt'])
    assert created == {'number': 500, 'id': 98765, 'url': 'https://github.com/example/project/issues/500'}
    link_sub_issue('example/project', 412, 98765)
    review = create_pending_review('example/project', 123, {'commit_id': 'abc', 'comments': [], 'body': ''})
    assert review == {'id': 77, 'url': 'https://github.com/example/project/pull/123#pullrequestreview-77'}
    comment = create_pr_comment('example/project', 123, 'Follow-ups for #500')
    assert comment == {'id': 78, 'url': 'https://github.com/example/project/pull/123#issuecomment-78'}
    assert calls[0][1] == {'title': 'Follow-up title', 'body': 'Details', 'labels': ['tech-debt']}
    assert calls[1][1] == {'sub_issue_id': 98765}
    assert calls[2][1] == {'commit_id': 'abc', 'comments': [], 'body': ''}
    assert calls[3][1] == {'body': 'Follow-ups for #500'}
