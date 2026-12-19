import random

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from action_card_constants import (
    ANY_EXCHANGE_ALLOWED_CATEGORIES,
    CATEGORY_KEYS,
)
from database import get_db
from models import (
    ActionCardEffect,
    ActionCardInstance,
    ActionLog,
    ActionCardReplacementCard,
    Game,
    Player,
    RunoffVote,
    RunoffVotingAttempt,
    Vote,
)
from schemas import UseActionCardRequest
from services.game_logic import (
    CHARACTER_FIELD_DEFINITIONS,
    get_player_category_value,
    set_player_category_value,
    build_character_card_snapshot,
)
from services.locks import join_lock

router = APIRouter()


PLAYABLE_PHASES = {
    "character_intro",
    "reveal",
    "voting",
}

TARGET_REQUIRED_TYPES = {
    "exchange_any_category",
    "exchange_fixed_category",
    "block_vote_against_owner",
    "force_reveal_category",
}


def _is_category_revealed(
    player: Player,
    category_key: str,
) -> bool:
    category_index = next(
        index
        for index, (key, _) in enumerate(
            CHARACTER_FIELD_DEFINITIONS
        )
        if key == category_key
    )

    return category_index in set(player.revealed_indices or [])


def _get_active_target(
    players: list[Player],
    target_id: int | None,
) -> Player:
    target = next(
        (
            player for player in players
            if player.id == target_id
        ),
        None,
    )

    if target is None:
        raise HTTPException(404, "Игрок-цель не найден")

    if target.is_host or target.is_eliminated:
        raise HTTPException(
            409,
            "Нельзя выбрать ведущего или выбывшего игрока",
        )

    return target


def _validate_target_visibility(
    owner: Player,
    target: Player,
    category_key: str,
) -> None:
    owner_revealed = _is_category_revealed(
        owner,
        category_key,
    )

    target_revealed = _is_category_revealed(
        target,
        category_key,
    )

    if owner_revealed != target_revealed:
        raise HTTPException(
            409,
            "Обмен возможен только при одинаковом состоянии видимости категории",
        )


def _swap_category_values(
    owner: Player,
    target: Player,
    category_key: str,
) -> None:
    owner_value = get_player_category_value(
        owner,
        category_key,
    )

    target_value = get_player_category_value(
        target,
        category_key,
    )

    set_player_category_value(
        owner,
        category_key,
        target_value,
    )

    set_player_category_value(
        target,
        category_key,
        owner_value,
    )


def _reject_unexpected_parameters(data: UseActionCardRequest):
    if data.target_player_id is not None:
        raise HTTPException(
            422,
            "Для этой ActionCard нельзя указывать игрока-цель",
        )

    if data.category_key is not None:
        raise HTTPException(
            422,
            "Для этой ActionCard нельзя выбирать категорию",
        )


@router.post(
    "/api/action-cards/activate",
    status_code=status.HTTP_204_NO_CONTENT,
)
def activate_action_card(
    data: UseActionCardRequest,
    db: Session = Depends(get_db),
):
    normalized_code = data.code.strip().upper()
    normalized_name = data.name.strip().casefold()

    with join_lock:
        game = db.scalar(
            select(Game).where(Game.code == normalized_code)
        )

        if game is None:
            raise HTTPException(404, "Игра не найдена")

        if game.status != "active":
            raise HTTPException(409, "Игра не активна")

        if game.current_phase not in PLAYABLE_PHASES:
            raise HTTPException(
                409,
                "Сейчас нельзя использовать ActionCards",
            )
        
        # ActionCards становятся доступны только со второго раунда.
        if game.current_round < 2:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Карты особого действия можно использовать "
                    "только после завершения первого раунда"
                ),
            )
        
        players = db.scalars(
            select(Player)
            .where(Player.game_id == game.id)
            .order_by(Player.id)
        ).all()

        owner = next(
            (
                player for player in players
                if player.name.casefold() == normalized_name
            ),
            None,
        )

        if owner is None:
            raise HTTPException(404, "Игрок не найден")

        if owner.is_host:
            raise HTTPException(
                403,
                "Ведущий не использует ActionCards",
            )

        if owner.is_eliminated:
            raise HTTPException(
                409,
                "Выбывший игрок не может использовать ActionCards",
            )

        instance = db.scalar(
            select(ActionCardInstance).where(
                ActionCardInstance.id == data.action_card_instance_id,
                ActionCardInstance.game_id == game.id,
                ActionCardInstance.owner_player_id == owner.id,
            )
        )

        if instance is None:
            raise HTTPException(
                404,
                "Эта ActionCard не принадлежит вам",
            )

        if instance.is_used:
            raise HTTPException(
                409,
                "Эта ActionCard уже использована",
            )

        definition = instance.definition
        effect_type = definition.effect_type

        if (
            effect_type == "protect_from_vote"
            and game.current_phase not in {"character_intro", "reveal"}
        ):
            raise HTTPException(
                409,
                "Защиту от голосования нужно активировать до начала голосования",
            )

        if effect_type in TARGET_REQUIRED_TYPES:
            if data.target_player_id is None:
                raise HTTPException(
                    422,
                    "Для этой ActionCard необходимо выбрать игрока",
                )

            target = _get_active_target(
                players,
                data.target_player_id,
            )
        else:
            _reject_unexpected_parameters(data)
            target = owner

        if (
            effect_type in {
                "exchange_any_category",
                "exchange_fixed_category",
                "block_vote_against_owner",
            }
            and target.id == owner.id
        ):
            raise HTTPException(
                409,
                "Нельзя выбрать самого себя в качестве цели",
            )

        category_key = None
        due_round = None
        start_round = max(1, game.current_round)
        effect_is_active = False
        effect_is_resolved = True

        # 1. Обмен категории на выбор.
        if effect_type == "exchange_any_category":
            category_key = data.category_key

            if category_key not in ANY_EXCHANGE_ALLOWED_CATEGORIES:
                raise HTTPException(
                    422,
                    "Эту категорию нельзя обменивать с помощью данной карты",
                )

            _validate_target_visibility(
                owner,
                target,
                category_key,
            )

            _swap_category_values(
                owner,
                target,
                category_key,
            )

        # 2. Обмен заранее указанной категории.
        elif effect_type == "exchange_fixed_category":
            category_key = definition.category_key

            if category_key not in CATEGORY_KEYS:
                raise HTTPException(
                    409,
                    "В настройках карты указана некорректная категория",
                )

            if definition.require_same_visibility:
                _validate_target_visibility(
                    owner,
                    target,
                    category_key,
                )

            _swap_category_values(
                owner,
                target,
                category_key,
            )

        # 3. Защита владельца от голосования.
        elif effect_type == "protect_from_vote":
            target = owner
            category_key = None
        
            effect_is_active = True
            effect_is_resolved = False

        # 4. Запрет выбранному игроку голосовать против владельца.
        elif effect_type == "block_vote_against_owner":
            runoff_attempt = db.scalar(
                select(RunoffVotingAttempt).where(
                    RunoffVotingAttempt.game_id == game.id,
                    RunoffVotingAttempt.round == game.current_round,
                )
            )

            if game.current_phase == "voting":
                if runoff_attempt is None:
                    already_voted = db.scalar(
                        select(Vote.id).where(
                            Vote.game_id == game.id,
                            Vote.round == game.current_round,
                            Vote.voter_player_id == target.id,
                            Vote.target_player_id == owner.id,
                        ).limit(1)
                    )
                else:
                    already_voted = db.scalar(
                        select(RunoffVote.id).where(
                            RunoffVote.runoff_attempt_id == runoff_attempt.id,
                            RunoffVote.voter_player_id == target.id,
                            RunoffVote.target_player_id == owner.id,
                        ).limit(1)
                    )

                if already_voted is not None:
                    raise HTTPException(
                        409,
                        "Игрок уже проголосовал против владельца в этом раунде",
                    )

            effect_is_active = True
            effect_is_resolved = False

        # 5. Принудительное раскрытие в следующем раунде.
        elif effect_type == "force_reveal_category":
            category_key = definition.category_key

            if category_key not in CATEGORY_KEYS:
                raise HTTPException(
                    409,
                    "В настройках карты указана некорректная категория",
                )

            if _is_category_revealed(target, category_key):
                raise HTTPException(
                    409,
                    "Эта категория у выбранного игрока уже раскрыта",
                )

            previously_targeted = db.scalar(
                select(ActionCardEffect.id).where(
                    ActionCardEffect.game_id == game.id,
                    ActionCardEffect.effect_type == "force_reveal_category",
                    ActionCardEffect.target_player_id == target.id,
                ).limit(1)
            )

            if previously_targeted is not None:
                raise HTTPException(
                    409,
                    "Этот игрок уже был целью принудительного раскрытия в данной партии",
                )

            due_round = max(1, game.current_round + 1)

            effect_is_active = True
            effect_is_resolved = False

        # 6. Замена значения конкретной категории.
        elif effect_type == "replace_fixed_category":
            category_key = definition.category_key

            if category_key not in CATEGORY_KEYS:
                raise HTTPException(
                    409,
                    "В настройках карты указана некорректная категория",
                )

            current_value = get_player_category_value(
                owner,
                category_key,
            )

            available_sources = []

            for source in definition.replacement_cards:
                if source.is_used:
                    continue

                source_snapshot = source.character_card_snapshot

                if source_snapshot is None:
                    source_snapshot = build_character_card_snapshot(
                        source.character_card
                    )

                replacement_value = source_snapshot[category_key]

                if replacement_value != current_value:
                    available_sources.append(
                        (source, replacement_value)
                    )

            if not available_sources:
                raise HTTPException(
                    409,
                    "В резерве больше нет подходящих значений для замены этой категории",
                )

            source, replacement_value = random.choice(
                available_sources
            )

            set_player_category_value(
                owner,
                category_key,
                replacement_value,
            )

            source.is_used = True
            source.used_by_player_id = owner.id
            source.used_at_round = game.current_round

        else:
            raise HTTPException(
                409,
                "Неизвестный тип ActionCard",
            )

        db.add(
            ActionCardEffect(
                game_id=game.id,
                action_card_instance_id=instance.id,
                effect_type=effect_type,
                owner_player_id=owner.id,
                target_player_id=target.id,
                category_key=category_key,
                start_round=start_round,
                due_round=due_round,
                is_active=effect_is_active,
                is_resolved=effect_is_resolved,
            )
        )

        instance.is_used = True
        instance.used_round = game.current_round

        db.add(
            ActionLog(
                game_id=game.id,
                actor_player_id=owner.id,
                action="action_card_used",
                details={
                    "round": game.current_round,
                    "action_card_instance_id": instance.id,
                    "title": definition.title,
                    "effect_type": effect_type,
                    "target_player_id": target.id,
                    "category_key": category_key,
                    "due_round": due_round,
                },
            )
        )

        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                409,
                "Эта ActionCard уже была использована",
            ) from exc

    return Response(status_code=status.HTTP_204_NO_CONTENT)
