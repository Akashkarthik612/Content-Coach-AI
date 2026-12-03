"""Add team audiences and private conversations while preserving legacy visibility."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def uid(name, *args, **kwargs):
    return sa.Column(name, UUID(as_uuid=True), *args, **kwargs)


def upgrade():
    op.create_table(
        "workspace_teams",
        uid("id", primary_key=True, server_default=sa.text("gen_random_uuid()")),
        uid("workspace_id", sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.UniqueConstraint("workspace_id", "name", name="uq_workspace_team_name"),
        sa.UniqueConstraint("workspace_id", "id", name="uq_workspace_team_id"),
    )
    op.create_table(
        "workspace_team_members",
        uid("workspace_id", primary_key=True),
        uid("team_id", primary_key=True),
        uid("user_id", primary_key=True),
        sa.ForeignKeyConstraint(
            ["workspace_id", "team_id"],
            ["workspace_teams.workspace_id", "workspace_teams.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "user_id"],
            ["workspace_members.workspace_id", "workspace_members.user_id"],
            ondelete="CASCADE",
        ),
    )
    op.add_column(
        "workspace_conversations", sa.Column("scope", sa.Text(), nullable=False, server_default="legacy")
    )
    op.alter_column("workspace_conversations", "scope", server_default="personal")
    op.create_check_constraint(
        "ck_workspace_conversation_scope",
        "workspace_conversations",
        "scope IN ('legacy', 'personal', 'cross_team')",
    )
    op.create_unique_constraint(
        "uq_workspace_conversation_id", "workspace_conversations", ["workspace_id", "id"]
    )
    op.create_table(
        "workspace_conversation_teams",
        uid("workspace_id", primary_key=True),
        uid("conversation_id", primary_key=True),
        uid("team_id", primary_key=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["workspace_id", "conversation_id"],
            ["workspace_conversations.workspace_id", "workspace_conversations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id", "team_id"],
            ["workspace_teams.workspace_id", "workspace_teams.id"],
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_workspace_team_member_access", "workspace_team_members", ["workspace_id", "user_id", "team_id"]
    )
    op.add_column("agent_configurations", uid("team_id"))
    op.create_foreign_key(
        "fk_workspace_agent_team",
        "agent_configurations",
        "workspace_teams",
        ["workspace_id", "team_id"],
        ["workspace_id", "id"],
    )
    op.create_check_constraint(
        "ck_workspace_agent_team_owner", "agent_configurations", "team_id IS NULL OR workspace_id IS NOT NULL"
    )
    op.add_column(
        "workspace_chat_messages",
        sa.Column("output_kind", sa.Text(), nullable=False, server_default="answer"),
    )
    op.create_check_constraint(
        "ck_workspace_message_output_kind",
        "workspace_chat_messages",
        "output_kind IN ('answer', 'draft', 'report', 'chart', 'diagram')",
    )
    for table in ("workspace_teams", "workspace_team_members", "workspace_conversation_teams"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade():
    op.drop_constraint("ck_workspace_message_output_kind", "workspace_chat_messages", type_="check")
    op.drop_column("workspace_chat_messages", "output_kind")
    op.drop_constraint("ck_workspace_agent_team_owner", "agent_configurations", type_="check")
    op.drop_constraint("fk_workspace_agent_team", "agent_configurations", type_="foreignkey")
    op.drop_column("agent_configurations", "team_id")
    # Refuse a downgrade that would silently expose scoped chats through old APIs.
    op.execute("""DO $$ BEGIN IF EXISTS (
        SELECT 1 FROM workspace_conversations WHERE scope <> 'legacy'
    ) THEN RAISE EXCEPTION 'Downgrade would remove chat access restrictions'; END IF; END $$""")
    op.drop_table("workspace_conversation_teams")
    op.drop_constraint("uq_workspace_conversation_id", "workspace_conversations", type_="unique")
    op.drop_constraint("ck_workspace_conversation_scope", "workspace_conversations", type_="check")
    op.drop_column("workspace_conversations", "scope")
    op.drop_table("workspace_team_members")
    op.drop_table("workspace_teams")
