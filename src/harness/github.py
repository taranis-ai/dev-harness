import json
import re
import subprocess
from html import unescape
from typing import NamedTuple
from urllib.parse import urlsplit


PR_THREADS_QUERY = '''
query($owner: String!, $name: String!, $pr: Int!, $endCursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $pr) {
      title body url headRefOid
      closingIssuesReferences(first: 10) {
        nodes { number title body url }
      }
      reviewThreads(first: 100, after: $endCursor) {
        nodes { isResolved isOutdated comments(first: 1) { nodes { id state } } }
        pageInfo { hasNextPage endCursor }
      }
    }
  }
}
'''

ISSUE_TITLES_QUERY = '''
query($owner: String!, $name: String!, $endCursor: String) {
  repository(owner: $owner, name: $name) {
    open: issues(states: [OPEN], first: 100, after: $endCursor, orderBy: {field: UPDATED_AT, direction: DESC}) {
      nodes { number title }
      pageInfo { hasNextPage endCursor }
    }
    recently_closed: issues(states: [CLOSED], first: 50, orderBy: {field: UPDATED_AT, direction: DESC}) {
      nodes { number title }
    }
  }
}
'''


def github_pages(endpoint, *args):
    result = subprocess.run(
        ['gh', 'api', endpoint, '--hostname', 'github.com', '--paginate', '--slurp', *args],
        text=True, capture_output=True, stdin=subprocess.DEVNULL, check=True, timeout=60,
    )
    return json.loads(result.stdout)


def fetch_issue_titles(repository: str) -> dict[str, dict[int, str]]:
    """Fetch issue numbers and titles without sending unrelated issue bodies to reviewers."""
    owner, name = repository.split('/')
    pages = github_pages('graphql', '-f', f'owner={owner}', '-f', f'name={name}', '-f', f'query={ISSUE_TITLES_QUERY}')
    if not pages or any(page.get('errors') for page in pages):
        raise ValueError('GitHub returned an incomplete issue list.')
    repos = [page['data']['repository'] for page in pages]
    return {
        'open': {issue['number']: issue['title'] for repo in repos for issue in repo['open']['nodes']},
        'recently_closed': {issue['number']: issue['title'] for issue in repos[0]['recently_closed']['nodes']},
    }


def github_post(endpoint, payload):
    result = subprocess.run(
        ['gh', 'api', '--hostname', 'github.com', '--method', 'POST', endpoint, '--input', '-'],
        text=True, input=json.dumps(payload, ensure_ascii=False), capture_output=True, check=True, timeout=60,
    )
    return json.loads(result.stdout) if result.stdout.strip() else {}


def create_github_issue(repository, title, body, labels=None):
    payload = {'title': title, 'body': body}
    if labels:
        payload['labels'] = list(labels)
    created = github_post(f'repos/{repository}/issues', payload)
    return {'number': created['number'], 'id': created['id'], 'url': created['html_url']}


def link_sub_issue(repository, parent_number, sub_issue_id):
    return github_post(f'repos/{repository}/issues/{parent_number}/sub_issues', {'sub_issue_id': sub_issue_id})


def create_pending_review(repository, pr, payload):
    created = github_post(f'repos/{repository}/pulls/{pr}/reviews', payload)
    return {'id': created.get('id'), 'url': created.get('html_url', '')}


def create_pr_comment(repository, pr, body):
    created = github_post(f'repos/{repository}/issues/{pr}/comments', {'body': body})
    return {'id': created['id'], 'url': created['html_url']}


def fetch_pr_head(repository, pr):
    pull, = github_pages(f'repos/{repository}/pulls/{pr}')
    return pull['head']['sha']


def fetch_pr_diff_ranges(repository, pr, head):
    """Return inclusive right-side line ranges from GitHub's patch for the reviewed head."""
    pages = github_pages(f'repos/{repository}/pulls/{pr}/files?per_page=100')
    ranges = {}
    for page in pages:
        for file in page:
            if file['status'] == 'removed' or urlsplit(file['blob_url']).path.split('/', 5)[3:5] != ['blob', head]:
                continue
            hunks = []
            for hunk in re.finditer(r'^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@', file.get('patch') or '', re.MULTILINE):
                start = int(hunk[1])
                length = int(hunk[2] or 1)
                if length:
                    hunks.append((start, start + length - 1))
            if hunks:
                ranges[file['filename']] = hunks
    return ranges


def comment_context(comment, *fields):
    return {
        'author': (comment.get('user') or {}).get('login'),
        **{field: comment[field] for field in ('body', 'html_url', *fields) if comment.get(field) is not None},
    }


def fetch_pr_discussion(repository, pr):
    owner, name = repository.split('/')
    pages = github_pages(
        'graphql', '-f', f'owner={owner}', '-f', f'name={name}', '-F', f'pr={pr}', '-f', f'query={PR_THREADS_QUERY}',
    )
    if any(page.get('errors') for page in pages):
        raise ValueError('GitHub returned an incomplete thread response.')
    pull_requests = [page['data']['repository']['pullRequest'] for page in pages]
    if not pull_requests or not pull_requests[0]:
        raise ValueError('GitHub returned no pull request.')
    pull = pull_requests[0]
    if any(page['headRefOid'] != pull['headRefOid'] for page in pull_requests):
        raise ValueError('The PR head changed while fetching discussion. Retry the review.')

    # GraphQL supplies thread status, while REST paginates all inline comments and replies.
    thread_status = {}
    for page in pull_requests:
        for thread in page['reviewThreads']['nodes']:
            root = thread['comments']['nodes']
            # GraphQL includes the viewer's pending threads. REST only lists submitted comments.
            if root and root[0]['state'] != 'PENDING':
                thread_status[root[0]['id']] = {'resolved': thread['isResolved'], 'outdated': thread['isOutdated']}

    endpoint = f'repos/{repository}'
    comments = github_pages(f'{endpoint}/issues/{pr}/comments?per_page=100')
    reviews = github_pages(f'{endpoint}/pulls/{pr}/reviews?per_page=100')
    inline = github_pages(f'{endpoint}/pulls/{pr}/comments?per_page=100')
    roots = {item['node_id'] for page in inline for item in page if not item.get('in_reply_to_id')}
    if roots != thread_status.keys():
        raise ValueError('GitHub review threads and inline comments disagree. Retry the review.')
    linked_issues = [
        {
            'number': issue['number'],
            'title': issue.get('title') or '',
            'body': issue.get('body') or '',
            'url': issue.get('url') or '',
        }
        for issue in (pull.get('closingIssuesReferences') or {}).get('nodes') or []
        if issue and issue.get('number') is not None
    ]
    return {
        'title': pull['title'], 'body': pull['body'], 'url': pull['url'], 'head': pull['headRefOid'],
        'linked_issues': linked_issues,
        'comments': [comment_context(item, 'created_at', 'updated_at') for page in comments for item in page],
        'reviews': [
            comment_context(item, 'id', 'state', 'submitted_at', 'commit_id')
            for page in reviews for item in page if item['state'] != 'PENDING'
        ],
        'inline_comments': [
            {
                **comment_context(item, 'id', 'in_reply_to_id', 'pull_request_review_id', 'path', 'line',
                                  'side', 'start_line', 'original_line', 'original_start_line', 'commit_id',
                                  'original_commit_id', 'created_at', 'updated_at'),
                **thread_status.get(item['node_id'], {}),
            }
            for page in inline for item in page
        ],
    }


class ReviewFeedback(NamedTuple):
    thread_ids: list[int]
    summary_items: dict[str, str]


def summary_items(body: str) -> list[str]:
    # CodeRabbit mixes summary-only comments with links to real threads under the same heading.
    # The end markers identify individual requests and exclude the trailing run metadata.
    blocks = re.split(r'<!-- (?:actionable-architecture-row:end|cr-comment:v1:[\w-]+) -->', body)[:-1]
    if blocks or '<!-- coderabbit-ai-generated:v1 -->' in body or '<!-- actionable-findings-layout:v1 -->' in body:
        items = []
        for block in blocks:
            row = block.rsplit('<!-- actionable-architecture-row:start -->', 1)[-1]
            row = row.rsplit('<li><div>', 1)[-1]
            items.append(unescape(re.sub(r'<[^>]+>', ' ', row)).strip())
        return items
    # Keep an introductory paragraph with the first request in a Markdown list.
    bullets = [match.start() for match in re.finditer(r'^(?:[-*+]|\d+[.)])[ \t]+', body, re.M)]
    if bullets:
        starts = [0, *bullets[1:], len(body)]
        return [body[start:end].strip() for start, end in zip(starts, starts[1:])]
    return [part.strip() for part in re.split(r'\r?\n[ \t]*\r?\n', body) if part.strip()]


def review_feedback(discussion: dict) -> ReviewFeedback | None:
    thread_ids = [
        comment['id'] for comment in discussion.get('inline_comments', [])
        if not comment.get('in_reply_to_id') and comment.get('resolved') is False
    ]
    summaries = {}
    for review in discussion.get('reviews', []):
        body = (review.get('body') or '').strip()
        if not body or review['state'] in ('PENDING', 'DISMISSED'):
            continue
        for index, item in enumerate(summary_items(body), 1):
            summaries[f"{review['id']}:{index}"] = item
    return ReviewFeedback(thread_ids, summaries) if thread_ids or summaries else None
