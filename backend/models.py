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


class ActionCardTemplate(Base):
    """
    Шаблон ActionCard для повторного использования
    при создании новых игр.

    Настройки конкретной партии сюда не входят.
    """
    __tablename__ = "action_card_templates"

    id: Mapped[int] = mapped_column(primary_key=True)

    title: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    effect_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    category_key: Mapped[str | None] = mapped_column(
        String(40),
        nullable=True,
    )


class EventCardTemplate(Base):
    """
    Шаблон карты события для повторного использования
    в разных игровых сценариях.
    """

    __tablename__ = "event_card_templates"

    id: Mapped[int] = mapped_column(primary_key=True)

    title: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )


class RoomCardTemplate(Base):
    """
    Шаблон карты помещения для повторного использования
    в разных игровых сценариях.
    """

    __tablename__ = "room_card_templates"

    id: Mapped[int] = mapped_column(primary_key=True)

    title: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )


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
    action_cards: Mapped[list["GameActionCard"]] = relationship(
        back_populates="game",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="GameActionCard.id",
    )
    event_cards: Mapped[list["GameEventCard"]] = relationship(
        back_populates="game",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="GameEventCard.id",
    )

    room_cards: Mapped[list["GameRoomCard"]] = relationship(
        back_populates="game",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="GameRoomCard.id",
    )

    world_card_proposals: Mapped[list["WorldCardProposal"]] = relationship(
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

    character_card_snapshot: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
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

    character_overrides: Mapped[list["PlayerCharacterOverride"]] = relationship(
        back_populates="player",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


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


class GameActionCard(Base):
    """
    Настройка одного варианта ActionCard для конкретной игры.

    max_copies — количество физических экземпляров
    этого варианта в банке игры.
    """

    __tablename__ = "game_action_cards"

    __table_args__ = (
        CheckConstraint(
            "max_copies > 0",
            name="ck_game_action_cards_max_copies",
        ),
        Index(
            "ix_game_action_cards_game_id",
            "game_id",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    game_id: Mapped[int] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"),
        nullable=False,
    )

    title: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    effect_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    category_key: Mapped[str | None] = mapped_column(
        String(40),
        nullable=True,
    )

    max_copies: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    legacy_required: Mapped[bool] = mapped_column(
        "required",
        Boolean,
        nullable=False,
        default=False,
    )

    # Для обмена конкретной категории:
    # обязательно ли совпадение видимости у участников.
    require_same_visibility: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    game: Mapped["Game"] = relationship(
        back_populates="action_cards",
    )

    instances: Mapped[list["ActionCardInstance"]] = relationship(
        back_populates="definition",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    replacement_cards: Mapped[
        list["ActionCardReplacementCard"]
    ] = relationship(
        back_populates="definition",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ActionCardReplacementCard.id",
    )

    @property
    def replacement_card_ids(self) -> list[int]:
        return [
            item.character_card_id
            for item in self.replacement_cards
        ]


class GameEventCard(Base):
    """Снимок карты события, включённой в конкретную игру."""

    __tablename__ = "game_event_cards"

    __table_args__ = (
        UniqueConstraint(
            "game_id",
            "source_template_id",
            name="uq_game_event_cards_template_per_game",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    game_id: Mapped[int] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"),
        nullable=False,
    )

    # Только для идентификации исходного шаблона.
    # Внешнего ключа намеренно нет: снимок должен жить независимо.
    source_template_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    title: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    game: Mapped["Game"] = relationship(
        back_populates="event_cards",
    )


class GameRoomCard(Base):
    """Снимок карты помещения, включённой в конкретную игру."""

    __tablename__ = "game_room_cards"

    __table_args__ = (
        UniqueConstraint(
            "game_id",
            "source_template_id",
            name="uq_game_room_cards_template_per_game",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    game_id: Mapped[int] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"),
        nullable=False,
    )

    source_template_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    title: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    game: Mapped["Game"] = relationship(
        back_populates="room_cards",
    )


class WorldCardProposal(Base):
    """Два варианта карты, предложенные выбывшим игрокам."""

    __tablename__ = "world_card_proposals"

    __table_args__ = (
        UniqueConstraint(
            "game_id",
            "target_round",
            name="uq_world_card_proposal_per_round",
        ),
        CheckConstraint(
            "card_type IN ('event', 'room')",
            name="ck_world_card_proposal_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'resolved')",
            name="ck_world_card_proposal_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    game_id: Mapped[int] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"),
        nullable=False,
    )

    target_round: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    card_type: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
    )

    # Два ID из game_event_cards либо game_room_cards.
    candidate_card_ids: Mapped[list[int]] = mapped_column(
        JSON,
        nullable=False,
    )

    chosen_card_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    is_hidden: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=utc_now,
    )

    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    votes: Mapped[list["WorldCardVote"]] = relationship(
        back_populates="proposal",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    game: Mapped["Game"] = relationship(
        back_populates="world_card_proposals",
    )


class WorldCardVote(Base):
    """Голос выбывшего игрока за один из двух вариантов."""

    __tablename__ = "world_card_votes"

    __table_args__ = (
        UniqueConstraint(
            "proposal_id",
            "player_id",
            name="uq_world_card_vote_per_player",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    proposal_id: Mapped[int] = mapped_column(
        ForeignKey("world_card_proposals.id", ondelete="CASCADE"),
        nullable=False,
    )

    player_id: Mapped[int] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"),
        nullable=False,
    )

    card_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=utc_now,
    )

    proposal: Mapped["WorldCardProposal"] = relationship(
        back_populates="votes",
    )


class ActionCardInstance(Base):
    """
    Физический экземпляр ActionCard.

    owner_player_id = None означает, что карта находится в резерве.
    """

    __tablename__ = "action_card_instances"

    __table_args__ = (
        Index(
            "ix_action_card_instances_game_owner",
            "game_id",
            "owner_player_id",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    game_id: Mapped[int] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"),
        nullable=False,
    )

    definition_id: Mapped[int] = mapped_column(
        ForeignKey("game_action_cards.id", ondelete="CASCADE"),
        nullable=False,
    )

    owner_player_id: Mapped[int | None] = mapped_column(
        ForeignKey("players.id", ondelete="SET NULL"),
        nullable=True,
    )

    is_used: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    used_round: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    definition: Mapped["GameActionCard"] = relationship(
        back_populates="instances",
    )

    owner: Mapped["Player | None"] = relationship(
        foreign_keys=[owner_player_id],
    )


class ActionCardReplacementCard(Base):
    """
    Дополнительная карточка персонажа, из которой можно
    получить значение для эффекта замены категории.

    Каждая такая карточка может быть использована один раз.
    """

    __tablename__ = "action_card_replacement_cards"

    __table_args__ = (
        UniqueConstraint(
            "game_action_card_id",
            "character_card_id",
            name="uq_action_card_replacement_source",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    game_action_card_id: Mapped[int] = mapped_column(
        ForeignKey("game_action_cards.id", ondelete="CASCADE"),
        nullable=False,
    )

    character_card_id: Mapped[int] = mapped_column(
        ForeignKey("character_cards.id", ondelete="RESTRICT"),
        nullable=False,
    )

    character_card_snapshot: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    is_used: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    used_by_player_id: Mapped[int | None] = mapped_column(
        ForeignKey("players.id", ondelete="SET NULL"),
        nullable=True,
    )

    used_at_round: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    definition: Mapped["GameActionCard"] = relationship(
        back_populates="replacement_cards",
    )

    character_card: Mapped["CharacterCard"] = relationship()


class PlayerCharacterOverride(Base):
    """
    Изменённое значение конкретной характеристики игрока.
    Исходная CharacterCard остаётся нетронутой.
    """

    __tablename__ = "player_character_overrides"

    __table_args__ = (
        UniqueConstraint(
            "player_id",
            "category_key",
            name="uq_player_character_override",
        ),
        Index(
            "ix_player_character_overrides_game_player",
            "game_id",
            "player_id",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    game_id: Mapped[int] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"),
        nullable=False,
    )

    player_id: Mapped[int] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"),
        nullable=False,
    )

    category_key: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )

    value: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    player: Mapped["Player"] = relationship(
        back_populates="character_overrides",
    )


class ActionCardEffect(Base):
    """
    Запись об использовании ActionCard.

    Хранит как мгновенные эффекты, так и эффекты,
    действующие до конца раунда или партии.
    """

    __tablename__ = "action_card_effects"

    __table_args__ = (
        UniqueConstraint(
            "action_card_instance_id",
            name="uq_action_card_effect_instance",
        ),
        Index(
            "ix_action_card_effects_game_type",
            "game_id",
            "effect_type",
        ),
        Index(
            "ix_action_card_effects_target",
            "game_id",
            "target_player_id",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    game_id: Mapped[int] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"),
        nullable=False,
    )

    action_card_instance_id: Mapped[int] = mapped_column(
        ForeignKey("action_card_instances.id", ondelete="CASCADE"),
        nullable=False,
    )

    effect_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    owner_player_id: Mapped[int] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"),
        nullable=False,
    )

    target_player_id: Mapped[int | None] = mapped_column(
        ForeignKey("players.id", ondelete="SET NULL"),
        nullable=True,
    )

    category_key: Mapped[str | None] = mapped_column(
        String(40),
        nullable=True,
    )

    start_round: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    due_round: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    is_resolved: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=utc_now,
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
