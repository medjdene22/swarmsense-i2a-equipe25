#!/usr/bin/env python3
"""
SwarmSense Cloud — relational data model (PostgreSQL, redesigned 2026-12-14).

No legacy schema is carried over: this is the clean model the Cloud API is
built on. Devices (hives) are auto-registered on first ingest; an operator
assigns them to apiaries via the UI/API. Telegram chats link to apiaries,
never to individual hives, so one beekeeper sees all their colonies.

    apiaries ──< hives ──< measurements
        │                     (JSONB device payload + extracted topic/score)
        ├──< telegram_links     (apiary_id, chat_id) UNIQUE
        └──< alert_log
    model_versions              (registry for Fog pull via /api/model/latest)
"""
from datetime import datetime

from sqlalchemy import (BigInteger, CheckConstraint, DateTime, Float,
                        ForeignKey, Index, Integer, Text, UniqueConstraint,
                        func)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Apiary(Base):
    __tablename__ = "apiaries"
    __table_args__ = (CheckConstraint("length(trim(name)) > 0", name="ck_apiary_name"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    link_code: Mapped[str] = mapped_column(Text, unique=True, nullable=False,
                                           index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)

    # The FKs use ON DELETE SET NULL: deleting an apiary unassigns its hives and
    # alerts instead of destroying them, so no ORM "delete-orphan" cascade here.
    hives: Mapped[list["Hive"]] = relationship(back_populates="apiary")
    telegram_links: Mapped[list["TelegramLink"]] = relationship(
        back_populates="apiary", cascade="all, delete-orphan")   # FK ON DELETE CASCADE
    alert_logs: Mapped[list["AlertLog"]] = relationship(back_populates="apiary")


class Hive(Base):
    """A physical colony sensor node. hive_key is the device-facing identity
    ("hive-001") used in Fog/Edge payloads; apiary_id is NULL until an
    operator assigns the hive in the UI."""
    __tablename__ = "hives"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    hive_key: Mapped[str] = mapped_column(Text, unique=True, nullable=False, index=True)
    label: Mapped[str | None] = mapped_column(Text)
    apiary_id: Mapped[int | None] = mapped_column(
        ForeignKey("apiaries.id", ondelete="SET NULL"), index=True)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
        onupdate=func.now())

    apiary: Mapped[Apiary | None] = relationship(back_populates="hives")
    # no ORM cascade: measurements follow their hive through the FK (ON DELETE CASCADE)
    measurements: Mapped[list["Measurement"]] = relationship(back_populates="hive")


class Measurement(Base):
    """One Fog-forwarded device message. `payload` keeps the original device
    fields as JSONB; topic/score are extracted columns for querying."""
    __tablename__ = "measurements"
    __table_args__ = (
        Index("ix_measurements_hive_time", "hive_id", "observed_at"),
        Index("ix_measurements_payload_gin", "payload", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    hive_id: Mapped[int] = mapped_column(
        ForeignKey("hives.id", ondelete="CASCADE"), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    topic: Mapped[str | None] = mapped_column(Text)
    fog_score: Mapped[float | None] = mapped_column(Float)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)

    hive: Mapped[Hive] = relationship(back_populates="measurements")


class TelegramLink(Base):
    """One Telegram chat linked to one apiary (a chat may link several)."""
    __tablename__ = "telegram_links"
    __table_args__ = (UniqueConstraint("apiary_id", "chat_id", name="uq_telegram_link"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    apiary_id: Mapped[int] = mapped_column(
        ForeignKey("apiaries.id", ondelete="CASCADE"), nullable=False, index=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    username: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)

    apiary: Mapped[Apiary] = relationship(back_populates="telegram_links")


class AlertLog(Base):
    __tablename__ = "alert_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)
    apiary_id: Mapped[int | None] = mapped_column(
        ForeignKey("apiaries.id", ondelete="SET NULL"), index=True)
    hive_id: Mapped[int | None] = mapped_column(
        ForeignKey("hives.id", ondelete="SET NULL"), index=True)
    cls: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    recipients: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    apiary: Mapped[Apiary | None] = relationship(back_populates="alert_logs")
    hive: Mapped[Hive | None] = relationship()      # hive_id is SET NULL if the hive row goes


class ModelVersion(Base):
    """Registry row for a trained model artifact pulled by the Fog.
    The artifact file itself lives in MODEL_DIR; only its file name is stored."""
    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    version: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    file_name: Mapped[str] = mapped_column(Text, nullable=False)
    metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)
