from typing import Annotated, Any, Literal
from datetime import datetime
from action_card_constants import ACTION_CARD_TYPES
from services.ending_conditions import (
    validate_ending_condition,
    validate_world_card_references,
)

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    StringConstraints,
    model_validator,
)


CardLabel = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
]

CardText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
]


class CharacterCardCreate(BaseModel):
    label: CardLabel

    biology: CardText
    profession: CardText
    physical_health: CardText
    mental_health: CardText
    character: CardText
    baggage: CardText
    hobby: CardText
    extra: CardText


class CharacterCardRead(CharacterCardCreate):
    id: int

    model_config = ConfigDict(from_attributes=True)


class CharacterCardImportV1(BaseModel):
    id: PositiveInt
    label: CardLabel

    gender: CardText
    age: CardText
    profession: CardText
    physical_health: CardText
    mental_health: CardText
    character: CardText
    baggage: CardText
    extra: CardText


class CharacterCardImportV2(CharacterCardCreate):
    id: PositiveInt


class CharacterCardsImport(BaseModel):
    format: Literal["local-bunker-game.character-cards"]
    version: Literal[1, 2]
    cards: list[dict[str, Any]]

    @model_validator(mode="after")
    def validate_cards(self):
        import_schema = (
            CharacterCardImportV1
            if self.version == 1
            else CharacterCardImportV2
        )

        validated_cards = [
            import_schema.model_validate(card)
            for card in self.cards
        ]

        card_ids = [card.id for card in validated_cards]

        if len(card_ids) != len(set(card_ids)):
            raise ValueError(
                "В JSON есть повторяющиеся ID карточек"
            )

        self.cards = [
            card.model_dump()
            for card in validated_cards
        ]

        return self


class AdminLoginRequest(BaseModel):
    password: str


class AdminLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


GameCode = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=20),
]

GameText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
]


PlayerName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=100,
    ),
]


class GameJoinRequest(BaseModel):
    code: GameCode
    name: PlayerName


class CastVoteRequest(GameJoinRequest):
    target_player_id: PositiveInt


class StartVotingRequest(GameJoinRequest):
    force: bool = False


class RevealVotingResultsRequest(GameJoinRequest):
    force: bool = False


class ResolveVotingRequest(GameJoinRequest):
    decision: Literal["eliminate", "keep"]
    tie_break_player_id: PositiveInt | None = None


class VotingResultRead(BaseModel):
    player_id: int
    player_name: str
    vote_count: int


class RevealCategoryRequest(GameJoinRequest):
    category_key: Literal[
        "biology",
        "profession",
        "physical_health",
        "mental_health",
        "character",
        "baggage",
        "hobby",
        "extra",
    ]


class RevealedCardFieldRead(BaseModel):
    key: str
    label: str
    value: str


class GameJoinResponse(BaseModel):
    player_id: int
    name: str
    is_host: bool
    game_code: str
    reconnected: bool


class LobbyPlayerRead(BaseModel):
    id: int
    name: str
    is_online: bool

    is_eliminated: bool = False
    eliminated_round: int | None = None

    character_card_label: str | None = None
    revealed_fields: list[RevealedCardFieldRead] = Field(
        default_factory=list
    )
    has_revealed_this_round: bool = False


class PlayerCharacterCardRead(BaseModel):
    player_name: str
    character_card: CharacterCardRead


class GameLobbyRead(BaseModel):
    code: str
    num_players: int
    joined_players_count: int
    players: list[LobbyPlayerRead]
    current_player_name: str
    current_player_is_host: bool
    

class PlayerActionCardRead(BaseModel):
    id: int
    title: str
    description: str
    effect_type: str
    category_key: str | None
    require_same_visibility: bool = False
    is_used: bool
    

class WorldCardVoteRequest(GameJoinRequest):
    card_id: PositiveInt


class WorldCardVisibilityRequest(GameJoinRequest):
    card_type: Literal["event", "room"]
    card_id: PositiveInt
    is_hidden: bool


class WorldCardOptionRead(BaseModel):
    id: int
    title: str


class WorldCardProposalRead(BaseModel):
    id: int
    target_round: int
    card_type: Literal["event", "room"]

    # Для живых игроков и ведущего этот список будет пустым.
    options: list[WorldCardOptionRead] = Field(
        default_factory=list
    )

    votes_submitted: int = 0
    votes_required: int = 0
    current_player_has_voted: bool = False
    current_player_can_vote: bool = False


class OpenedWorldCardRead(BaseModel):
    id: int
    card_type: Literal["event", "room"]
    title: str
    description: str
    opened_round: int
    is_hidden: bool = False


class GameStateRead(GameLobbyRead):
    status: str
    room_closed: bool = False
    current_phase: str
    current_round: int
    bunker_capacity: int = 1
    apocalypse_text: str | None = None
    all_players_revealed: bool = False

    current_player_has_voted: bool = False
    votes_submitted: int = 0
    votes_required: int = 0
    voting_complete: bool = False
    voting_results_revealed: bool = False
    voting_attempt: int = 1

    runoff_available: bool = False

    allowed_vote_target_ids: list[int] = Field(
        default_factory=list
    )

    voting_results: list[VotingResultRead] = Field(
        default_factory=list
    )

    current_player_action_cards: list[PlayerActionCardRead] = Field(
        default_factory=list
    )

    world_card_proposal: WorldCardProposalRead | None = None

    opened_world_cards: list[OpenedWorldCardRead] = Field(
        default_factory=list
    )

    action_card_reserve_count: int = 0

    last_eliminated_player_name: str | None = None
    ending_text: str | None = None

    character_card: CharacterCardRead | None = None
    character_assignments: list[PlayerCharacterCardRead] | None = None
    current_player_forced_reveal_category: str | None = None


class GameEnding(BaseModel):
    text: GameText

    must_include_card_ids: list[PositiveInt] = Field(default_factory=list)
    must_exclude_card_ids: list[PositiveInt] = Field(default_factory=list)

    condition: dict[str, Any] | None = None

    @model_validator(mode="after")
    def validate_card_conditions(self):
        included = self.must_include_card_ids
        excluded = self.must_exclude_card_ids

        if len(included) != len(set(included)):
            raise ValueError("Повторяющиеся карточки в must_include")

        if len(excluded) != len(set(excluded)):
            raise ValueError("Повторяющиеся карточки в must_exclude")

        if set(included) & set(excluded):
            raise ValueError(
                "Карточка не может одновременно присутствовать "
                "и отсутствовать"
            )

        # Проверяем дерево условий до сохранения игры.
        if self.condition is not None:
            validate_ending_condition(self.condition)

        return self


ActionCardEffectType = Literal[
    "exchange_any_category",
    "exchange_fixed_category",
    "protect_from_vote",
    "block_vote_against_owner",
    "force_reveal_category",
    "replace_fixed_category",
]

ActionCardCategoryKey = Literal[
    "biology",
    "profession",
    "physical_health",
    "mental_health",
    "character",
    "baggage",
    "hobby",
    "extra",
]


class ActionCardTemplateCreate(BaseModel):
    title: CardLabel
    description: CardText

    effect_type: ActionCardEffectType
    category_key: ActionCardCategoryKey | None = None

    @model_validator(mode="after")
    def validate_template(self):
        category_required_types = {
            "exchange_fixed_category",
            "force_reveal_category",
            "replace_fixed_category",
        }

        category_required = (
            self.effect_type in category_required_types
        )

        if category_required and self.category_key is None:
            raise ValueError(
                "Для этого типа ActionCard необходимо указать категорию"
            )

        if not category_required and self.category_key is not None:
            raise ValueError(
                "Для этого типа ActionCard категория не задаётся"
            )

        return self


class ActionCardTemplateRead(ActionCardTemplateCreate):
    id: int

    model_config = ConfigDict(from_attributes=True)


class ActionCardTemplateImport(ActionCardTemplateCreate):
    id: PositiveInt


class ActionCardTemplatesImport(BaseModel):
    format: Literal["local-bunker-game.action-card-templates"]
    version: Literal[1]

    templates: list[ActionCardTemplateImport] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def validate_unique_ids(self):
        template_ids = [
            template.id
            for template in self.templates
        ]

        if len(template_ids) != len(set(template_ids)):
            raise ValueError(
                "В файле есть повторяющиеся ID шаблонов"
            )

        return self


class WorldCardTemplateCreate(BaseModel):
    title: CardLabel
    description: CardText


class WorldCardTemplateRead(WorldCardTemplateCreate):
    id: int

    model_config = ConfigDict(from_attributes=True)


class WorldCardTemplateImport(WorldCardTemplateCreate):
    id: PositiveInt


class EventCardTemplatesImport(BaseModel):
    format: Literal[
        "local-bunker-game.event-card-templates"
    ]

    version: Literal[1]

    cards: list[WorldCardTemplateImport] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def validate_unique_ids(self):
        ids = [card.id for card in self.cards]

        if len(ids) != len(set(ids)):
            raise ValueError(
                "В файле есть повторяющиеся ID карт событий"
            )

        return self


class RoomCardTemplatesImport(BaseModel):
    format: Literal[
        "local-bunker-game.room-card-templates"
    ]

    version: Literal[1]

    cards: list[WorldCardTemplateImport] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def validate_unique_ids(self):
        ids = [card.id for card in self.cards]

        if len(ids) != len(set(ids)):
            raise ValueError(
                "В файле есть повторяющиеся ID карт помещений"
            )

        return self


class GameActionCardCreate(BaseModel):
    title: CardLabel
    description: CardText

    effect_type: ActionCardEffectType

    category_key: ActionCardCategoryKey | None = None

    # Максимальное количество экземпляров этого варианта в банке одной игры.
    max_copies: PositiveInt

    # Дополнительное ограничение для фиксированного обмена.
    require_same_visibility: bool = False

    # Дополнительные карточки-источники для замены категории.
    replacement_card_ids: list[PositiveInt] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def validate_action_card(self):
        category_required_types = {
            "exchange_fixed_category",
            "force_reveal_category",
            "replace_fixed_category",
        }

        category_required = (
            self.effect_type in category_required_types
        )

        if category_required and self.category_key is None:
            raise ValueError(
                "Для этого типа ActionCard необходимо указать категорию"
            )

        if not category_required and self.category_key is not None:
            raise ValueError(
                "Для этого типа ActionCard категория не задаётся"
            )

        if (
            self.require_same_visibility
            and self.effect_type != "exchange_fixed_category"
        ):
            raise ValueError(
                "Это ограничение применимо только к обмену конкретной категории"
            )

        if self.effect_type == "replace_fixed_category":
            if len(self.replacement_card_ids) < self.max_copies:
                raise ValueError(
                    "Для замены категории необходимо выбрать не меньше дополнительных карточек, чем максимальное количество экземпляров ActionCard"
                )

            if len(self.replacement_card_ids) != len(
                set(self.replacement_card_ids)
            ):
                raise ValueError(
                    "В пуле карточек-источников есть повторяющиеся ID"
                )

        elif self.replacement_card_ids:
            raise ValueError(
                "Дополнительные карточки-источники нужны только для типа «Замена конкретной категории»"
            )

        return self


class GameWorldCardCreate(BaseModel):
    title: CardLabel
    description: CardText
    source_template_id: PositiveInt | None = None


class GameWorldCardRead(BaseModel):
    id: int
    title: str
    description: str
    source_template_id: int | None = None

    model_config = ConfigDict(from_attributes=True)


class UseActionCardRequest(GameJoinRequest):
    action_card_instance_id: PositiveInt

    target_player_id: PositiveInt | None = None

    category_key: ActionCardCategoryKey | None = None


class GameCreate(BaseModel):
    code: GameCode
    apocalypse_text: GameText

    num_players: int = Field(gt=2)
    end_threshold: int = Field(ge=0)

    character_card_ids: list[PositiveInt] = Field(min_length=1)

    endings: list[GameEnding] = Field(min_length=1)

    action_cards: list[GameActionCardCreate] = Field(
        default_factory=list
    )

    event_cards: list[GameWorldCardCreate] = Field(
        default_factory=list
    )

    room_cards: list[GameWorldCardCreate] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def validate_game_settings(self):
        if self.end_threshold >= self.num_players:
            raise ValueError(
                "end_threshold должен быть меньше num_players"
            )

        for deck_name, deck in (
            ("событий", self.event_cards),
            ("помещений", self.room_cards),
        ):
            template_ids = [
                card.source_template_id
                for card in deck
                if card.source_template_id is not None
            ]

            if len(template_ids) != len(set(template_ids)):
                raise ValueError(
                    f"В колоде {deck_name} один шаблон добавлен несколько раз"
                )

        event_titles = {
            card.title
            for card in self.event_cards
        }

        room_titles = {
            card.title
            for card in self.room_cards
        }

        for ending in self.endings:
            if ending.condition is not None:
                validate_world_card_references(
                    ending.condition,
                    event_titles,
                    room_titles,
                )

        # Проверяем индивидуальную колоду ActionCards.
        if self.action_cards or self.num_players >= 6:
            total_copies = sum(
                card.max_copies
                for card in self.action_cards
            )

            if total_copies < self.num_players:
                raise ValueError(
                    "Суммарное максимальное количество экземпляров "
                    "ActionCards должно быть не меньше количества игроков"
                )

            configured_types = {
                card.effect_type
                for card in self.action_cards
            }

            # Не допускаем раздачу одинакового типа всем игрокам.
            if self.action_cards and len(configured_types) < 2:
                raise ValueError(
                    "Для разнообразной раздачи необходимо добавить "
                    "не менее двух разных типов ActionCards"
                )

            # Не разрешаем дублировать один и тот же вариант карты.
            card_keys = [
                (card.effect_type, card.category_key)
                for card in self.action_cards
            ]

            if len(card_keys) != len(set(card_keys)):
                raise ValueError(
                    "Один и тот же вариант ActionCard добавлен "
                    "в колоду несколько раз"
                )

            # При шести и более игроках должны присутствовать все шесть типов.
            if self.num_players >= 6:
                missing_types = (
                    set(ACTION_CARD_TYPES) - configured_types
                )

                if missing_types:
                    raise ValueError(
                        "При шести и более игроках в колоде должны "
                        "быть представлены все шесть типов ActionCards"
                    )

            replacement_ids = {
                card_id
                for card in self.action_cards
                for card_id in card.replacement_card_ids
            }

            if replacement_ids & set(self.character_card_ids):
                raise ValueError(
                    "Карточки-источники для замен должны быть дополнительными "
                    "и не должны назначаться игрокам"
                )

        if len(self.character_card_ids) != self.num_players:
            raise ValueError(
                "Количество карточек должно совпадать с количеством игроков"
            )

        if len(self.character_card_ids) != len(
            set(self.character_card_ids)
        ):
            raise ValueError("Нельзя выбирать одну карточку несколько раз")

        selected_ids = set(self.character_card_ids)

        for ending in self.endings:
            ending_ids = (
                set(ending.must_include_card_ids)
                | set(ending.must_exclude_card_ids)
            )

            if not ending_ids.issubset(selected_ids):
                raise ValueError(
                    "Концовка ссылается на карточку, "
                    "не выбранную для игры"
                )

        unconditional_endings = [
            index
            for index, ending in enumerate(self.endings)
            if (
                not ending.must_include_card_ids
                and not ending.must_exclude_card_ids
                and ending.condition is None
            )
        ]

        if len(unconditional_endings) > 1:
            raise ValueError(
                "Можно задать только одну дефолтную концовку"
            )

        if (
            unconditional_endings
            and unconditional_endings[0] != len(self.endings) - 1
        ):
            raise ValueError(
                "Дефолтная концовка должна находиться последней"
            )

        return self


class GameActionCardRead(BaseModel):
    id: int
    title: str
    description: str
    effect_type: str
    category_key: str | None
    max_copies: int
    require_same_visibility: bool
    replacement_card_ids: list[int] = Field(
        default_factory=list
    )

    model_config = ConfigDict(from_attributes=True)


class GameRead(BaseModel):
    id: int
    code: str
    apocalypse_text: str

    num_players: int
    end_threshold: int

    status: str
    current_round: int
    current_phase: str

    character_card_ids: list[int]
    endings: list[GameEnding]

    ending_text: str | None

    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    action_cards: list[GameActionCardRead] = Field(
        default_factory=list
    )

    event_cards: list[GameWorldCardRead] = Field(
        default_factory=list
    )

    room_cards: list[GameWorldCardRead] = Field(
        default_factory=list
    )

    model_config = ConfigDict(from_attributes=True)


class GameDuplicateRequest(BaseModel):
    code: GameCode
