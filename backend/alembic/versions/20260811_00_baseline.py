"""baseline: the schema the application created before it had migrations

Generated from the models at commit 0526290, without tax_year_settings, which
20260811_01 adds.

Revision ID: 20260811_00
Revises:
Create Date: 2026-12-24
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20260811_00"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table("assets",
        sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("symbol", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("asset_class", sa.String(length=30), nullable=False),
        sa.Column("exchange", sa.String(length=50), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("isin", sa.String(length=12), nullable=True),
        sa.Column("cusip", sa.String(length=9), nullable=True),
        sa.Column("coingecko_id", sa.String(length=100), nullable=True),
        sa.Column("polygon_ticker", sa.String(length=20), nullable=True),
        sa.Column("sector", sa.String(length=100), nullable=True),
        sa.Column("industry", sa.String(length=100), nullable=True),
        sa.Column("country", sa.String(length=2), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("symbol", "exchange")
    )
    op.create_index("ix_assets_coingecko_id", "assets", ["coingecko_id"])
    op.create_index("ix_assets_symbol", "assets", ["symbol"])
    op.create_table("users",
        sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("email_verified", sa.Boolean(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column("full_name", sa.String(length=255), nullable=True),
        sa.Column("preferred_currency", sa.String(length=3), nullable=False),
        sa.Column("timezone", sa.String(length=50), nullable=False),
        sa.Column("tax_country", sa.String(length=2), nullable=True),
        sa.Column("cost_basis_method", sa.String(length=20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id")
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_table("accounts",
        sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("user_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("institution_name", sa.String(length=255), nullable=True),
        sa.Column("account_type", sa.String(length=50), nullable=False),
        sa.Column("account_subtype", sa.String(length=50), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("broker_account_id", sa.String(length=255), nullable=True),
        sa.Column("is_taxable", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sync_status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "broker_account_id")
    )
    op.create_index("ix_accounts_user_id", "accounts", ["user_id"])
    op.create_table("advisor_conversations",
        sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("user_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=True),
        sa.Column("messages", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("total_input_tokens", sa.Integer(), nullable=False),
        sa.Column("total_output_tokens", sa.Integer(), nullable=False),
        sa.Column("last_active_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id")
    )
    op.create_table("analysis_results",
        sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("user_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("symbol", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("asset_class", sa.String(length=20), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("horizon", sa.String(length=20), nullable=False),
        sa.Column("rec", sa.String(length=20), nullable=False),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("confidence", sa.String(length=10), nullable=True),
        sa.Column("target", sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column("stop_loss", sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column("entry_price", sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column("agent_scores", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("outcome_price", sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column("outcome_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outcome_pnl_pct", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column("outcome_correct", sa.Boolean(), nullable=True),
        sa.Column("outcome_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id")
    )
    op.create_index("ix_analysis_results_created_at", "analysis_results", ["created_at"])
    op.create_index("ix_analysis_results_symbol", "analysis_results", ["symbol"])
    op.create_index("ix_analysis_results_user_id", "analysis_results", ["user_id"])
    op.create_table("background_jobs",
        sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("user_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("job_type", sa.String(length=50), nullable=False),
        sa.Column("celery_task_id", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("celery_task_id")
    )
    op.create_table("prices",
        sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("asset_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("price", sa.Numeric(precision=28, scale=10), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("price_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("price_type", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("asset_id", "price_date", "price_type", "source")
    )
    op.create_index("ix_prices_asset_date", "prices", ["asset_id", "price_date"])
    op.create_table("signal_checks",
        sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("user_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("symbol", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("asset_class", sa.String(length=20), nullable=False),
        sa.Column("exchange", sa.String(length=50), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("interval", sa.String(length=10), nullable=False),
        sa.Column("signal", sa.String(length=20), nullable=False),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("confidence", sa.String(length=10), nullable=True),
        sa.Column("action", sa.String(length=30), nullable=True),
        sa.Column("signal_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evaluation_days", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("current_price", sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column("entry_price", sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column("entry_zone_low", sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column("entry_zone_high", sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column("stop_loss", sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column("take_profit_1", sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column("take_profit_2", sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column("take_profit_3", sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column("risk_reward", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("outcome", sa.String(length=40), nullable=True),
        sa.Column("outcome_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("outcome_correct", sa.Boolean(), nullable=True),
        sa.Column("outcome_return_pct", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id")
    )
    op.create_index("ix_signal_checks_due_at", "signal_checks", ["due_at"])
    op.create_index("ix_signal_checks_status", "signal_checks", ["status"])
    op.create_index("ix_signal_checks_symbol", "signal_checks", ["symbol"])
    op.create_index("ix_signal_checks_user_id", "signal_checks", ["user_id"])
    op.create_table("watchlist_items",
        sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("user_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("symbol", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("asset_class", sa.String(length=30), nullable=False),
        sa.Column("exchange", sa.String(length=50), nullable=True),
        sa.Column("coingecko_id", sa.String(length=100), nullable=True),
        sa.Column("image_url", sa.String(length=500), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("added_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "symbol")
    )
    op.create_index("ix_watchlist_items_user_id", "watchlist_items", ["user_id"])
    op.create_index("ix_watchlist_user", "watchlist_items", ["user_id"])
    op.create_table("api_credentials",
        sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("user_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("account_id", sa.UUID(as_uuid=False), nullable=True),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("credential_type", sa.String(length=50), nullable=False),
        sa.Column("encrypted_access_token", postgresql.BYTEA(), nullable=True),
        sa.Column("encrypted_refresh_token", postgresql.BYTEA(), nullable=True),
        sa.Column("encrypted_api_key", postgresql.BYTEA(), nullable=True),
        sa.Column("encrypted_api_secret", postgresql.BYTEA(), nullable=True),
        sa.Column("encryption_key_id", sa.String(length=100), nullable=False),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scopes", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("plaid_item_id", sa.String(length=255), nullable=True),
        sa.Column("snaptrade_user_id", sa.String(length=255), nullable=True),
        sa.Column("snaptrade_user_secret", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "provider", "credential_type")
    )
    op.create_table("holdings",
        sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("account_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("user_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("asset_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=28, scale=10), nullable=False),
        sa.Column("average_cost_basis", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("total_cost_basis", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("last_price", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("last_price_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("market_value", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("unrealized_gain", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("unrealized_gain_pct", sa.Numeric(precision=10, scale=6), nullable=True),
        sa.Column("as_of_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account_id", "asset_id", "as_of_date")
    )
    op.create_index("ix_holdings_user_date", "holdings", ["user_id", "as_of_date"])
    op.create_table("transactions",
        sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("account_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("user_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("asset_id", sa.UUID(as_uuid=False), nullable=True),
        sa.Column("transaction_type", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("price_per_unit", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("gross_amount", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("fees", sa.Numeric(precision=28, scale=10), nullable=False),
        sa.Column("net_amount", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("fx_rate_to_usd", sa.Numeric(precision=20, scale=10), nullable=False),
        sa.Column("net_amount_usd", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("fx_rate_to_aud", sa.Numeric(precision=20, scale=10), nullable=True),
        sa.Column("net_amount_aud", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("price_per_unit_aud", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("institution", sa.String(length=100), nullable=True),
        sa.Column("transacted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tax_withheld", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("dividend_per_share", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("ex_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("franking_pct", sa.Numeric(precision=10, scale=6), nullable=True),
        sa.Column("franking_credit", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("split_ratio", sa.Numeric(precision=10, scale=6), nullable=True),
        sa.Column("related_asset_id", sa.UUID(as_uuid=False), nullable=True),
        sa.Column("external_id", sa.String(length=255), nullable=True),
        sa.Column("import_hash", sa.String(length=64), nullable=True),
        sa.Column("source", sa.String(length=30), nullable=False),
        sa.Column("raw_data", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"]),
        sa.ForeignKeyConstraint(["related_asset_id"], ["assets.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("import_hash")
    )
    op.create_index("ix_transactions_account_date", "transactions", ["account_id", "transacted_at"])
    op.create_index("ix_transactions_import_hash", "transactions", ["import_hash"])
    op.create_index("ix_transactions_transacted_at", "transactions", ["transacted_at"])
    op.create_index("ix_transactions_user_date", "transactions", ["user_id", "transacted_at"])
    op.create_table("tax_lots",
        sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("account_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("user_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("asset_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("opening_transaction_id", sa.UUID(as_uuid=False), nullable=False),
        sa.Column("acquired_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("quantity_acquired", sa.Numeric(precision=28, scale=10), nullable=False),
        sa.Column("cost_basis_per_unit", sa.Numeric(precision=28, scale=10), nullable=False),
        sa.Column("total_cost_basis", sa.Numeric(precision=28, scale=10), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("quantity_remaining", sa.Numeric(precision=28, scale=10), nullable=False),
        sa.Column("closing_transaction_id", sa.UUID(as_uuid=False), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("proceeds", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("realized_gain", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("holding_period_days", sa.Integer(), nullable=True),
        sa.Column("is_long_term", sa.Boolean(), nullable=True),
        sa.Column("is_wash_sale", sa.Boolean(), nullable=False),
        sa.Column("wash_sale_disallowed_loss", sa.Numeric(precision=28, scale=10), nullable=True),
        sa.Column("wash_sale_adjustment_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lot_status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"]),
        sa.ForeignKeyConstraint(["closing_transaction_id"], ["transactions.id"]),
        sa.ForeignKeyConstraint(["opening_transaction_id"], ["transactions.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id")
    )
    op.create_index("ix_tax_lots_account_asset", "tax_lots", ["account_id", "asset_id", "lot_status"])
    op.create_index("ix_tax_lots_acquired", "tax_lots", ["acquired_at"])
    op.create_index("ix_tax_lots_user_open", "tax_lots", ["user_id", "lot_status"])


def downgrade() -> None:
    for table in (
        "tax_lots",
        "transactions",
        "holdings",
        "api_credentials",
        "watchlist_items",
        "signal_checks",
        "prices",
        "background_jobs",
        "analysis_results",
        "advisor_conversations",
        "accounts",
        "users",
        "assets",
    ):
        op.drop_table(table)
