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
    - достаточное количество физических экземпляров;
    - минимум два разных типа при наличии колоды;
    - присутствие всех шести типов при 6+ игроках;
    - максимально равномерное распределение типов;
    - случайность выбора карт и их порядка.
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

    available_types = {
        definition.effect_type
        for definition in definitions
    }

    if player_count > 1 and len(available_types) < 2:
        raise ValueError(
            "Для разнообразной раздачи необходимо "
            "не менее двух разных типов ActionCards"
        )

    selected = []

    # При шести и более игроках сначала выбираем по одной карте каждого из шести типов.
    if player_count >= AUTO_INCLUDE_ALL_TYPES_MIN_PLAYERS:
        selected_types = set()

        for effect_type in ACTION_CARD_TYPES:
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

    # Подсчитываем количество выбранных карт каждого типа.
    type_counts = Counter(
        definition.effect_type
        for definition in selected
    )

    # Остальные места заполняем максимально равномерно.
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

    # Перемешиваем карты перед назначением игрокам.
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
