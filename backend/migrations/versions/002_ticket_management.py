"""Add ticket idempotency and reply threads.

Revision ID: 002_ticket_management
Revises: 001_create_phase1_schema
Create Date: 2026-12-03
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "002_ticket_management"
down_revision = "001_create_phase1_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tickets", sa.Column("idempotency_key", sa.String(length=128), nullable=True))
    op.add_column("tickets", sa.Column("request_hash", sa.String(length=64), nullable=True))
    op.create_unique_constraint(
        "uq_tickets_customer_idempotency_key",
        "tickets",
        ["customer_id", "idempotency_key"],
    )
    op.create_table(
        "ticket_messages",
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("author_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("author_role", sa.String(length=20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "author_role IN ('CUSTOMER','AGENT','ADMIN')",
            name="ck_ticket_messages_author_role",
        ),
        sa.ForeignKeyConstraint(["author_id"], ["users.user_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.ticket_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("message_id"),
    )
    op.create_index(
        "idx_ticket_messages_ticket_created",
        "ticket_messages",
        ["ticket_id", sa.text("created_at ASC")],
    )


def downgrade() -> None:
    op.drop_index("idx_ticket_messages_ticket_created", table_name="ticket_messages")
    op.drop_table("ticket_messages")
    op.drop_constraint(
        "uq_tickets_customer_idempotency_key",
        "tickets",
        type_="unique",
    )
    op.drop_column("tickets", "request_hash")
    op.drop_column("tickets", "idempotency_key")
