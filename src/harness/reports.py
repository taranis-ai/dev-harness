import hashlib
import json
from collections.abc import Iterator
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Literal, TypedDict
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Severity(StrEnum):
    CRITICAL = 'critical'
    HIGH = 'high'
    MEDIUM = 'medium'
    LOW = 'low'


class Finding(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)

    category: Literal['correctness', 'security', 'concurrency', 'performance', 'compatibility', 'coverage', 'maintainability']
    path: str = Field(min_length=1, description='Repository-relative path to the root cause')
    line: int = Field(gt=0, description='First line of the statement responsible for the issue')
    severity: Severity
    title: str = Field(min_length=1)
    evidence: str = Field(min_length=1)
    recommendation: str = Field(min_length=1)


class ReviewOutput(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)

    summary: str = Field(description='Review scope, checks and limitations. Keep findings in the findings list.')
    findings: list[Finding]


REVIEW_FORMAT = (
    '\nReturn only a JSON object following this schema. Use an empty findings list when there are no findings. '
    'Cite one primary root-cause location per issue in the current checkout. '
    'Use repository-relative file references and absolute HTTPS links in findings. '
    'Choose the category that describes the cause of the issue. '
    'Use concurrency for locking issues and coverage for missing tests.\n'
    + json.dumps(ReviewOutput.model_json_schema())
)


class ReviewerResult(TypedDict):
    role: str
    provider_label: str
    ok: bool
    report: str
    review: ReviewOutput | None


def parse_review(output: str) -> ReviewOutput | None:
    lines = output.strip().splitlines()
    if len(lines) >= 3 and lines[0] in ('```json', '```') and lines[-1] == '```':
        output = '\n'.join(lines[1:-1])
    try:
        return ReviewOutput.model_validate_json(output)
    except ValidationError:
        return None


def location_link(finding: Finding, url: str) -> str:
    label = f'{finding.path}:{finding.line}'
    label = label.replace('\\', '\\\\').replace('[', '\\[').replace(']', '\\]').replace('`', '\\`')
    return f'[{label}]({url})'


def render_finding(finding: Finding, reviewers: str = '', *, github_blob_url: str = '') -> str:
    label = f'{finding.path}:{finding.line}'
    location = f'`{label}`'
    path = PurePosixPath(finding.path)
    if github_blob_url and path.parts and not path.is_absolute() and '..' not in path.parts:
        location = location_link(finding, f'{github_blob_url}/{quote(path.as_posix())}#L{finding.line}')
    if reviewers:
        location += f' · Reported by {reviewers}'
    return (
        f'## {finding.severity.title()} — {finding.title}\n\n'
        f'{location}\n\n{finding.evidence}\n\n'
        f'**Suggested fix:** {finding.recommendation}'
    )


def render_review(review: ReviewOutput, *, github_blob_url: str = '') -> str:
    findings = [render_finding(finding, github_blob_url=github_blob_url) for finding in review.findings]
    return '\n\n'.join([review.summary, *(findings or ['No findings.'])]).strip() + '\n'


def consolidated_findings(reports: list[ReviewerResult]) -> Iterator[tuple[Finding, tuple[str, ...]]]:
    findings_by_key: dict[tuple[str, int, str], list[tuple[Finding, str]]] = {}
    for result in sorted(reports, key=lambda report: report['role']):
        review = result['review']
        if review is not None:
            for finding in review.findings:
                key = (finding.path, finding.line, finding.category)
                findings_by_key.setdefault(key, []).append((finding, result['role']))

    severity_order = list(Severity)
    for matches in findings_by_key.values():
        reviewers = tuple(role for _, role in matches)
        if len(set(reviewers)) != len(matches):
            # Multiple findings from one reviewer at the same location make the match ambiguous.
            yield from ((finding, (role,)) for finding, role in matches)
            continue
        highest_severity_finding, _ = min(matches, key=lambda match: severity_order.index(match[0].severity))
        yield highest_severity_finding, reviewers


def render_combined_report(reports: list[ReviewerResult], *, github_blob_url: str = '') -> str:
    finding_sections = [
        render_finding(finding, ', '.join(f'[{role}]({role}.md)' for role in reviewers), github_blob_url=github_blob_url)
        for finding, reviewers in consolidated_findings(reports)
    ]
    reviewer_sections = []
    for result in sorted(reports, key=lambda report: report['role']):
        role = result['role']
        provider = result['provider_label']
        status = 'OK' if result['ok'] else 'FAILED'
        review = result['review']
        if review is None:
            body = result['report']
            if result['ok']:
                body = f'Unstructured response.\n\n{body}'
        else:
            body = review.summary
        reviewer_sections.append(f'## {role} ({provider}) — {status}\n\n[Individual report]({role}.md)\n\n{body}')

    return '\n\n'.join([
        '# Findings', *(finding_sections or ['No structured findings.']),
        '# Reviewer results', *reviewer_sections,
    ]).rstrip() + '\n'


def render_github_review(reports: list[ReviewerResult], *, github_blob_url: str) -> str | None:
    findings = [render_finding(finding, github_blob_url=github_blob_url) for finding, _ in consolidated_findings(reports)]
    if findings:
        return '\n\n'.join(findings) + '\n'
    if reports and all(result['review'] is not None for result in reports):
        return 'I found no actionable issues in the reviewed changes.\n'
    return None


def render_inline_review(
    reports: list[ReviewerResult], *, pr_url: str, github_blob_url: str, diff_ranges: dict[str, list[tuple[int, int]]],
) -> str | None:
    comments = []
    review_body = []
    for finding, _ in consolidated_findings(reports):
        if any(start <= finding.line <= end for start, end in diff_ranges.get(finding.path, [])):
            file_hash = hashlib.sha256(finding.path.encode()).hexdigest()
            location = location_link(finding, f'{pr_url}/files#diff-{file_hash}R{finding.line}')
            comments.append(f'{location}\n\n**{finding.title}**\n\n{finding.evidence}\n\n{finding.recommendation}')
        else:
            review_body.append(render_finding(finding, github_blob_url=github_blob_url))
    if not comments:
        return None
    sections = [
        '# Inline comments', 'Open each line and paste the text beneath its link into a separate review comment.',
        '\n\n---\n\n'.join(comments),
    ]
    if review_body:
        sections.extend(['# Review body', *review_body])
    return '\n\n'.join(sections) + '\n'
