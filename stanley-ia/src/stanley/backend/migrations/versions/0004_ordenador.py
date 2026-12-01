"""computer engine (bloque 11)

Tareas del ordenador, registro de actividad, autorizaciones y procesos gestionados.

Revision ID: 0004_ordenador
Revises: 0003_misiones
Create Date: 2026-12-01 08:28:18.897149

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004_ordenador"
down_revision: str | Sequence[str] | None = "0003_misiones"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "computer_tasks",
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("template", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("requested_by", sa.String(length=100), nullable=False),
        sa.Column("workdir", sa.String(length=1000), nullable=False),
        sa.Column("steps", sa.JSON(), nullable=False),
        sa.Column("tools", sa.JSON(), nullable=False),
        sa.Column("permissions", sa.JSON(), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("errors", sa.JSON(), nullable=False),
        sa.Column("timeout_s", sa.Float(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_computer_tasks")),
    )
    with op.batch_alter_table("computer_tasks", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_computer_tasks_status"), ["status"], unique=False)
    op.create_table(
        "computer_actions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("task_id", sa.String(length=36), nullable=True),
        sa.Column("step_key", sa.String(length=20), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor", sa.String(length=100), nullable=False),
        sa.Column("requested", sa.Text(), nullable=False),
        sa.Column("executed", sa.Text(), nullable=False),
        sa.Column("tool", sa.String(length=40), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("error", sa.Text(), nullable=False),
        sa.Column("duration_ms", sa.Float(), nullable=False),
        sa.Column("threats", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["computer_tasks.id"],
            name=op.f("fk_computer_actions_task_id_computer_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_computer_actions")),
    )
    with op.batch_alter_table("computer_actions", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_computer_actions_task_id"), ["task_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_computer_actions_ts"), ["ts"], unique=False)
    op.create_table(
        "computer_approvals",
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("step_key", sa.String(length=20), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=300), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("binding", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by", sa.String(length=100), nullable=True),
        sa.Column("reason", sa.String(length=300), nullable=False),
        sa.Column("used", sa.Boolean(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["computer_tasks.id"],
            name=op.f("fk_computer_approvals_task_id_computer_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_computer_approvals")),
    )
    with op.batch_alter_table("computer_approvals", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_computer_approvals_task_id"), ["task_id"], unique=False
        )
    op.create_table(
        "computer_processes",
        sa.Column("task_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("argv", sa.JSON(), nullable=False),
        sa.Column("cwd", sa.String(length=1000), nullable=False),
        sa.Column("pid", sa.Integer(), nullable=True),
        sa.Column("port", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("exit_code", sa.Integer(), nullable=True),
        sa.Column("log_path", sa.String(length=1000), nullable=False),
        sa.Column("started_by", sa.String(length=100), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["computer_tasks.id"],
            name=op.f("fk_computer_processes_task_id_computer_tasks"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_computer_processes")),
    )
    with op.batch_alter_table("computer_processes", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_computer_processes_task_id"), ["task_id"], unique=False
        )


def downgrade() -> None:
    """Downgrade schema."""
    for table in ("computer_processes", "computer_approvals", "computer_actions"):
        op.drop_table(table)
    op.drop_table("computer_tasks")
