import json
from enum import StrEnum
from typing import Literal, TypedDict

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


def render_finding(finding: Finding, reviewers: str = '') -> str:
    location = f'`{finding.path}:{finding.line}`'
    if reviewers:
        location += f' · Reported by {reviewers}'
    return (
        f'## {finding.severity.title()} — {finding.title}\n\n'
        f'{location}\n\n{finding.evidence}\n\n'
        f'**Suggested fix:** {finding.recommendation}'
    )


def render_review(review: ReviewOutput) -> str:
    findings = [render_finding(finding) for finding in review.findings]
    return '\n\n'.join([review.summary, *(findings or ['No findings.'])]).strip() + '\n'


def render_combined_report(reports: list[ReviewerResult]) -> str:
    findings_by_key: dict[tuple[str, int, str], list[tuple[Finding, str]]] = {}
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
            for finding in review.findings:
                key = (finding.path, finding.line, finding.category)
                findings_by_key.setdefault(key, []).append((finding, role))
        reviewer_sections.append(f'## {role} ({provider}) — {status}\n\n[Individual report]({role}.md)\n\n{body}')

    # Multiple findings from one reviewer at the same location make the match ambiguous.
    finding_sections = []
    severity_order = list(Severity)
    for matches in findings_by_key.values():
        if len({role for _, role in matches}) != len(matches):
            finding_sections.extend(render_finding(finding, f'[{role}]({role}.md)') for finding, role in matches)
            continue
        highest_severity_finding, _ = min(matches, key=lambda match: severity_order.index(match[0].severity))
        reviewers = ', '.join(f'[{role}]({role}.md)' for _, role in matches)
        finding_sections.append(render_finding(highest_severity_finding, reviewers))

    return '\n\n'.join([
        '# Findings', *(finding_sections or ['No structured findings.']),
        '# Reviewer results', *reviewer_sections,
    ]).rstrip() + '\n'
