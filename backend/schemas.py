from typing import Annotated, Any, Literal
from datetime import datetime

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


class GameStateRead(GameLobbyRead):
    status: str
    room_closed: bool = False
    current_phase: str
    current_round: int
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

    last_eliminated_player_name: str | None = None
    ending_text: str | None = None

    character_card: CharacterCardRead | None = None
    character_assignments: list[PlayerCharacterCardRead] | None = None


class GameEnding(BaseModel):
    text: GameText

    must_include_card_ids: list[PositiveInt] = Field(default_factory=list)
    must_exclude_card_ids: list[PositiveInt] = Field(default_factory=list)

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

        return self


class GameCreate(BaseModel):
    code: GameCode
    apocalypse_text: GameText

    num_players: int = Field(gt=2)
    end_threshold: int = Field(ge=0)

    character_card_ids: list[PositiveInt] = Field(min_length=1)

    endings: list[GameEnding] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_game_settings(self):
        if self.end_threshold >= self.num_players:
            raise ValueError(
                "end_threshold должен быть меньше num_players"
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

    model_config = ConfigDict(from_attributes=True)


class GameDuplicateRequest(BaseModel):
    code: GameCode
