#!/usr/bin/env python3
"""PostgreSQL session management for the SwarmSense Cloud.

DATABASE_URL is required (no SQLite fallback — clean Postgres-only design):
  postgresql+psycopg://user:pw@db:5432/swarmsense      (docker compose)
  postgresql+psycopg://user:pw@localhost:5432/swarm_dev (local uvicorn dev)
"""
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

DATABASE_URL = os.environ.get("DATABASE_URL", "")

if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL is not set. Start the stack with 'docker compose up -d' "
        "in project/ (PostgreSQL + Cloud), or point DATABASE_URL at a PostgreSQL "
        "instance (see cloud/README.md).")

engine = create_engine(DATABASE_URL, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)


def init_db() -> None:
    """Create tables if absent. Demo-scale schema management: the volume is
    disposable (`docker compose down -v` resets it)."""
    from models import Base  # local import: models register on Base
    Base.metadata.create_all(engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
