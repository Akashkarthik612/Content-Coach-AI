"""Record one human decision per draft or report in a workspace chat."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "workspace_message_reviews",
        sa.Column(
            "message_id",
            UUID(as_uuid=True),
            sa.ForeignKey("workspace_chat_messages.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("reviewed_by", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("feedback", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint(
            "action IN ('approve', 'request_changes', 'reject')", name="ck_workspace_message_review_action"
        ),
    )
    op.execute("ALTER TABLE workspace_message_reviews ENABLE ROW LEVEL SECURITY")


def downgrade():
    op.drop_table("workspace_message_reviews")
