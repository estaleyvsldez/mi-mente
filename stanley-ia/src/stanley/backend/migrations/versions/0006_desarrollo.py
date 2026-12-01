"""stanley dev (bloque 13)

Proyectos de software, plan de tareas, ejecuciones (pruebas, revisión, depuración) y errores
detectados. Migración aditiva: no modifica tablas anteriores.

Revision ID: 0006_desarrollo
Revises: 0005_seguridad
Create Date: 2026-12-01 15:20:23.323833

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006_desarrollo"
down_revision: str | Sequence[str] | None = "0005_seguridad"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "dev_projects",
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("idea", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("origin", sa.String(length=20), nullable=False),
        sa.Column("path", sa.String(length=1000), nullable=False),
        sa.Column("stage", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("blocked_reason", sa.String(length=40), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("stages_done", sa.JSON(), nullable=False),
        sa.Column("spec", sa.JSON(), nullable=False),
        sa.Column("design", sa.JSON(), nullable=False),
        sa.Column("questions", sa.JSON(), nullable=False),
        sa.Column("answers", sa.JSON(), nullable=False),
        sa.Column("notes", sa.JSON(), nullable=False),
        sa.Column("files", sa.JSON(), nullable=False),
        sa.Column("report", sa.JSON(), nullable=False),
        sa.Column("owner", sa.String(length=100), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_dev_projects_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dev_projects")),
        sa.UniqueConstraint("project_id", name=op.f("uq_dev_projects_project_id")),
    )
    with op.batch_alter_table("dev_projects", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_dev_projects_status"), ["status"], unique=False)

    op.create_table(
        "dev_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("dev_project_id", sa.String(length=36), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("commit", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("actor", sa.String(length=100), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["dev_project_id"],
            ["dev_projects.id"],
            name=op.f("fk_dev_runs_dev_project_id_dev_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dev_runs")),
    )
    with op.batch_alter_table("dev_runs", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_dev_runs_dev_project_id"), ["dev_project_id"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_dev_runs_ts"), ["ts"], unique=False)

    op.create_table(
        "dev_tasks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("dev_project_id", sa.String(length=36), nullable=False),
        sa.Column("key", sa.String(length=40), nullable=False),
        sa.Column("level", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("stage", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("depends_on", sa.JSON(), nullable=False),
        sa.Column("tests", sa.JSON(), nullable=False),
        sa.Column("deliverables", sa.JSON(), nullable=False),
        sa.Column("result", sa.Text(), nullable=False),
        sa.Column("error", sa.Text(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["dev_project_id"],
            ["dev_projects.id"],
            name=op.f("fk_dev_tasks_dev_project_id_dev_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dev_tasks")),
        sa.UniqueConstraint("dev_project_id", "key", name="uq_dev_tasks_key"),
    )
    with op.batch_alter_table("dev_tasks", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_dev_tasks_dev_project_id"), ["dev_project_id"], unique=False
        )

    op.create_table(
        "dev_issues",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("dev_project_id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=True),
        sa.Column("test_id", sa.String(length=300), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("exception", sa.String(length=100), nullable=False),
        sa.Column("file", sa.String(length=500), nullable=False),
        sa.Column("line", sa.Integer(), nullable=True),
        sa.Column("root_cause", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("fix", sa.Text(), nullable=False),
        sa.Column("commit", sa.String(length=64), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["dev_project_id"],
            ["dev_projects.id"],
            name=op.f("fk_dev_issues_dev_project_id_dev_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["dev_runs.id"],
            name=op.f("fk_dev_issues_run_id_dev_runs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dev_issues")),
    )
    with op.batch_alter_table("dev_issues", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_dev_issues_dev_project_id"), ["dev_project_id"], unique=False
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("dev_issues", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_dev_issues_dev_project_id"))

    op.drop_table("dev_issues")
    with op.batch_alter_table("dev_tasks", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_dev_tasks_dev_project_id"))

    op.drop_table("dev_tasks")
    with op.batch_alter_table("dev_runs", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_dev_runs_ts"))
        batch_op.drop_index(batch_op.f("ix_dev_runs_dev_project_id"))

    op.drop_table("dev_runs")
    with op.batch_alter_table("dev_projects", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_dev_projects_status"))

    op.drop_table("dev_projects")
