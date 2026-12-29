"""Validation of generated reports: schema, citation integrity and the spoiler-safe screen."""

from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError

from ..evidence.evidence import EvidenceItem
from .schema import GeneratedReport

SPOILER_TERMS = re.compile(
    r"\b(dies|died|death of|is killed|was killed|gets killed|killed by|murder(?:s|ed)? (?:by|of)|sacrifices? "
    r"(?:himself|herself|themselves)|betray(?:s|ed|al)|turns out|revealed to be|reveals? (?:himself|herself) "
    r"(?:to be|as)|true identity|real identity|secretly (?:is|was)|the ending|in the end|series ends|story ends|"
    r"finale|final battle|ultimately (?:defeats?|kills?|dies)|defeats? (?:the )?(?:final|main) (?:villain|antagonist)"
    r")\b",
    re.I,
)
_SENT_RE = re.compile(r"(?<=[.!?])\s+")


def parse_report(data: Any) -> tuple[GeneratedReport | None, list[str]]:
    try:
        return GeneratedReport.model_validate(data), []
    except ValidationError as exc:
        errs = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()[:8]]
        return None, errs


def check_citations(report: GeneratedReport, evidence: dict[str, EvidenceItem]) -> tuple[list[str], list[str]]:
    """Returns (errors, warnings). Unknown citation ids are errors; uncited 'facts' become interpretations."""
    errors, warnings = [], []
    for s in report.sections:
        for p in s.paragraphs:
            unknown = [c for c in p.citations if c not in evidence]
            if unknown:
                errors.append(f"section '{s.heading}' cites unknown evidence ids {unknown}")
            if p.kind == "fact" and not p.citations:
                p.kind = "interpretation"
                warnings.append(f"An uncited statement in '{s.heading}' was relabelled as interpretation.")
    return errors, warnings


def spoiler_findings(report: GeneratedReport, low_risk_texts: list[str]) -> list[str]:
    """Sentences containing spoiler language that is NOT already in premise-level (low-risk) evidence.

    Premise synopses legitimately mention e.g. a parent's death that starts the story; those phrases are allowed.
    """
    allowed = " ".join(low_risk_texts).lower()
    findings = []
    texts = [report.summary] + [p.text for s in report.sections for p in s.paragraphs]
    for text in texts:
        for sentence in _SENT_RE.split(text):
            for m in SPOILER_TERMS.finditer(sentence):
                if m.group(0).lower() not in allowed:
                    findings.append(sentence.strip()[:200])
                    break
    return findings
