"""Pending object removals survive uninstall and worker restarts."""

from alembic import op
import sqlalchemy as sa

revision = "0003_private_objects"
down_revision = "0002_profiles"


def upgrade():
    op.create_table(
        "private_objects",
        sa.Column("oid", sa.String(48), primary_key=True),
        sa.Column("tenant", sa.String(64), nullable=False),
        sa.Column("session_id", sa.String(48), nullable=False),
        sa.Column("expires", sa.Float, nullable=False),
    )
    op.create_index("private_expiration", "private_objects", ["expires"])


def downgrade():
    op.drop_table("private_objects")
