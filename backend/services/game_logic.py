from models import Game, Player
from schemas import RevealedCardFieldRead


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
            value=getattr(player.character_card, key),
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
