"""Schema and migration guards for the risk lifecycle foundation."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]


def test_risk_lifecycle_models_are_registered_for_alembic_and_development():
    env = (ROOT / "migrations" / "env.py").read_text(encoding="utf-8")
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    model = (ROOT / "app" / "models" / "risk_lifecycle.py").read_text(encoding="utf-8")
    assert "risk_lifecycle" in env
    assert "risk_lifecycle" in main
    assert "class RiskMethodology" in model
    assert "class RiskAssessment" in model


def test_risk_lifecycle_migration_is_additive_and_append_only():
    migration = ROOT / "migrations" / "versions" / "0032_risk_assessment_foundation.py"
    source = migration.read_text(encoding="utf-8")
    ast.parse(source)
    assert 'revision = "0032_risk_assessment_foundation"' in source
    assert 'down_revision = "0031_risk_action_restrict"' in source
    assert 'ondelete="RESTRICT"' in source
    assert "trg_risk_assessments_append_only" in source
    assert "trg_risk_methodologies_immutable" in source
    assert "pgcc_prevent_published_risk_methodology_mutation" in source
    assert "BEFORE UPDATE OR DELETE" in source
    assert "DROP TABLE" not in source.split("def upgrade() -> None:", 1)[1].split("def downgrade() -> None:", 1)[0]
    assert "CREATE" not in source.split("def upgrade() -> None:", 1)[1].split("def downgrade() -> None:", 1)[0] or "CREATE TRIGGER" in source


def test_no_legacy_risk_assessments_or_methodologies_are_fabricated():
    migration = (ROOT / "migrations" / "versions" / "0032_risk_assessment_foundation.py").read_text(encoding="utf-8")
    assert "INSERT INTO risk_methodologies" not in migration
    assert "INSERT INTO risk_assessments" not in migration


def test_treatment_proposal_migration_is_append_only_and_scope_guarded():
    migration = ROOT / "migrations" / "versions" / "0033_risk_treatment_proposals.py"
    source = migration.read_text(encoding="utf-8")
    ast.parse(source)
    assert 'revision = "0033_risk_treatment_proposals"' in source
    assert 'down_revision = "0032_risk_assessment_foundation"' in source
    assert "trg_risk_treatment_decisions_append_only" in source
    assert "trg_risk_treatment_action_links_append_only" in source
    assert "trg_risk_treatment_action_link_scope" in source
    assert "pgcc_validate_risk_treatment_action_link_scope" in source
    assert "uq_risk_treatment_decision_supersedes_once" in source
