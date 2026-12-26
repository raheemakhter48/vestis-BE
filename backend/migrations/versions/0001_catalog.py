"""Baseline for an empty deployment database."""

from alembic import op
from backend.app.models.schema_v1 import metadata

revision = "0001_catalog"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    metadata.create_all(bind=op.get_bind(), checkfirst=False)


def downgrade():
    metadata.drop_all(bind=op.get_bind(), checkfirst=False)
