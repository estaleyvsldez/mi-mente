"""stanley quant (bloque 14)

Instrumentos, conjuntos de datos con procedencia, barras, ticks, opciones, eventos macro,
estrategias, ejecuciones reproducibles, diario, alertas, límites de riesgo y órdenes y
posiciones simuladas. Migración aditiva: no modifica tablas anteriores.

Revision ID: 0007_quant
Revises: 0006_desarrollo
Create Date: 2026-12-01 19:55:01.967420

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0007_quant"
down_revision: str | Sequence[str] | None = "0006_desarrollo"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "quant_instruments",
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("asset_class", sa.String(length=20), nullable=False),
        sa.Column("tick_size", sa.Float(), nullable=False),
        sa.Column("point_value", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False),
        sa.Column("timezone", sa.String(length=60), nullable=False),
        sa.Column("meta", sa.JSON(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quant_instruments")),
        sa.UniqueConstraint("symbol", name=op.f("uq_quant_instruments_symbol")),
    )
    op.create_table(
        "quant_journal",
        sa.Column("owner", sa.String(length=100), nullable=False),
        sa.Column("instrument", sa.String(length=40), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("session", sa.String(length=20), nullable=False),
        sa.Column("direction", sa.String(length=5), nullable=False),
        sa.Column("entry", sa.Float(), nullable=False),
        sa.Column("stop_loss", sa.Float(), nullable=True),
        sa.Column("take_profit", sa.Float(), nullable=True),
        sa.Column("exit_price", sa.Float(), nullable=True),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("risk", sa.Float(), nullable=True),
        sa.Column("result", sa.Float(), nullable=True),
        sa.Column("strategy", sa.String(length=120), nullable=False),
        sa.Column("timeframe", sa.String(length=10), nullable=False),
        sa.Column("entry_type", sa.String(length=60), nullable=False),
        sa.Column("market_condition", sa.String(length=60), nullable=False),
        sa.Column("context", sa.Text(), nullable=False),
        sa.Column("emotions", sa.JSON(), nullable=False),
        sa.Column("mistakes", sa.JSON(), nullable=False),
        sa.Column("comments", sa.Text(), nullable=False),
        sa.Column("screenshots", sa.JSON(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quant_journal")),
    )
    with op.batch_alter_table("quant_journal", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_quant_journal_owner"), ["owner"], unique=False)
        batch_op.create_index(batch_op.f("ix_quant_journal_ts"), ["ts"], unique=False)

    op.create_table(
        "quant_orders",
        sa.Column("mode", sa.String(length=12), nullable=False),
        sa.Column("broker", sa.String(length=40), nullable=False),
        sa.Column("owner", sa.String(length=100), nullable=False),
        sa.Column("instrument", sa.String(length=40), nullable=False),
        sa.Column("side", sa.String(length=4), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("order_type", sa.String(length=10), nullable=False),
        sa.Column("price", sa.Float(), nullable=True),
        sa.Column("stop_loss", sa.Float(), nullable=True),
        sa.Column("take_profit", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("risk_check", sa.JSON(), nullable=False),
        sa.Column("fill_price", sa.Float(), nullable=True),
        sa.Column("filled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quant_orders")),
    )
    with op.batch_alter_table("quant_orders", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_quant_orders_owner"), ["owner"], unique=False)
        batch_op.create_index(batch_op.f("ix_quant_orders_status"), ["status"], unique=False)

    op.create_table(
        "quant_positions",
        sa.Column("mode", sa.String(length=12), nullable=False),
        sa.Column("owner", sa.String(length=100), nullable=False),
        sa.Column("instrument", sa.String(length=40), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("avg_price", sa.Float(), nullable=False),
        sa.Column("stop_loss", sa.Float(), nullable=True),
        sa.Column("take_profit", sa.Float(), nullable=True),
        sa.Column("realized_pnl", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quant_positions")),
    )
    with op.batch_alter_table("quant_positions", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_quant_positions_owner"), ["owner"], unique=False)

    op.create_table(
        "quant_risk_limits",
        sa.Column("owner", sa.String(length=100), nullable=False),
        sa.Column("limits", sa.JSON(), nullable=False),
        sa.Column("updated_by", sa.String(length=100), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("owner", name=op.f("pk_quant_risk_limits")),
    )
    op.create_table(
        "quant_strategies",
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("spec", sa.JSON(), nullable=False),
        sa.Column("spec_hash", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=100), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quant_strategies")),
    )
    op.create_table(
        "quant_datasets",
        sa.Column("instrument_id", sa.String(length=36), nullable=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("timeframe", sa.String(length=10), nullable=False),
        sa.Column("source", sa.String(length=200), nullable=False),
        sa.Column("origin", sa.String(length=20), nullable=False),
        sa.Column("file_name", sa.String(length=300), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("source_timezone", sa.String(length=60), nullable=False),
        sa.Column("freshness", sa.String(length=20), nullable=False),
        sa.Column("synthetic", sa.Boolean(), nullable=False),
        sa.Column("start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rows", sa.Integer(), nullable=False),
        sa.Column("quality", sa.JSON(), nullable=False),
        sa.Column("imported_by", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["instrument_id"],
            ["quant_instruments.id"],
            name=op.f("fk_quant_datasets_instrument_id_quant_instruments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quant_datasets")),
    )
    with op.batch_alter_table("quant_datasets", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_quant_datasets_instrument_id"), ["instrument_id"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_quant_datasets_sha256"), ["sha256"], unique=False)

    op.create_table(
        "quant_runs",
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("strategy_id", sa.String(length=36), nullable=True),
        sa.Column("spec", sa.JSON(), nullable=False),
        sa.Column("datasets", sa.JSON(), nullable=False),
        sa.Column("code_version", sa.String(length=80), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("synthetic", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["strategy_id"],
            ["quant_strategies.id"],
            name=op.f("fk_quant_runs_strategy_id_quant_strategies"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quant_runs")),
    )
    with op.batch_alter_table("quant_runs", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_quant_runs_kind"), ["kind"], unique=False)

    op.create_table(
        "quant_alert_rules",
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("dataset_id", sa.String(length=36), nullable=True),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("channels", sa.JSON(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.String(length=100), nullable=False),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["quant_datasets.id"],
            name=op.f("fk_quant_alert_rules_dataset_id_quant_datasets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quant_alert_rules")),
    )
    op.create_table(
        "quant_bars",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("dataset_id", sa.String(length=36), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("open", sa.Float(), nullable=False),
        sa.Column("high", sa.Float(), nullable=False),
        sa.Column("low", sa.Float(), nullable=False),
        sa.Column("close", sa.Float(), nullable=False),
        sa.Column("volume", sa.Float(), nullable=False),
        sa.Column("bid_volume", sa.Float(), nullable=True),
        sa.Column("ask_volume", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["quant_datasets.id"],
            name=op.f("fk_quant_bars_dataset_id_quant_datasets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quant_bars")),
        sa.UniqueConstraint("dataset_id", "ts", name="uq_quant_bars_ts"),
    )
    op.create_table(
        "quant_macro_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("dataset_id", sa.String(length=36), nullable=True),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("country", sa.String(length=10), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actual", sa.Float(), nullable=True),
        sa.Column("forecast", sa.Float(), nullable=True),
        sa.Column("previous", sa.Float(), nullable=True),
        sa.Column("unit", sa.String(length=20), nullable=False),
        sa.Column("importance", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=300), nullable=False),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["quant_datasets.id"],
            name=op.f("fk_quant_macro_events_dataset_id_quant_datasets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quant_macro_events")),
        sa.UniqueConstraint("code", "ts", "country", name="uq_quant_macro_event"),
    )
    with op.batch_alter_table("quant_macro_events", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_quant_macro_events_dataset_id"), ["dataset_id"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_quant_macro_events_ts"), ["ts"], unique=False)

    op.create_table(
        "quant_option_quotes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("dataset_id", sa.String(length=36), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("underlying", sa.String(length=40), nullable=False),
        sa.Column("expiration", sa.String(length=10), nullable=False),
        sa.Column("strike", sa.Float(), nullable=False),
        sa.Column("right", sa.String(length=1), nullable=False),
        sa.Column("bid", sa.Float(), nullable=True),
        sa.Column("ask", sa.Float(), nullable=True),
        sa.Column("last", sa.Float(), nullable=True),
        sa.Column("volume", sa.Float(), nullable=True),
        sa.Column("open_interest", sa.Float(), nullable=True),
        sa.Column("iv", sa.Float(), nullable=True),
        sa.Column("underlying_price", sa.Float(), nullable=True),
        sa.Column("trade_size", sa.Float(), nullable=True),
        sa.Column("open_close", sa.String(length=6), nullable=True),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["quant_datasets.id"],
            name=op.f("fk_quant_option_quotes_dataset_id_quant_datasets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quant_option_quotes")),
    )
    with op.batch_alter_table("quant_option_quotes", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_quant_option_quotes_dataset_id"), ["dataset_id"], unique=False
        )

    op.create_table(
        "quant_ticks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("dataset_id", sa.String(length=36), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("price", sa.Float(), nullable=False),
        sa.Column("size", sa.Float(), nullable=False),
        sa.Column("bid", sa.Float(), nullable=True),
        sa.Column("ask", sa.Float(), nullable=True),
        sa.Column("side", sa.String(length=4), nullable=True),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["quant_datasets.id"],
            name=op.f("fk_quant_ticks_dataset_id_quant_datasets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quant_ticks")),
    )
    with op.batch_alter_table("quant_ticks", schema=None) as batch_op:
        batch_op.create_index("ix_quant_ticks_dataset_ts", ["dataset_id", "ts"], unique=False)

    op.create_table(
        "quant_alerts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("rule_id", sa.String(length=36), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data_ts", sa.DateTime(timezone=True), nullable=True),
        sa.Column("condition", sa.Text(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("deliveries", sa.JSON(), nullable=False),
        sa.Column("read", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["rule_id"],
            ["quant_alert_rules.id"],
            name=op.f("fk_quant_alerts_rule_id_quant_alert_rules"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quant_alerts")),
    )
    with op.batch_alter_table("quant_alerts", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_quant_alerts_rule_id"), ["rule_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("quant_alerts", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_quant_alerts_rule_id"))

    op.drop_table("quant_alerts")
    with op.batch_alter_table("quant_ticks", schema=None) as batch_op:
        batch_op.drop_index("ix_quant_ticks_dataset_ts")

    op.drop_table("quant_ticks")
    with op.batch_alter_table("quant_option_quotes", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_quant_option_quotes_dataset_id"))

    op.drop_table("quant_option_quotes")
    with op.batch_alter_table("quant_macro_events", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_quant_macro_events_ts"))
        batch_op.drop_index(batch_op.f("ix_quant_macro_events_dataset_id"))

    op.drop_table("quant_macro_events")
    op.drop_table("quant_bars")
    op.drop_table("quant_alert_rules")
    with op.batch_alter_table("quant_runs", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_quant_runs_kind"))

    op.drop_table("quant_runs")
    with op.batch_alter_table("quant_datasets", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_quant_datasets_sha256"))
        batch_op.drop_index(batch_op.f("ix_quant_datasets_instrument_id"))

    op.drop_table("quant_datasets")
    op.drop_table("quant_strategies")
    op.drop_table("quant_risk_limits")
    with op.batch_alter_table("quant_positions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_quant_positions_owner"))

    op.drop_table("quant_positions")
    with op.batch_alter_table("quant_orders", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_quant_orders_status"))
        batch_op.drop_index(batch_op.f("ix_quant_orders_owner"))

    op.drop_table("quant_orders")
    with op.batch_alter_table("quant_journal", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_quant_journal_ts"))
        batch_op.drop_index(batch_op.f("ix_quant_journal_owner"))

    op.drop_table("quant_journal")
    op.drop_table("quant_instruments")
