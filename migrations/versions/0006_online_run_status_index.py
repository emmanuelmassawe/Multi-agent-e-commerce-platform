"""Expand-only run-status index built without blocking writes (ADR 0022)."""

from alembic import op

revision = "0006_online_run_status_index"
down_revision = "0005_async_delivery"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.create_index(
            "ix_agent_runs_tenant_status",
            "agent_runs",
            ["tenant_id", "status"],
            postgresql_concurrently=True,
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.drop_index(
            "ix_agent_runs_tenant_status",
            table_name="agent_runs",
            postgresql_concurrently=True,
        )
