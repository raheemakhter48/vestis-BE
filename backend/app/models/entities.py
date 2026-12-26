from sqlalchemy.orm import DeclarativeBase
from . import schema_v1 as schema


class Base(DeclarativeBase):
    metadata = schema.MetaData()
    for table in schema.metadata.sorted_tables:
        table.to_metadata(metadata)


class Store(Base):
    __table__ = schema.stores


class Product(Base):
    __table__ = schema.products


class Installation(Base):
    __table__ = schema.installs


class MerchantSession(Base):
    __table__ = schema.sessions


from sqlalchemy import Column, Float, ForeignKey, String, Text, Table

profiles = Table(
    "shop_profiles",
    Base.metadata,
    Column("domain", Text, primary_key=True),
    Column(
        "store",
        String(64),
        ForeignKey("stores.slug", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    ),
    Column("installed", Float, nullable=False),
    Column("removed", Float),
    Column("logo", Text),
    Column("plans", Text),
)

private_objects = Table(
    "private_objects",
    Base.metadata,
    Column("oid", String(48), primary_key=True),
    Column("tenant", String(64), nullable=False),
    Column("session_id", String(48), nullable=False),
    Column("expires", Float, nullable=False),
)
schema.Index("private_expiration", private_objects.c.expires)
