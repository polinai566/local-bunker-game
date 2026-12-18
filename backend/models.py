from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CharacterCard(Base):
    __tablename__ = "character_cards"

    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(100), nullable=False)

    biology: Mapped[str] = mapped_column(Text, nullable=False)
    profession: Mapped[str] = mapped_column(Text, nullable=False)
    physical_health: Mapped[str] = mapped_column(Text, nullable=False)
    mental_health: Mapped[str] = mapped_column(Text, nullable=False)
    character: Mapped[str] = mapped_column(Text, nullable=False)
    baggage: Mapped[str] = mapped_column(Text, nullable=False)
    hobby: Mapped[str] = mapped_column(Text, nullable=False)
    extra: Mapped[str] = mapped_column(Text, nullable=False)


class Game(Base):
    __tablename__ = "games"

    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'active', 'finished')",
            name="ck_games_status",
        ),
        CheckConstraint(
            "current_phase IN ('lobby', 'apocalypse', 'character_intro', 'reveal', 'voting', 'finished')",
            name="ck_games_current_phase",
        ),
        CheckConstraint("num_players > 0", name="ck_games_num_players"),
        CheckConstraint("end_threshold >= 0", name="ck_games_end_threshold"),
        CheckConstraint("current_round >= 0", name="ck_games_current_round"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)

    apocalypse_text: Mapped[str] = mapped_column(Text, nullable=False)
    num_players: Mapped[int] = mapped_column(Integer, nullable=False)
    end_threshold: Mapped[int] = mapped_column(Integer, nullable=False)

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    current_round: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_phase: Mapped[str] = mapped_column(
        String(20), nullable=False, default="lobby"
    )

    character_card_ids: Mapped[list[int]] = mapped_column(
        JSON, nullable=False, default=list
    )
    endings: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )

    ending_text: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    players: Mapped[list["Player"]] = relationship(
        back_populates="game",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    votes: Mapped[list["Vote"]] = relationship(
        back_populates="game",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    action_logs: Mapped[list["ActionLog"]] = relationship(
        back_populates="game",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Player(Base):
    __tablename__ = "players"

    __table_args__ = (
        CheckConstraint(
            "is_host = 0 OR (name = 'Ведущий' AND character_card_id IS NULL)",
            name="ck_players_host_identity",
        ),
        Index("ix_players_game_id", "game_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    game_id: Mapped[int] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)

    is_host: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    character_card_id: Mapped[int | None] = mapped_column(
        ForeignKey("character_cards.id", ondelete="RESTRICT"),
        nullable=True,
    )

    revealed_indices: Mapped[list[int]] = mapped_column(
        JSON, nullable=False, default=list
    )

    is_eliminated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    eliminated_round: Mapped[int | None] = mapped_column(Integer, nullable=True)

    joined_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now
    )

    game: Mapped["Game"] = relationship(back_populates="players")
    character_card: Mapped["CharacterCard | None"] = relationship()


class Vote(Base):
    __tablename__ = "votes"

    __table_args__ = (
        UniqueConstraint(
            "game_id",
            "round",
            "voter_player_id",
            name="uq_votes_voter_per_round",
        ),
        CheckConstraint(
            "voter_player_id != target_player_id",
            name="ck_votes_no_self_voting",
        ),
        CheckConstraint("round > 0", name="ck_votes_round"),
        Index("ix_votes_game_round_target", "game_id", "round", "target_player_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    game_id: Mapped[int] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"),
        nullable=False,
    )
    round: Mapped[int] = mapped_column(Integer, nullable=False)

    voter_player_id: Mapped[int] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"),
        nullable=False,
    )
    target_player_id: Mapped[int] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"),
        nullable=False,
    )

    game: Mapped["Game"] = relationship(back_populates="votes")
    voter: Mapped["Player"] = relationship(foreign_keys=[voter_player_id])
    target: Mapped["Player"] = relationship(foreign_keys=[target_player_id])


class RunoffVotingAttempt(Base):
    """
    Повторная попытка голосования при ничьей.
    """

    __tablename__ = "runoff_voting_attempts"

    __table_args__ = (
        UniqueConstraint(
            "game_id",
            "round",
            name="uq_runoff_attempt_per_game_round",
        ),
        CheckConstraint(
            "round > 0",
            name="ck_runoff_attempt_round",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    game_id: Mapped[int] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"),
        nullable=False,
    )

    round: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    eligible_target_ids: Mapped[list[int]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    results_revealed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=utc_now,
    )

    votes: Mapped[list["RunoffVote"]] = relationship(
        back_populates="attempt",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class RunoffVote(Base):
    """Голос игрока в повторной попытке голосования."""

    __tablename__ = "runoff_votes"

    __table_args__ = (
        UniqueConstraint(
            "runoff_attempt_id",
            "voter_player_id",
            name="uq_runoff_votes_voter_per_attempt",
        ),
        CheckConstraint(
            "voter_player_id != target_player_id",
            name="ck_runoff_votes_no_self_voting",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    runoff_attempt_id: Mapped[int] = mapped_column(
        ForeignKey(
            "runoff_voting_attempts.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    voter_player_id: Mapped[int] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"),
        nullable=False,
    )

    target_player_id: Mapped[int] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"),
        nullable=False,
    )

    attempt: Mapped["RunoffVotingAttempt"] = relationship(
        back_populates="votes"
    )

    voter: Mapped["Player"] = relationship(
        foreign_keys=[voter_player_id]
    )

    target: Mapped["Player"] = relationship(
        foreign_keys=[target_player_id]
    )


class ActionLog(Base):
    __tablename__ = "action_logs"

    __table_args__ = (
        Index("ix_action_logs_game_created_at", "game_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    game_id: Mapped[int] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_player_id: Mapped[int | None] = mapped_column(
        ForeignKey("players.id", ondelete="SET NULL"),
        nullable=True,
    )

    action: Mapped[str] = mapped_column(String(100), nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now
    )

    game: Mapped["Game"] = relationship(back_populates="action_logs")
    actor: Mapped["Player | None"] = relationship()
