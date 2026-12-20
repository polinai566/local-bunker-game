from sqlalchemy import select
from sqlalchemy.orm import Session

from models import (
    Game,
    Player,
    PlayerCharacterOverride,
    GameEventCard,
    GameRoomCard,
    WorldCardProposal,
)

from schemas import (
    CharacterCardRead,
    RevealedCardFieldRead,
    OpenedWorldCardRead,
)

from services.ending_conditions import evaluate_ending_condition


CHARACTER_FIELD_DEFINITIONS = [
    ("biology", "Биология"),
    ("profession", "Профессия"),
    ("physical_health", "Физическое здоровье"),
    ("mental_health", "Психологическое здоровье"),
    ("character", "Характер"),
    ("baggage", "Багаж"),
    ("hobby", "Хобби"),
    ("extra", "Дополнительная информация"),
]


def build_character_card_snapshot(card) -> dict:
    """
    Формирует независимый снимок исходной карточки персонажа.
    """
    return {
        "id": card.id,
        "label": card.label,
        **{
            key: getattr(card, key)
            for key, _ in CHARACTER_FIELD_DEFINITIONS
        },
    }


def get_player_character_card_snapshot(player) -> dict | None:
    """
    Возвращает снимок карточки игрока.

    Для старых записей, где снимок ещё не создавался,
    использует текущую CharacterCard как временный источник.
    """
    if player.character_card_snapshot is not None:
        return player.character_card_snapshot

    if player.character_card is None:
        return None

    return build_character_card_snapshot(player.character_card)


def get_player_category_value(
    player: Player,
    category_key: str,
) -> str:
    """
    Возвращает актуальное значение характеристики:
    из снимка исходной карточки или из переопределения.
    """
    card_snapshot = get_player_character_card_snapshot(player)

    if card_snapshot is None:
        raise ValueError("У игрока нет карточки персонажа")

    override = next(
        (
            item
            for item in player.character_overrides
            if item.category_key == category_key
        ),
        None,
    )

    if override is not None:
        return override.value

    return card_snapshot[category_key]


def set_player_category_value(
    player: Player,
    category_key: str,
    value: str,
) -> None:
    """
    Создаёт или обновляет персональное значение характеристики.
    """

    if get_player_character_card_snapshot(player) is None:
        raise ValueError("У игрока нет карточки персонажа")

    override = next(
        (
            item
            for item in player.character_overrides
            if item.category_key == category_key
        ),
        None,
    )

    if override is None:
        player.character_overrides.append(
            PlayerCharacterOverride(
                game_id=player.game_id,
                category_key=category_key,
                value=value,
            )
        )
    else:
        override.value = value


def _build_effective_character_card(
    player: Player,
) -> CharacterCardRead | None:
    card_snapshot = get_player_character_card_snapshot(player)

    if card_snapshot is None:
        return None

    values = {
        key: get_player_category_value(player, key)
        for key, _ in CHARACTER_FIELD_DEFINITIONS
    }

    return CharacterCardRead(
        id=card_snapshot["id"],
        label=card_snapshot["label"],
        **values,
    )


def _build_revealed_fields(
    player: Player,
    reveal_all: bool = False,
):
    if get_player_character_card_snapshot(player) is None:
        return []

    revealed_indices = set(player.revealed_indices or [])

    return [
        RevealedCardFieldRead(
            key=key,
            label=label,
            value=get_player_category_value(player, key),
        )
        for index, (key, label) in enumerate(
            CHARACTER_FIELD_DEFINITIONS
        )
        if reveal_all or index in revealed_indices
    ]


def get_opened_world_cards(
    db: Session,
    game_id: int,
    include_hidden: bool = True,
) -> list[OpenedWorldCardRead]:
    """
    Возвращает карты событий и помещений,
    которые действительно были открыты в партии.
    """

    query = select(WorldCardProposal).where(
        WorldCardProposal.game_id == game_id,
        WorldCardProposal.status == "resolved",
        WorldCardProposal.chosen_card_id.is_not(None),
    )

    if not include_hidden:
        query = query.where(
            WorldCardProposal.is_hidden.is_(False)
        )

    proposals = db.scalars(
        query.order_by(
            WorldCardProposal.target_round,
            WorldCardProposal.id,
        )
    ).all()

    event_ids = [
        item.chosen_card_id
        for item in proposals
        if item.card_type == "event"
    ]

    room_ids = [
        item.chosen_card_id
        for item in proposals
        if item.card_type == "room"
    ]

    events_by_id = {
        card.id: card
        for card in db.scalars(
            select(GameEventCard).where(
                GameEventCard.game_id == game_id,
                GameEventCard.id.in_(event_ids),
            )
        ).all()
    } if event_ids else {}

    rooms_by_id = {
        card.id: card
        for card in db.scalars(
            select(GameRoomCard).where(
                GameRoomCard.game_id == game_id,
                GameRoomCard.id.in_(room_ids),
            )
        ).all()
    } if room_ids else {}

    result = []

    for proposal in proposals:
        card = (
            events_by_id.get(proposal.chosen_card_id)
            if proposal.card_type == "event"
            else rooms_by_id.get(proposal.chosen_card_id)
        )

        if card is None:
            continue

        result.append(
            OpenedWorldCardRead(
                id=card.id,
                card_type=proposal.card_type,
                title=card.title,
                description=card.description,
                opened_round=proposal.target_round,
                is_hidden=proposal.is_hidden,
            )
        )

    return result


def _build_ending_text(
    game: Game,
    players: list[Player],
    opened_world_cards: list | None = None,
) -> str:
    survivors = [
        player
        for player in players
        if not getattr(player, "is_host", False)
        and not player.is_eliminated
    ]

    survivor_card_ids = {
        player.character_card_id
        for player in survivors
        if player.character_card_id is not None
    }

    eliminated_card_ids = {
        player.character_card_id
        for player in players
        if player.is_eliminated
        and player.character_card_id is not None
    }

    fallback_text = None

    for ending in game.endings or []:
        must_include = set(
            ending.get("must_include_card_ids", [])
        )

        must_exclude = set(
            ending.get("must_exclude_card_ids", [])
        )

        condition = ending.get("condition")

        # Полностью пустая концовка считается дефолтной.
        if (
            not must_include
            and not must_exclude
            and condition is None
        ):
            if fallback_text is None:
                fallback_text = ending.get("text")

            continue

        # Сначала проверяем старые условия по ID карточек.
        legacy_conditions_match = (
            must_include.issubset(survivor_card_ids)
            and must_exclude.issubset(eliminated_card_ids)
        )

        if not legacy_conditions_match:
            continue

        if condition is not None:
            if not evaluate_ending_condition(
                condition,
                survivors,
                get_player_category_value,
                opened_world_cards or [],
            ):
                continue

        return ending["text"]

    if fallback_text:
        return fallback_text

    survivor_names = [
        player.name
        for player in survivors
    ]

    return (
        "Порог завершения достигнут. "
        f"В бункере остаются: {', '.join(survivor_names) or 'никого'}. "
        "Ни одна из настроенных концовок не подошла."
    )
