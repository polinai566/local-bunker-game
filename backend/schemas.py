from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints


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

    gender: CardText
    age: CardText
    profession: CardText
    physical_health: CardText
    mental_health: CardText
    character: CardText
    baggage: CardText
    extra: CardText


class CharacterCardRead(CharacterCardCreate):
    id: int

    model_config = ConfigDict(from_attributes=True)


class AdminLoginRequest(BaseModel):
    password: str


class AdminLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
