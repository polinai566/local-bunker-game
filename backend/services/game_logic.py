from models import Game, Player, PlayerCharacterOverride
from schemas import CharacterCardRead, RevealedCardFieldRead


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


def get_player_category_value(
    player: Player,
    category_key: str,
) -> str:
    """
    Возвращает актуальное значение характеристики игрока:
    изменённое или исходное.
    """

    if player.character_card is None:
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

    return getattr(player.character_card, category_key)


def set_player_category_value(
    player: Player,
    category_key: str,
    value: str,
) -> None:
    """
    Создаёт или обновляет персональное значение характеристики.
    """

    if player.character_card is None:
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
    if player.character_card is None:
        return None

    values = {
        key: get_player_category_value(player, key)
        for key, _ in CHARACTER_FIELD_DEFINITIONS
    }

    return CharacterCardRead(
        id=player.character_card.id,
        label=player.character_card.label,
        **values,
    )


def _build_revealed_fields(
    player: Player,
    reveal_all: bool = False,
):
    if player.character_card is None:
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


def _build_ending_text(game: Game, players: list[Player]) -> str:
    survivor_card_ids = {
        player.character_card_id
        for player in players
        if not player.is_eliminated
        and player.character_card_id is not None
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

        if not must_include and not must_exclude:
            if fallback_text is None:
                fallback_text = ending.get("text")
            continue

        if (
            must_include.issubset(survivor_card_ids)
            and must_exclude.issubset(eliminated_card_ids)
        ):
            return ending["text"]

    if fallback_text:
        return fallback_text

    survivor_names = [
        player.name
        for player in players
        if not player.is_eliminated
    ]

    return (
        "Порог завершения достигнут. "
        f"В бункере остаются: {', '.join(survivor_names) or 'никого'}. "
        "Ни одна из настроенных концовок не подошла."
    )
