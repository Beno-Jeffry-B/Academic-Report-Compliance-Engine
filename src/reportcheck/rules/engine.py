"""Runs every rule and keeps the promise that only measured facts can be errors."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from ..reader.model import Document
from .base import REGISTRY, CouldntCheck, Finding, NothingToCheck
from .loader import Rulebook

NO_PDF = "This needs page numbers. Upload the PDF you exported from Word as well."
MISMATCH = "The PDF and the Word file do not contain the same text. Export the PDF again from this Word file."
CONVERTED = ("This Word file was made from a PDF by a converter, so its spacing, margins and table lines are not the ones you "
             "set. Upload the Word file you wrote the report in.")
NO_CHAPTERS = ("No chapters were found. Give chapter titles the Heading 1 style in Word (or type "
               "\u201cCHAPTER 1\u201d in bold) and check again.")


@dataclass
class RuleResult:
    rule: dict
    outcome: str  # passed | failed | couldnt_check | nothing_to_check
    findings: list[Finding] = field(default_factory=list)
    reason: str = ""

    @property
    def severity(self) -> str | None:
        if not self.findings:
            return None
        return "error" if any(f.severity == "error" for f in self.findings) else "warning"


@dataclass
class CheckRun:
    rulebook: Rulebook
    document: Document
    results: list[RuleResult]

    def by_outcome(self, outcome):
        return [r for r in self.results if r.outcome == outcome]

    @property
    def errors(self):
        return [f for r in self.results for f in r.findings if f.severity == "error"]

    @property
    def warnings(self):
        return [f for r in self.results for f in r.findings if f.severity == "warning"]


def _run_one(rule: dict, doc: Document) -> RuleResult:
    spec = REGISTRY[rule["check"]]
    if spec.needs_chapters and not doc.chapters:
        return RuleResult(rule, "couldnt_check", reason=NO_CHAPTERS)
    if spec.needs_original and doc.converted:
        return RuleResult(rule, "couldnt_check", reason=CONVERTED)
    if spec.needs_pdf and not doc.pages:
        return RuleResult(rule, "couldnt_check", reason=NO_PDF)
    if spec.needs_pdf and doc.alignment.verdict == "mismatch":
        return RuleResult(rule, "couldnt_check", reason=MISMATCH)
    try:
        findings = list(spec.run(doc, **rule.get("params", {})))
    except CouldntCheck as e:
        return RuleResult(rule, "couldnt_check", reason=str(e))
    except NothingToCheck as e:
        return RuleResult(rule, "nothing_to_check", reason=str(e))
    except Exception:
        # A crash must never look like a pass.
        logging.getLogger(__name__).exception("check %s crashed", rule["id"])
        return RuleResult(rule, "couldnt_check", reason="The checker hit an internal problem on this rule.")
    weak_structure = spec.needs_chapters and not doc.structure_certain
    weak_pages = spec.needs_pdf and not doc.alignment.trusted
    for f in findings:
        f.rule_id, f.fix = rule["id"], f.fix or rule["fix"]
        f.certain = f.certain and not weak_structure and not weak_pages
        f.severity = rule["severity"] if f.certain else "warning"
    return RuleResult(rule, "failed" if findings else "passed", findings)


def run_rulebook(doc: Document, rulebook: Rulebook) -> CheckRun:
    return CheckRun(rulebook, doc, [_run_one(r, doc) for r in rulebook.rules])
