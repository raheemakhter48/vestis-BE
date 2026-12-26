"""Retain a shop binding until Shopify requests erasure."""

from alembic import op
import sqlalchemy as sa

revision = "0002_profiles"
down_revision = "0001_catalog"


def upgrade():
    op.create_table(
        "shop_profiles",
        sa.Column("domain", sa.Text, primary_key=True),
        sa.Column(
            "store",
            sa.String(64),
            sa.ForeignKey("stores.slug", ondelete="CASCADE"),
            unique=True,
            nullable=False,
        ),
        sa.Column("installed", sa.Float, nullable=False),
        sa.Column("removed", sa.Float),
        sa.Column("logo", sa.Text),
        sa.Column("plans", sa.Text),
    )
    op.execute(
        "INSERT INTO shop_profiles(domain,store,installed) SELECT domain,store,0 FROM installs"
    )


def downgrade():
    op.drop_table("shop_profiles")
