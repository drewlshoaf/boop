"""Initial marketplace and negotiation schema.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "parties",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("email", sa.String(320)),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_table(
        "properties",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("external_ref", sa.String(100), unique=True),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("property_type", sa.String(50), nullable=False),
        sa.Column("address_line1", sa.String(250), nullable=False),
        sa.Column("address_line2", sa.String(250)),
        sa.Column("city", sa.String(120), nullable=False),
        sa.Column("region", sa.String(120), nullable=False),
        sa.Column("postal_code", sa.String(30), nullable=False),
        sa.Column("country", sa.String(2), nullable=False),
        sa.Column("list_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("bedrooms", sa.Numeric(4, 1)),
        sa.Column("bathrooms", sa.Numeric(4, 1)),
        sa.Column("floor_number", sa.Integer()),
        sa.Column("total_floors", sa.Integer()),
        sa.Column("interior_sqft", sa.Integer()),
        sa.Column("lot_sqft", sa.Integer()),
        sa.Column("year_built", sa.Integer()),
        sa.Column("parking_spaces", sa.Integer()),
        sa.Column("hoa_monthly", sa.Numeric(12, 2)),
        sa.Column("annual_taxes", sa.Numeric(12, 2)),
        sa.Column("description", sa.Text()),
        sa.Column("restrictions", sa.JSON(), nullable=False),
        sa.Column("features", sa.JSON(), nullable=False),
        sa.Column("disclosures", sa.JSON(), nullable=False),
        sa.Column("valuation", sa.JSON(), nullable=False),
        sa.Column("geo", sa.JSON(), nullable=False),
        sa.Column("custom_metadata", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_table(
        "agent_profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "party_id",
            sa.String(36),
            sa.ForeignKey("parties.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("patience", sa.Integer(), nullable=False),
        sa.Column("aggressiveness", sa.Integer(), nullable=False),
        sa.Column("price_floor", sa.Numeric(14, 2)),
        sa.Column("price_ceiling", sa.Numeric(14, 2)),
        sa.Column("strategy", sa.JSON(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_agent_profiles_party_role", "agent_profiles", ["party_id", "role"])
    op.create_table(
        "negotiations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("property_id", sa.String(36), sa.ForeignKey("properties.id"), nullable=False),
        sa.Column(
            "created_by_party_id", sa.String(36), sa.ForeignKey("parties.id"), nullable=False
        ),
        sa.Column("title", sa.String(250), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("round_number", sa.Integer(), nullable=False),
        sa.Column("max_rounds", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("rules", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_negotiations_property_status", "negotiations", ["property_id", "status"])
    op.create_table(
        "negotiation_participants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "negotiation_id",
            sa.String(36),
            sa.ForeignKey("negotiations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("agent_id", sa.String(36), sa.ForeignKey("agent_profiles.id"), nullable=False),
        sa.Column("side", sa.String(20), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("negotiation_id", "agent_id", name="uq_negotiation_agent"),
    )
    op.create_index(
        "ix_participants_negotiation_side", "negotiation_participants", ["negotiation_id", "side"]
    )
    op.create_table(
        "action_proposals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "negotiation_id",
            sa.String(36),
            sa.ForeignKey("negotiations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "participant_id",
            sa.String(36),
            sa.ForeignKey("negotiation_participants.id"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column(
            "requested_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("decided_by_party_id", sa.String(36), sa.ForeignKey("parties.id")),
        sa.Column("decision_note", sa.Text()),
        sa.Column("executed_at", sa.DateTime(timezone=True)),
        sa.Column("failure_reason", sa.Text()),
    )
    op.create_index(
        "ix_action_proposals_pending",
        "action_proposals",
        ["negotiation_id", "status", "requested_at"],
    )
    op.create_table(
        "offers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "negotiation_id",
            sa.String(36),
            sa.ForeignKey("negotiations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "participant_id",
            sa.String(36),
            sa.ForeignKey("negotiation_participants.id"),
            nullable=False,
        ),
        sa.Column(
            "action_proposal_id",
            sa.String(36),
            sa.ForeignKey("action_proposals.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("supersedes_offer_id", sa.String(36), sa.ForeignKey("offers.id")),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("earnest_money", sa.Numeric(14, 2)),
        sa.Column("financing", sa.String(100)),
        sa.Column("closing_date", sa.Date()),
        sa.Column("contingencies", sa.JSON(), nullable=False),
        sa.Column("terms", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_offers_negotiation_status", "offers", ["negotiation_id", "status"])
    op.create_table(
        "messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "negotiation_id",
            sa.String(36),
            sa.ForeignKey("negotiations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("participant_id", sa.String(36), sa.ForeignKey("negotiation_participants.id")),
        sa.Column("action_proposal_id", sa.String(36), sa.ForeignKey("action_proposals.id")),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("in_reply_to_id", sa.String(36), sa.ForeignKey("messages.id")),
        sa.Column("visible_to_all", sa.Boolean(), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_messages_negotiation_created", "messages", ["negotiation_id", "created_at"])
    op.create_table(
        "negotiation_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("event_id", sa.String(36), unique=True, nullable=False),
        sa.Column(
            "negotiation_id",
            sa.String(36),
            sa.ForeignKey("negotiations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("participant_id", sa.String(36), sa.ForeignKey("negotiation_participants.id")),
        sa.Column("action_proposal_id", sa.String(36), sa.ForeignKey("action_proposals.id")),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("negotiation_id", "sequence", name="uq_event_sequence"),
    )
    op.create_index(
        "ix_events_negotiation_sequence", "negotiation_events", ["negotiation_id", "sequence"]
    )
    op.create_table(
        "documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "negotiation_id",
            sa.String(36),
            sa.ForeignKey("negotiations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "action_proposal_id",
            sa.String(36),
            sa.ForeignKey("action_proposals.id"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(50), nullable=False),
        sa.Column("title", sa.String(250), nullable=False),
        sa.Column("content_markdown", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("negotiation_id", "kind", "version", name="uq_document_version"),
    )


def downgrade() -> None:
    for table in [
        "documents",
        "negotiation_events",
        "messages",
        "offers",
        "action_proposals",
        "negotiation_participants",
        "negotiations",
        "agent_profiles",
        "properties",
        "parties",
    ]:
        op.drop_table(table)
