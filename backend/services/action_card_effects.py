from sqlalchemy import select
from sqlalchemy.orm import Session

from models import ActionCardEffect


def get_pending_forced_reveal(
    db: Session,
    player_id: int,
    round_number: int,
) -> ActionCardEffect | None:
    return db.scalar(
        select(ActionCardEffect)
        .where(
            ActionCardEffect.effect_type == "force_reveal_category",
            ActionCardEffect.target_player_id == player_id,
            ActionCardEffect.due_round == round_number,
            ActionCardEffect.is_active.is_(True),
            ActionCardEffect.is_resolved.is_(False),
        )
        .order_by(ActionCardEffect.id)
        .limit(1)
    )


def is_player_protected(
    db: Session,
    game_id: int,
    player_id: int,
    round_number: int,
) -> bool:
    effect_id = db.scalar(
        select(ActionCardEffect.id)
        .where(
            ActionCardEffect.game_id == game_id,
            ActionCardEffect.effect_type == "protect_from_vote",
            ActionCardEffect.target_player_id == player_id,
            ActionCardEffect.start_round == round_number,
            ActionCardEffect.is_active.is_(True),
        )
        .limit(1)
    )

    return effect_id is not None


def is_vote_blocked(
    db: Session,
    game_id: int,
    voter_player_id: int,
    target_player_id: int,
) -> bool:
    """
    Проверяет, запрещено ли голосующему голосовать
    против владельца действующей карты.
    """

    effect_id = db.scalar(
        select(ActionCardEffect.id)
        .where(
            ActionCardEffect.game_id == game_id,
            ActionCardEffect.effect_type == "block_vote_against_owner",
            ActionCardEffect.owner_player_id == target_player_id,
            ActionCardEffect.target_player_id == voter_player_id,
            ActionCardEffect.is_active.is_(True),
        )
        .limit(1)
    )

    return effect_id is not None

def expire_round_effects(
    db: Session,
    game_id: int,
    round_number: int,
) -> None:
    """
    Завершает защиту и принудительное раскрытие, срок действия которых относится к завершаемому раунду.
    Если ведущий досрочно пропустил обязательное раскрытие, эффект также закрывается, чтобы не зависнуть в БД.
    """

    effects = db.scalars(
        select(ActionCardEffect).where(
            ActionCardEffect.game_id == game_id,
            ActionCardEffect.is_active.is_(True),
        )
    ).all()

    for effect in effects:
        protection_expired = (
            effect.effect_type == "protect_from_vote"
            and effect.start_round == round_number
        )

        forced_reveal_expired = (
            effect.effect_type == "force_reveal_category"
            and effect.due_round == round_number
        )

        if protection_expired or forced_reveal_expired:
            effect.is_active = False
            effect.is_resolved = True
