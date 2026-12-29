"""The percentage FINDINGS_2.md asks for, defined so it cannot mislead.

Each rule that could run counts once: passed 1, warnings only 0.5, any error 0. Counting rules, not
findings, means twelve misplaced captions cost the same as one. Rules that could not run are left
out and reported beside the score. No score is given when under 60% of the relevant rules could
run, so a Word file without its PDF, or a document that is not a report, never gets a flattering one.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

MIN_SHARE = 0.6


@dataclass
class Score:
    percent: int | None
    ran: int
    relevant: int  # everything except "nothing to check"
    passed: int


def score(run) -> Score:
    ran = [r for r in run.results if r.outcome in ("passed", "failed")]
    relevant = len(ran) + len(run.by_outcome("couldnt_check"))
    passed = len(run.by_outcome("passed"))
    points = passed + 0.5 * sum(r.severity == "warning" for r in ran)
    enough = relevant and len(ran) / relevant >= MIN_SHARE
    # Rounded down, so 100 only ever means every rule that ran passed.
    return Score(math.floor(100 * points / len(ran)) if enough else None, len(ran), relevant, passed)
