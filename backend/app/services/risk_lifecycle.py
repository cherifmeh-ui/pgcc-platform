"""Deterministic scoring for the currently supported methodology contract."""
from app.models.risk_lifecycle import RiskMethodology


def calculate_methodology_score(
    methodology: RiskMethodology, impact: int, likelihood: int
) -> int:
    """Calculate a score only when the stored, versioned rule is supported."""
    if methodology.status != "active":
        raise ValueError("La méthodologie doit être active pour produire une évaluation.")
    if methodology.scale_definition != {
        "impact": {"min": 1, "max": 5},
        "likelihood": {"min": 1, "max": 5},
    }:
        raise ValueError("Échelle de méthodologie non prise en charge.")
    if methodology.scoring_rule != {"type": "impact_x_likelihood"}:
        raise ValueError("Règle de calcul de méthodologie non prise en charge.")
    if isinstance(impact, bool) or not isinstance(impact, int) or not 1 <= impact <= 5:
        raise ValueError("Impact doit être un entier entre 1 et 5.")
    if isinstance(likelihood, bool) or not isinstance(likelihood, int) or not 1 <= likelihood <= 5:
        raise ValueError("Vraisemblance doit être un entier entre 1 et 5.")
    return impact * likelihood
