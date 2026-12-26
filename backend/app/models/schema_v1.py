"""Frozen initial schema. Add new Alembic revisions for future changes."""

from sqlalchemy import (
    Column as C,
    Integer as I,
    String as S,
    Text as T,
    LargeBinary,
    MetaData,
    Table,
    ForeignKey,
    UniqueConstraint,
    Index,
    text,
    Float,
)

metadata = MetaData()


def tenant(**kwargs):
    return C("store", S(64), ForeignKey("stores.slug", ondelete="CASCADE"), **kwargs)


stores = Table(
    "stores",
    metadata,
    C("slug", S(64), primary_key=True),
    C("name", T, nullable=False),
    C("email", T, unique=True),
    C("pass", T),
    C("domain", T, server_default=""),
    C("active", I, server_default="1", nullable=False),
)
sessions = Table(
    "sessions",
    metadata,
    C("token", T, primary_key=True),
    tenant(nullable=False, index=True),
    C("expires", Float, index=True),
)
products = Table(
    "products",
    metadata,
    C("id", I, primary_key=True),
    tenant(nullable=False),
    C("handle", T, nullable=False),
    C("name", T, nullable=False),
    C("category", T, nullable=False),
    C("color", T),
    C("variants", T, nullable=False),
    C("enabled", I, nullable=False),
    UniqueConstraint("store", "handle"),
    Index("catalog_page", "store", "enabled", "id"),
    Index("catalog_category", "store", "enabled", "category"),
    Index("merchant_page", "store", "id"),
)


def product_id():
    return C(
        "product",
        I,
        ForeignKey("products.id", ondelete="CASCADE"),
        primary_key=True,
        autoincrement=False,
    )


details = Table(
    "product_details", metadata, product_id(), C("metadata", T, nullable=False)
)
imported = Table("imported", metadata, product_id(), C("image", T))


def timestamp():
    return C("created", T, server_default=text("CAST(CURRENT_TIMESTAMP AS TEXT)"))


events = Table(
    "events",
    metadata,
    tenant(nullable=False),
    C("product", I),
    C("kind", S(32)),
    timestamp(),
    Index("events_summary", "store", "product", "kind"),
)
ledger = Table(
    "ledger",
    metadata,
    tenant(primary_key=True),
    C("ref", T, primary_key=True),
    C("amount", I),
    timestamp(),
)
attempts = Table(
    "attempts", metadata, C("email", T, index=True), C("stamp", Float, index=True)
)
installs = Table(
    "installs",
    metadata,
    C("domain", T, primary_key=True),
    tenant(nullable=False, unique=True),
    C("secret", LargeBinary, nullable=False),
    C("expires", Float, nullable=False),
    C("revision", T, nullable=False, unique=True),
    C("due", Float, index=True),
    C("state", T),
    C("attempts", I, server_default="0"),
    C("synced", Float),
)
oauth = Table(
    "oauth",
    metadata,
    C("state", T, primary_key=True),
    tenant(),
    C("domain", T),
    C("expires", Float, index=True),
)
deliveries = Table(
    "deliveries",
    metadata,
    C("id", T, primary_key=True),
    C("received", Float, index=True),
)
audit = Table(
    "operator_audit",
    metadata,
    C("id", I, primary_key=True),
    C("actor", T, nullable=False),
    C("action", T, nullable=False),
    tenant(nullable=False),
    timestamp(),
)
