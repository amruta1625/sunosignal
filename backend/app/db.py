import hashlib
import os

from sqlalchemy import Float, ForeignKey, JSON, String, create_engine, delete
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


def new_engine():
    url = os.getenv("DATABASE_URL", "sqlite:///./sunosignal.db")
    if url.startswith(("postgres://", "postgresql://")):
        url = "postgresql+psycopg://" + url.split("://", 1)[1]
    return create_engine(url, pool_pre_ping=True)


engine = new_engine()
Session = sessionmaker(engine, expire_on_commit=False)
LIFETIME = 24 * 3600


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Workspace(Base):
    __tablename__ = "workspaces"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires: Mapped[float] = mapped_column(Float, index=True)
    voice_budget: Mapped[int] = mapped_column(default=0)


class Record:
    workspace: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)


class Report(Record, Base):
    __tablename__ = "reports"


class Conversation(Record, Base):
    __tablename__ = "conversations"


class Setting(Record, Base):
    __tablename__ = "settings"


def wipe(session, workspace):
    for table in (Report, Conversation, Setting):
        session.execute(delete(table).where(table.workspace == workspace))

