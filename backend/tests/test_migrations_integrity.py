"""Static integrity checks for the Alembic revision graph.

These tests intentionally do not require a PostgreSQL instance. Database-backed
upgrade tests remain a separate Phase 0 gate.
"""
from __future__ import annotations

import ast
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations" / "versions"


def _revision_metadata(path: Path) -> tuple[str, str | None]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    metadata: dict[str, object] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in {"revision", "down_revision"}:
                    metadata[target.id] = ast.literal_eval(node.value)
    revision = metadata.get("revision")
    down_revision = metadata.get("down_revision")
    assert isinstance(revision, str), f"{path.name}: missing revision"
    assert down_revision is None or isinstance(down_revision, str), (
        f"{path.name}: down_revision must be a string or None"
    )
    return revision, down_revision


def test_alembic_revision_graph_has_one_root_and_no_orphans() -> None:
    files = sorted(MIGRATIONS_DIR.glob("*.py"))
    assert files, "No Alembic migration files found"

    revisions = [_revision_metadata(path) for path in files]
    revision_ids = [revision for revision, _ in revisions]
    assert len(revision_ids) == len(set(revision_ids)), "Duplicate revision IDs"

    roots = [revision for revision, parent in revisions if parent is None]
    assert roots == ["0001_initial"], f"Expected one baseline root, got {roots}"

    known = set(revision_ids)
    for path, (revision, parent) in zip(files, revisions):
        if parent is not None:
            assert parent in known, f"{path.name}: dangling parent {parent}"

    # The current repository intentionally maintains a single linear history.
    children: dict[str, list[str]] = {revision: [] for revision in known}
    for revision, parent in revisions:
        if parent is not None:
            children[parent].append(revision)
    for revision, child_revisions in children.items():
        assert len(child_revisions) <= 1, (
            f"Unexpected migration branch from {revision}: {child_revisions}"
        )

    # A valid linear history must be reachable end-to-end from the sole root.
    # This catches disconnected cycles that parent-existence checks alone miss.
    current = roots[0]
    visited: set[str] = set()
    while current not in visited:
        visited.add(current)
        next_revisions = children[current]
        if not next_revisions:
            break
        current = next_revisions[0]

    assert current not in visited or not children[current], (
        f"Migration cycle detected at {current}"
    )
    assert visited == known, (
        f"Orphaned migration revisions: {sorted(known - visited)}"
    )
    leaves = [revision for revision, child_revisions in children.items() if not child_revisions]
    assert leaves == [current], f"Expected one migration head, got {leaves}"


def test_baseline_downgrade_is_explicitly_non_destructive() -> None:
    baseline = MIGRATIONS_DIR / "0001_initial.py"
    source = baseline.read_text(encoding="utf-8")
    assert "def downgrade()" in source
    assert "NotImplementedError" in source
    assert "prevent accidental data loss" in source
    assert "CREATE EXTENSION IF NOT EXISTS vector" in source
    assert "baseline_table_names" in source
    assert '"action_verifications"' not in source
    assert '"iso_control_evidence"' not in source
    assert "tables=[Base.metadata.tables[name]" in source

def test_asset_reference_migration_has_safe_duplicate_and_downgrade_guards() -> None:
    migration = MIGRATIONS_DIR / "0020_asset_reference_and_type_constraints.py"
    source = migration.read_text(encoding="utf-8")
    assert "lower(btrim(reference))" in source
    assert "ck_assets_reference_nonblank" in source
    assert "cloud_resource" in source
    assert "Cannot downgrade asset type constraint while cloud_resource assets exist" in source

def test_asset_reference_and_type_migration_has_valid_postgresql_downgrade_guard() -> None:
    migration = MIGRATIONS_DIR / "0020_asset_reference_and_type_constraints.py"
    source = migration.read_text(encoding="utf-8")
    assert "DO $pgcc$" in source
    assert "END $pgcc$;" in source
    assert "DO $\\n" not in source
    assert "cloud_resource" in source

def test_supplier_open_access_unique_index_matches_model_and_migration() -> None:
    migration = MIGRATIONS_DIR / "0016_supplier_access_requests.py"
    migration_source = migration.read_text(encoding="utf-8")
    model_source = (
        MIGRATIONS_DIR.parent.parent / "app" / "models" / "supplier.py"
    ).read_text(encoding="utf-8")

    index_name = "uq_supplier_access_requests_open_link"
    predicate = "status IN ('Demandé', 'Approuvé', 'Suspendu')"
    assert index_name in migration_source
    assert index_name in model_source
    assert predicate in migration_source
    assert predicate in model_source
    assert "unique=True" in model_source


def test_supplier_risk_snapshot_month_is_unique_in_model_and_migration() -> None:
    migration = MIGRATIONS_DIR / "0019_supplier_risk_snapshots.py"
    migration_source = migration.read_text(encoding="utf-8")
    model_source = (
        MIGRATIONS_DIR.parent.parent / "app" / "models" / "supplier.py"
    ).read_text(encoding="utf-8")

    constraint = "uq_supplier_risk_snapshots_month"
    assert constraint in migration_source
    assert constraint in model_source
    assert "snapshot_month" in migration_source
    assert "snapshot_month" in model_source


def test_refresh_token_sessions_migration_is_linked_and_revocable():
    migration = MIGRATIONS_DIR / "0021_refresh_token_sessions.py"
    source = migration.read_text(encoding="utf-8")
    assert 'revision = "0021_refresh_token_sessions"' in source
    assert 'down_revision = "0020_asset_ref_type"' in source
    assert "token_jti_hash" in source
    assert "revoked_at" in source
    assert "replaced_by_jti_hash" in source
    assert "expires_at" in source
    assert 'ondelete="CASCADE"' in source
    model = (MIGRATIONS_DIR.parent.parent / "app" / "models" / "refresh_token_session.py").read_text(encoding="utf-8")
    assert 'ondelete="CASCADE"' in model


def test_refresh_endpoint_uses_persisted_session_and_replay_revocation():
    endpoint = MIGRATIONS_DIR.parent.parent / "app" / "api" / "v1" / "endpoints" / "auth.py"
    source = endpoint.read_text(encoding="utf-8")
    assert "RefreshTokenSession" in source
    assert "with_for_update()" in source
    assert "reused" in source.lower() or "Réutilisation" in source
    assert "@router.post(\"/logout\"" in source


def test_refresh_token_hash_has_unique_constraint_without_redundant_index():
    migration = MIGRATIONS_DIR / "0021_refresh_token_sessions.py"
    source = migration.read_text(encoding="utf-8")
    assert 'sa.UniqueConstraint("token_jti_hash", name="uq_refresh_token_sessions_jti_hash")' in source
    assert 'op.create_index("ix_refresh_token_sessions_token_jti_hash"' not in source


def test_password_change_revokes_existing_refresh_sessions():
    endpoint = MIGRATIONS_DIR.parent.parent / "app" / "api" / "v1" / "endpoints" / "auth.py"
    source = endpoint.read_text(encoding="utf-8")
    change_password = source.split('@router.post("/change-password"', 1)[1].split('@router.post("/refresh"', 1)[0]
    assert "RefreshTokenSession.user_id == user.id" in change_password
    assert "revoked_at=user.password_changed_at" in change_password


def test_refresh_denial_revokes_active_sessions():
    endpoint = MIGRATIONS_DIR.parent.parent / "app" / "api" / "v1" / "endpoints" / "auth.py"
    source = endpoint.read_text(encoding="utf-8")
    refresh = source.split('@router.post("/refresh"', 1)[1].split('@router.post("/logout"', 1)[0]
    denial = refresh.split("if denial_reason:", 1)[1].split("token_hash =", 1)[0]
    assert "RefreshTokenSession.user_id == user.id" in denial
    assert "revoked_at=_now()" in denial
    assert "await db.commit()" in denial


def test_refresh_and_password_change_lock_user_row_before_session_mutations():
    endpoint = MIGRATIONS_DIR.parent.parent / "app" / "api" / "v1" / "endpoints" / "auth.py"
    source = endpoint.read_text(encoding="utf-8")
    change_password = source.split('@router.post("/change-password"', 1)[1].split('@router.post("/refresh"', 1)[0]
    refresh = source.split('@router.post("/refresh"', 1)[1].split('@router.post("/logout"', 1)[0]
    assert "select(User).where(User.email == email).with_for_update()" in change_password
    assert "select(User).where(User.email == email).with_for_update()" in refresh


def test_refresh_session_model_is_registered_in_development_create_all():
    main = MIGRATIONS_DIR.parent.parent / "app" / "main.py"
    source = main.read_text(encoding="utf-8")
    assert "refresh_token_session" in source


def test_refresh_replay_revocation_is_committed_before_rejection():
    endpoint = MIGRATIONS_DIR.parent.parent / "app" / "api" / "v1" / "endpoints" / "auth.py"
    source = endpoint.read_text(encoding="utf-8")
    refresh = source.split('@router.post("/refresh"', 1)[1].split('@router.post("/logout"', 1)[0]
    replay = refresh.split("if session.revoked_at is not None:", 1)[1]
    revocation = replay.split("raise HTTPException", 1)[0]
    assert "update(RefreshTokenSession)" in revocation
    assert "revoked_at=now" in revocation
    assert "await db.commit()" in revocation
    # Commit must precede the rejection, otherwise the revocation would be rolled back.
    assert revocation.index("await db.commit()") < replay.index("raise HTTPException")


def test_refresh_rotation_locks_user_before_refresh_session():
    endpoint = MIGRATIONS_DIR.parent.parent / "app" / "api" / "v1" / "endpoints" / "auth.py"
    source = endpoint.read_text(encoding="utf-8")
    refresh = source.split('@router.post("/refresh"', 1)[1].split('@router.post("/logout"', 1)[0]
    user_lock = refresh.index("select(User).where(User.email == email).with_for_update()")
    session_lock = refresh.index("select(RefreshTokenSession).where(RefreshTokenSession.token_jti_hash == token_hash).with_for_update()")
    assert user_lock < session_lock


def test_asset_reference_index_upgrade_and_downgrade_are_symmetrical():
    migration = MIGRATIONS_DIR / "0020_asset_reference_and_type_constraints.py"
    source = migration.read_text(encoding="utf-8")
    upgrade = source.split("def upgrade() -> None:", 1)[1].split("def downgrade() -> None:", 1)[0]
    downgrade = source.split("def downgrade() -> None:", 1)[1]
    assert 'sa.text("lower(btrim(reference))")' in upgrade
    assert 'sa.text("lower(reference)")' in downgrade
    assert "Cannot downgrade asset type constraint" in downgrade


def test_action_iso_link_migration_is_idempotent_and_guards_existing_schema():
    migration = MIGRATIONS_DIR / "0004_action_iso_links.py"
    source = migration.read_text(encoding="utf-8")
    assert "inspector.get_columns(\"action_items\")" in source
    assert "if \"iso_control_id\" not in columns" in source
    assert "if \"iso_assessment_id\" not in columns" in source
    assert "inspector.get_foreign_keys(\"action_items\")" in source
    assert "inspector.get_indexes(\"action_items\")" in source


def test_asset_inventory_migration_guards_existing_baseline_tables():
    source = (MIGRATIONS_DIR / "0006_asset_inventory.py").read_text(encoding="utf-8")
    upgrade = source.split("def upgrade() -> None:", 1)[1].split("def downgrade() -> None:", 1)[0]
    downgrade = source.split("def downgrade() -> None:", 1)[1]
    assert 'has_table("assets")' in upgrade
    assert 'has_table("asset_relationships")' in upgrade
    assert 'has_table("assets")' in downgrade
    assert 'has_table("asset_relationships")' in downgrade
    assert "get_indexes(\"assets\")" in upgrade
    assert "get_indexes(\"asset_relationships\")" in upgrade


def test_all_migrations_are_valid_python():
    for migration in MIGRATIONS_DIR.glob("*.py"):
        ast.parse(migration.read_text(encoding="utf-8"), filename=str(migration))


def test_asset_risk_links_migration_guards_baseline_overlap():
    source = (MIGRATIONS_DIR / "0007_asset_risk_links.py").read_text(encoding="utf-8")
    upgrade = source.split("def upgrade() -> None:", 1)[1].split("def downgrade() -> None:", 1)[0]
    downgrade = source.split("def downgrade() -> None:", 1)[1]
    assert 'has_table("asset_risk_links")' in upgrade
    assert "get_indexes(\"asset_risk_links\")" in upgrade
    assert 'has_table("asset_risk_links")' in downgrade
    assert "ix_asset_risk_links_asset_id" in downgrade
    assert "ix_asset_risk_links_risk_id" in downgrade


def test_asset_filter_index_migration_guards_existing_indexes():
    source = (MIGRATIONS_DIR / "0009_asset_inventory_filter_indexes.py").read_text(encoding="utf-8")
    assert "get_indexes(\"assets\")" in source
    for index_name in ("ix_assets_owner", "ix_assets_location", "ix_assets_lifecycle_status", "ix_assets_criticality", "ix_assets_classification"):
        assert index_name in source


def test_asset_risk_delete_policy_migration_inspects_existing_fk():
    source = (MIGRATIONS_DIR / "0010_asset_risk_restrict_delete.py").read_text(encoding="utf-8")
    assert "get_foreign_keys(\"asset_risk_links\")" in source
    assert 'ondelete="RESTRICT"' in source
    assert 'ondelete="RESTRICT"' in source


def test_asset_reference_ci_migration_guards_existing_index():
    source = (MIGRATIONS_DIR / "0011_asset_reference_case_insensitive.py").read_text(encoding="utf-8")
    assert "get_indexes(\"assets\")" in source
    assert "uq_assets_reference_ci" in source


def test_supplier_register_migration_guards_existing_tables_and_indexes():
    source = (MIGRATIONS_DIR / "0012_supplier_register.py").read_text(encoding="utf-8")
    upgrade = source.split("def upgrade() -> None:", 1)[1].split("def downgrade() -> None:", 1)[0]
    downgrade = source.split("def downgrade() -> None:", 1)[1]
    assert 'has_table("suppliers")' in upgrade
    assert 'has_table("supplier_contacts")' in upgrade
    assert "get_indexes(\"suppliers\")" in upgrade
    assert "get_indexes(\"supplier_contacts\")" in upgrade
    assert 'has_table("suppliers")' in downgrade
    assert 'has_table("supplier_contacts")' in downgrade


def test_supplier_contract_migration_guards_existing_table_and_indexes():
    source = (MIGRATIONS_DIR / "0013_supplier_contracts.py").read_text(encoding="utf-8")
    upgrade = source.split("def upgrade() -> None:", 1)[1].split("def downgrade() -> None:", 1)[0]
    downgrade = source.split("def downgrade() -> None:", 1)[1]
    assert 'has_table("supplier_contracts")' in upgrade
    assert "get_indexes(\"supplier_contracts\")" in upgrade
    assert 'has_table("supplier_contracts")' in downgrade


def test_supplier_assessment_and_relationship_migrations_guard_baseline_overlap():
    cases = {
        "0014_supplier_assessments.py": "supplier_assessments",
        "0015_supplier_asset_links.py": "supplier_asset_links",
        "0016_supplier_access_requests.py": "supplier_access_requests",
        "0017_supplier_access_reviews.py": "supplier_access_reviews",
        "0018_supplier_risk_links.py": "supplier_risk_links",
        "0019_supplier_risk_snapshots.py": "supplier_risk_snapshots",
    }
    for filename, table in cases.items():
        source = (MIGRATIONS_DIR / filename).read_text(encoding="utf-8")
        upgrade = source.split("def upgrade() -> None:", 1)[1].split("def downgrade() -> None:", 1)[0]
        downgrade = source.split("def downgrade() -> None:", 1)[1]
        assert f'has_table("{table}")' in upgrade, filename
        assert f'has_table("{table}")' in downgrade, filename
        assert "get_indexes(" in upgrade, filename


def test_asset_constraint_migration_guards_existing_objects():
    source = (MIGRATIONS_DIR / "0020_asset_reference_and_type_constraints.py").read_text(encoding="utf-8")
    assert "get_indexes(\"assets\")" in source
    assert "get_check_constraints(\"assets\")" in source
    assert "ck_assets_reference_nonblank" in source
    assert "uq_assets_reference_ci" in source


def test_refresh_token_session_migration_guards_baseline_overlap():
    source = (MIGRATIONS_DIR / "0021_refresh_token_sessions.py").read_text(encoding="utf-8")
    upgrade = source.split("def upgrade() -> None:", 1)[1].split("def downgrade() -> None:", 1)[0]
    downgrade = source.split("def downgrade() -> None:", 1)[1]
    assert 'has_table("refresh_token_sessions")' in upgrade
    assert "get_indexes(\"refresh_token_sessions\")" in upgrade
    assert 'has_table("refresh_token_sessions")' in downgrade


def test_asset_application_cardinality_migration_guards_missing_constraint():
    source = (MIGRATIONS_DIR / "0008_asset_application_cardinality.py").read_text(encoding="utf-8")
    upgrade = source.split("def upgrade() -> None:", 1)[1].split("def downgrade() -> None:", 1)[0]
    downgrade = source.split("def downgrade() -> None:", 1)[1]
    assert 'has_table("assets")' in upgrade
    assert "get_unique_constraints(\"assets\")" in upgrade
    assert 'constraint.get("column_names") == ["application_id"]' in upgrade
    assert 'has_table("assets")' in downgrade
    assert "HAVING COUNT(*) > 1" in downgrade
    assert "Cannot downgrade 0008" in downgrade


def test_alembic_revision_ids_fit_version_column():
    for migration in MIGRATIONS_DIR.glob("*.py"):
        revision, _ = _revision_metadata(migration)
        assert len(revision) <= 32, f"{migration.name}: revision ID exceeds alembic_version.version_num length"


def test_document_filename_unique_migration_matches_model_and_guards_duplicates():
    migration = MIGRATIONS_DIR / "0022_document_filename_unique.py"
    migration_source = migration.read_text(encoding="utf-8")
    model_source = (
        MIGRATIONS_DIR.parent.parent / "app" / "models" / "document.py"
    ).read_text(encoding="utf-8")
    assert 'revision = "0022_document_filename_unique"' in migration_source
    assert 'down_revision = "0021_refresh_token_sessions"' in migration_source
    assert "uq_documents_filename_ci" in migration_source
    assert "lower(btrim(filename))" in migration_source
    assert "HAVING COUNT(*) > 1" in migration_source
    assert "Resolve duplicates" in migration_source
    assert "uq_documents_filename_ci" in model_source
    assert "postgresql_where" in model_source
    assert "btrim(filename)" in model_source
    assert "op.drop_index" in migration_source


def test_security_log_append_only_migration_has_mutation_guards():
    migration = MIGRATIONS_DIR / "0023_security_logs_append_only.py"
    source = migration.read_text(encoding="utf-8")
    assert 'revision = "0023_security_logs_append_only"' in source
    assert 'down_revision = "0022_document_filename_unique"' in source
    assert "BEFORE UPDATE OR DELETE ON security_logs" in source
    assert "BEFORE TRUNCATE ON security_logs" in source
    assert "ERRCODE = '55000'" in source
    assert "DROP TRIGGER IF EXISTS" in source
    assert "DROP FUNCTION IF EXISTS" in source


def test_audit_outbox_migration_is_idempotent_and_links_immutable_logs():
    migration = MIGRATIONS_DIR / "0024_audit_outbox.py"
    source = migration.read_text(encoding="utf-8")
    outbox_model = (
        MIGRATIONS_DIR.parent.parent / "app" / "models" / "audit_outbox.py"
    ).read_text(encoding="utf-8")
    log_model = (
        MIGRATIONS_DIR.parent.parent / "app" / "models" / "security_log.py"
    ).read_text(encoding="utf-8")
    assert 'revision = "0024_audit_outbox"' in source
    assert 'down_revision = "0023_security_logs_append_only"' in source
    assert "op.create_table(" in source
    assert '"audit_outbox"' in source
    assert "JSONB" in source
    assert "delivered_at" in source
    assert "attempts" in source
    assert "event_id" in source
    assert "uq_security_logs_event_id" in source
    assert "audit_outbox" in outbox_model
    assert "ix_audit_outbox_pending" in outbox_model
    assert "event_id" in log_model
    assert "op.drop_table(" in source


def test_auth_rate_limit_bucket_migration_and_model_are_aligned():
    migration = MIGRATIONS_DIR / "0026_auth_rate_limit_buckets.py"
    source = migration.read_text(encoding="utf-8")
    model = (
        MIGRATIONS_DIR.parent.parent / "app" / "models" / "auth_rate_limit_bucket.py"
    ).read_text(encoding="utf-8")
    assert 'revision = "0026_auth_rate_limit_buckets"' in source
    assert 'down_revision = "0025_user_auth_version"' in source
    assert '"auth_rate_limit_buckets"' in source
    assert "bucket_key" in source and "bucket_key" in model
    assert "blocked_until" in source and "blocked_until" in model
    assert "ck_auth_rate_limit_buckets_attempts_nonnegative" in source
    assert "ix_auth_rate_limit_buckets_updated_at" in source
    assert "inspector.has_table(_TABLE)" in source
    assert "get_indexes(_TABLE)" in source
    assert "get_check_constraints(_TABLE)" in source


def test_auth_rate_limit_model_is_registered_for_alembic_autogeneration():
    env_source = (MIGRATIONS_DIR.parent / "env.py").read_text(encoding="utf-8")
    assert "auth_rate_limit_bucket" in env_source
    assert "action_verification" in env_source
    assert "iso_control_evidence" in env_source


def test_document_sha256_migration_is_linked_and_backfills_existing_binaries():
    migration = MIGRATIONS_DIR / "0027_document_file_sha256.py"
    source = migration.read_text(encoding="utf-8")
    assert 'revision = "0027_document_file_sha256"' in source
    assert 'down_revision = "0026_auth_rate_limit_buckets"' in source
    assert 'sa.Column(_COLUMN, sa.String(length=64), nullable=True)' in source
    assert "hashlib.sha256(bytes(row.file_data)).hexdigest()" in source
    assert "_BATCH_SIZE = 100" in source
    assert "file_data.is_not(None)" in source
    assert "op.drop_column(_TABLE, _COLUMN)" in source


def test_document_acl_migration_adds_owner_department_and_restrictive_fk():
    migration = MIGRATIONS_DIR / "0028_document_acl.py"
    source = migration.read_text(encoding="utf-8")
    model = (
        MIGRATIONS_DIR.parent.parent / "app" / "models" / "document.py"
    ).read_text(encoding="utf-8")
    env_source = (MIGRATIONS_DIR.parent / "env.py").read_text(encoding="utf-8")

    assert 'revision = "0028_document_acl"' in source
    assert 'down_revision = "0027_document_file_sha256"' in source
    assert '"owner_id"' in source and '"department"' in source
    assert 'ondelete="RESTRICT"' in source
    assert "ix_documents_owner_id" in source
    assert "ix_documents_department" in source
    assert 'ForeignKey("users.id", ondelete="RESTRICT", name="fk_documents_owner_id_users")' in model
    assert "owner_id" in model and "department" in model
    assert "document" in env_source
    assert "op.drop_column" in source



def test_risk_integrity_migration_matches_model_and_guards_legacy_data():
    migration = MIGRATIONS_DIR / "0030_risk_integrity_constraints.py"
    source = migration.read_text(encoding="utf-8")
    model = (
        MIGRATIONS_DIR.parent.parent / "app" / "models" / "risk.py"
    ).read_text(encoding="utf-8")
    assert 'revision = "0030_risk_integrity_constraints"' in source
    assert 'down_revision = "0029_supplier_access_link_scope"' in source
    for constraint in (
        "ck_risks_impact_range",
        "ck_risks_likelihood_range",
        "ck_risks_score_consistency",
        "ck_risks_ref_nonblank",
        "uq_risks_ref_ci",
    ):
        assert constraint in source
        assert constraint in model
    assert "risk_level <> impact * likelihood" in source
    assert "lower(btrim(ref))" in source
    assert "no automatic data rewrite" in source.lower()
    assert "def downgrade() -> None:" in source



def test_risk_action_restrict_migration_matches_models_and_preserves_history():
    migration = MIGRATIONS_DIR / "0031_risk_action_restrict.py"
    source = migration.read_text(encoding="utf-8")
    action_model = (
        MIGRATIONS_DIR.parent.parent / "app" / "models" / "action_item.py"
    ).read_text(encoding="utf-8")
    risk_model = (
        MIGRATIONS_DIR.parent.parent / "app" / "models" / "risk.py"
    ).read_text(encoding="utf-8")
    assert 'revision = "0031_risk_action_restrict"' in source
    assert 'down_revision = "0030_risk_integrity_constraints"' in source
    assert "fk_action_items_risk_id_risks_restrict" in source
    assert 'ondelete="RESTRICT"' in source
    assert 'ondelete="RESTRICT"' in action_model
    assert 'passive_deletes="all"' in risk_model
    assert "delete-orphan" not in risk_model
    assert 'ondelete="RESTRICT"' in source



def test_audit_evidence_link_migration_enforces_scope_and_append_only_history():
    migration = MIGRATIONS_DIR / "0048_audit_evidence_links.py"
    source = migration.read_text(encoding="utf-8")
    model_source = (
        MIGRATIONS_DIR.parent.parent / "app" / "models" / "audit.py"
    ).read_text(encoding="utf-8")
    assert 'revision = "0048_audit_evidence_links"' in source
    assert 'down_revision = "0047_audit_report_versions"' in source
    assert "ck_audit_evidence_links_single_target" in source
    assert "ck_audit_evidence_links_rationale_nonblank" in source
    assert "uq_audit_evidence_link_events_sequence" in source
    assert "pgcc_validate_audit_evidence_link_target" in source
    assert "trg_audit_evidence_links_target_consistency" in source
    assert "trg_audit_evidence_links_immutable" in source
    assert "trg_audit_evidence_link_events_append_only" in source
    assert 'ondelete="RESTRICT"' in source
    assert "class AuditEvidenceLink" in model_source
    assert "class AuditEvidenceLinkEvent" in model_source


def test_audit_evidence_link_api_pins_document_hash_and_checks_acl_and_integrity():
    endpoint = (
        MIGRATIONS_DIR.parent.parent / "app" / "api" / "v1" / "endpoints" / "audits.py"
    )
    source = endpoint.read_text(encoding="utf-8")
    create = source.split('async def create_engagement_evidence_link(', 1)[1].split(
        '@router.get(\\"/evidence/{evidence_link_id}/events\\"', 1
    )[0]
    assert ".with_for_update()" in create
    assert "can_read_document(current_user, document)" in create
    assert "document_integrity_valid(document)" in create
    assert "file_sha256=document.file_sha256" in create
    assert 'sequence_number=1' in create
    assert "await enqueue_audit_event(" in create
    assert "await db.commit()" in create
    assert "await db.rollback()" in create


def test_audit_evidence_reactivation_revalidates_document_integrity():
    endpoint = (
        MIGRATIONS_DIR.parent.parent / "app" / "api" / "v1" / "endpoints" / "audits.py"
    )
    source = endpoint.read_text(encoding="utf-8")
    transition = source.split("async def add_audit_evidence_link_event(", 1)[1]
    assert "select(AuditEvidenceLink)" in transition
    assert ".with_for_update()" in transition
    assert "document_integrity_valid(document)" in transition
    assert "document.file_sha256 != link.file_sha256" in transition
    assert "uq_audit_evidence_link_events_sequence" in (
        MIGRATIONS_DIR / "0048_audit_evidence_links.py"
    ).read_text(encoding="utf-8")
