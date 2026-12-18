ACTION_CARD_TYPES = (
    "exchange_any_category",
    "exchange_fixed_category",
    "protect_from_vote",
    "block_vote_against_owner",
    "force_reveal_category",
    "replace_fixed_category",
)

ACTION_CARD_TYPE_LABELS = {
    "exchange_any_category": "Обмен категории на выбор",
    "exchange_fixed_category": "Обмен конкретной категории",
    "protect_from_vote": "Защита от голосования",
    "block_vote_against_owner": "Запрет голосовать против владельца",
    "force_reveal_category": "Принудительное раскрытие",
    "replace_fixed_category": "Замена конкретной категории",
}

CATEGORY_KEYS = (
    "biology",
    "profession",
    "physical_health",
    "mental_health",
    "character",
    "baggage",
    "hobby",
    "extra",
)

CATEGORY_LABELS = {
    "biology": "Биология",
    "profession": "Профессия",
    "physical_health": "Физическое здоровье",
    "mental_health": "Психологическое здоровье",
    "character": "Характер",
    "baggage": "Багаж",
    "hobby": "Хобби",
    "extra": "Дополнительная информация",
}

# При 6 и более игроках должны быть представлены все шесть типов.
AUTO_INCLUDE_ALL_TYPES_MIN_PLAYERS = 6

# Для обмена категории на выбор биология запрещена.
ANY_EXCHANGE_ALLOWED_CATEGORIES = tuple(
    category
    for category in CATEGORY_KEYS
    if category != "biology"
)
