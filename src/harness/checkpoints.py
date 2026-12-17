"""Durable inputs and per-reviewer results for resume and follow-up."""
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from pydantic import BaseModel

from harness.reports import (
    Finding, FollowUpOutput, ReviewerResult, TriageResult, consolidated_findings, triage_decisions_map,
)


class ReviewRun(BaseModel):
    repo: Path
    base: str
    provider: str
    pr: int | None
    agents: list[str] = []
    pr_url: str = ''
    parent: str = ''
    previous: dict[str, list[Finding]] = {}
    triage: bool = True
    head: str = ''
    parent_head: str = ''
    full: bool = False


class Checkpoint(BaseModel):
    run: ReviewRun
    fingerprint: str
    diff_ranges: dict[str, list[tuple[int, int]]] | None = None


def load_checkpoint(directory: Path) -> Checkpoint:
    if not (directory / 'checkpoint.sqlite3').is_file():
        raise ValueError(f'No checkpoint for {directory.name}. Start a new harness review.')
    with closing(sqlite3.connect(directory / 'checkpoint.sqlite3')) as db:
        row = db.execute('SELECT metadata FROM checkpoint').fetchone()
    if row is None:
        raise ValueError(f'Run {directory.name} has no saved review inputs. Start a new harness review.')
    return Checkpoint.model_validate_json(row[0])


@contextmanager
def locked_run(directory: Path, initial: Checkpoint | None = None):
    """SQLite releases the writer lock even if the CLI is killed mid-review."""
    with closing(sqlite3.connect(directory / 'checkpoint.sqlite3', timeout=0)) as db:
        if initial is not None:
            db.execute('CREATE TABLE checkpoint (metadata TEXT NOT NULL)')
            db.execute('INSERT INTO checkpoint VALUES (?)', (initial.model_dump_json(),))
            db.commit()
        try:
            db.execute('BEGIN IMMEDIATE')
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode == sqlite3.SQLITE_BUSY:
                raise ValueError(f'Run {directory.name} is already active. Try again when it finishes.') from exc
            raise
        yield


def save_result(directory: Path, result: ReviewerResult):
    # A role can finish while its siblings are still running or the process is interrupted.
    path = directory / 'checkpoints' / f'{result.role}.json'
    temporary = path.with_suffix('.tmp')
    temporary.write_text(result.model_dump_json(), encoding='utf-8')
    temporary.replace(path)


def saved_results(directory: Path) -> dict[str, ReviewerResult]:
    results = {}
    for path in sorted((directory / 'checkpoints').glob('*.json')):
        if path.name == 'triage.json':
            continue
        result = ReviewerResult.model_validate_json(path.read_bytes())
        results[result.role] = result
    return results


def save_triage(directory: Path, result: TriageResult):
    path = directory / 'checkpoints' / 'triage.json'
    temporary = path.with_suffix('.tmp')
    temporary.write_text(result.model_dump_json(), encoding='utf-8')
    temporary.replace(path)


def saved_triage(directory: Path) -> TriageResult | None:
    path = directory / 'checkpoints' / 'triage.json'
    if not path.is_file():
        return None
    return TriageResult.model_validate_json(path.read_bytes())


def outstanding_findings(
    run: ReviewRun, results: dict[str, ReviewerResult], triage: TriageResult | None = None,
) -> dict[str, list[Finding]]:
    previous: dict[str, list[Finding]] = {}
    decisions = triage_decisions_map(triage)
    for number, item in enumerate(consolidated_findings(list(results.values())), 1):
        decision = decisions.get(number)
        if decision and decision.disposition in ('drop', 'follow_up_issue'):
            continue
        previous.setdefault(item.roles[0], []).append(item.finding)
    for role, findings in run.previous.items():
        result = results.get(role)
        checks = result.review.assessments if result and isinstance(result.review, FollowUpOutput) else []
        verified = {check.number for check in checks if check.status != 'unverified'}
        for number, finding in enumerate(findings, 1):
            if number not in verified:
                previous.setdefault(role, []).append(finding)
    return previous
