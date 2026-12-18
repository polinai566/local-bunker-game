import random
from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from action_card_constants import (
    ACTION_CARD_TYPES,
    AUTO_INCLUDE_ALL_TYPES_MIN_PLAYERS,
)
from models import (
    ActionCardInstance,
    Game,
    GameActionCard,
    Player,
)


def plan_initial_action_card_distribution(
    definitions: list[GameActionCard],
    player_count: int,
) -> tuple[
    list[GameActionCard],
    list[GameActionCard],
]:
    """
    Возвращает:
    1. Определения карт для начальной раздачи.
    2. Определения карт, которые останутся в резерве.

    Учитываются:
    - обязательные карты;
    - присутствие всех типов при 6+ игроках;
    - максимальное разнообразие типов;
    - случайность внутри подходящих вариантов.
    """

    remaining = []

    for definition in definitions:
        remaining.extend(
            [definition] * definition.max_copies
        )

    if len(remaining) < player_count:
        raise ValueError(
            "В банке недостаточно ActionCards для всех игроков"
        )

    selected = []

    # Сначала гарантированно добавляем обязательные карты.
    for definition in definitions:
        if definition.required:
            selected.append(definition)
            remaining.remove(definition)

    # При шести и более игроках обеспечиваем все шесть типов.
    if player_count >= AUTO_INCLUDE_ALL_TYPES_MIN_PLAYERS:
        selected_types = {
            definition.effect_type
            for definition in selected
        }

        for effect_type in ACTION_CARD_TYPES:
            if effect_type in selected_types:
                continue

            candidates = [
                definition
                for definition in remaining
                if definition.effect_type == effect_type
            ]

            if not candidates:
                raise ValueError(
                    f"В банке отсутствует тип ActionCard: {effect_type}"
                )

            chosen = random.choice(candidates)

            selected.append(chosen)
            remaining.remove(chosen)
            selected_types.add(effect_type)

    type_counts = Counter(
        definition.effect_type
        for definition in selected
    )

    # Остальные места заполняем максимально равномерно по типам эффектов.
    while len(selected) < player_count:
        if not remaining:
            raise ValueError(
                "В банке закончились ActionCards"
            )

        available_types = {
            definition.effect_type
            for definition in remaining
        }

        lowest_count = min(
            type_counts[effect_type]
            for effect_type in available_types
        )

        candidates = [
            definition
            for definition in remaining
            if type_counts[definition.effect_type] == lowest_count
        ]

        chosen = random.choice(candidates)

        selected.append(chosen)
        remaining.remove(chosen)

        type_counts[chosen.effect_type] += 1

    random.shuffle(selected)

    return selected, remaining


def create_initial_action_card_bank(
    db: Session,
    game: Game,
    players: list[Player],
) -> int:
    """
    Создаёт физические экземпляры ActionCards.

    Каждому игроку назначается одна карта. Все оставшиеся экземпляры сохраняются в резерве.

    Возвращает количество экземпляров в резерве.
    """

    definitions = db.scalars(
        select(GameActionCard)
        .where(GameActionCard.game_id == game.id)
        .order_by(GameActionCard.id)
    ).all()

    if not definitions:
        return 0

    existing_instance = db.scalar(
        select(ActionCardInstance.id)
        .where(ActionCardInstance.game_id == game.id)
        .limit(1)
    )

    if existing_instance is not None:
        raise ValueError(
            "Банк ActionCards для этой игры уже создан"
        )

    selected, reserve = plan_initial_action_card_distribution(
        definitions,
        len(players),
    )

    shuffled_players = list(players)
    random.shuffle(shuffled_players)

    instances = []

    for player, definition in zip(
        shuffled_players,
        selected,
    ):
        instances.append(
            ActionCardInstance(
                game_id=game.id,
                definition_id=definition.id,
                owner_player_id=player.id,
                is_used=False,
            )
        )

    for definition in reserve:
        instances.append(
            ActionCardInstance(
                game_id=game.id,
                definition_id=definition.id,
            )
        )

    db.add_all(instances)
    db.flush()

    return len(reserve)
