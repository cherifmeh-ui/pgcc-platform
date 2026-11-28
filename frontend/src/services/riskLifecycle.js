"""Pure payload helpers for the risk lifecycle UI."""
from __future__ import annotations


def build_methodology_payload(*, code: str, version: str, name: str, description: str = "") -> dict:
    """Build a draft-only method payload; publication status is server controlled."""
    return {
        "code": code.strip(),
        "version": version.strip(),
        "name": name.strip(),
        "description": description.strip() or None,
        "scale_definition": {
            "impact": {"min": 1, "max": 5},
            "likelihood": {"min": 1, "max": 5},
        },
        "scoring_rule": {"type": "impact_x_likelihood"},
    }


def build_assessment_payload(form: dict) -> dict:
    """Build an assessment request without a client-supplied score."""
    return {
        "methodology_id": form["methodology_id"],
        "assessment_kind": form["assessment_kind"],
        "impact": int(form["impact"]),
        "likelihood": int(form["likelihood"]),
        "rationale": form["rationale"].strip(),
        "supersedes_assessment_id": form.get("supersedes_assessment_id") or None,
        "source_kind": form.get("source_kind") or "direct",
        "source_reference": (form.get("source_reference") or "").strip() or None,
    }
