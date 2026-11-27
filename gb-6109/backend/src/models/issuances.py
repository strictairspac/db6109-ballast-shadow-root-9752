from sqlalchemy import JSON, BigInteger, Column, ForeignKey, Integer, String, Table
from .base import metadata


issuances = Table(
    "issuances", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("seq", Integer, nullable=False, unique=True),
    Column("changes", JSON, nullable=False),
    Column("actor", String(48), nullable=False),
    Column("created_at", BigInteger, nullable=False),
)

reversals = Table(
    "reversals", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("target_id", ForeignKey("issuances.id"), nullable=False, index=True),
    Column("status", String(16), nullable=False),
    Column("earliest_id", ForeignKey("issuances.id"), nullable=True),
    Column("reason", String(320), nullable=False),
    Column("revision", Integer, nullable=True),
    Column("actor", String(48), nullable=False),
    Column("created_at", BigInteger, nullable=False),
)

root_state = Table(
    "root_state", metadata,
    Column("id", Integer, primary_key=True),
    Column("revision", Integer, nullable=False),
    Column("ratios", JSON, nullable=False),
    Column("updated_at", BigInteger, nullable=False),
)
