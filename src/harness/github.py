import json
import re
import subprocess
from urllib.parse import urlsplit


PR_THREADS_QUERY = '''
query($owner: String!, $name: String!, $pr: Int!, $endCursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $pr) {
      title body url headRefOid
      reviewThreads(first: 100, after: $endCursor) {
        nodes { isResolved isOutdated comments(first: 1) { nodes { id } } }
        pageInfo { hasNextPage endCursor }
      }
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
            if root:
                thread_status[root[0]['id']] = {'resolved': thread['isResolved'], 'outdated': thread['isOutdated']}

    endpoint = f'repos/{repository}'
    comments = github_pages(f'{endpoint}/issues/{pr}/comments?per_page=100')
    reviews = github_pages(f'{endpoint}/pulls/{pr}/reviews?per_page=100')
    inline = github_pages(f'{endpoint}/pulls/{pr}/comments?per_page=100')
    return {
        'title': pull['title'], 'body': pull['body'], 'url': pull['url'], 'head': pull['headRefOid'],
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
