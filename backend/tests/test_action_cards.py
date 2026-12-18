from collections import Counter
from types import SimpleNamespace

from action_card_constants import ACTION_CARD_TYPES
from services.action_cards import plan_initial_action_card_distribution


def make_card(
    effect_type,
    max_copies=1,
    required=False,
):
    return SimpleNamespace(
        effect_type=effect_type,
        max_copies=max_copies,
        required=required,
    )


def test_required_cards_are_always_in_initial_distribution():
    definitions = [
        make_card("exchange_any_category", 2, required=True),
        make_card("protect_from_vote", 2),
        make_card("block_vote_against_owner", 2),
    ]

    selected, reserve = plan_initial_action_card_distribution(
        definitions,
        player_count=3,
    )

    assert len(selected) == 3
    assert len(reserve) == 3

    assert any(
        card.effect_type == "exchange_any_category"
        for card in selected
    )


def test_six_or_more_players_receive_all_six_action_card_types():
    definitions = [
        make_card(
            effect_type,
            max_copies=3 if effect_type == "exchange_any_category" else 1,
        )
        for effect_type in ACTION_CARD_TYPES
    ]

    selected, reserve = plan_initial_action_card_distribution(
        definitions,
        player_count=7,
    )

    assert len(selected) == 7
    assert len(reserve) == 1

    selected_types = {
        card.effect_type for card in selected
    }

    assert selected_types == set(ACTION_CARD_TYPES)


def test_distribution_balances_types_when_possible():
    definitions = [
        make_card(effect_type, max_copies=3)
        for effect_type in ACTION_CARD_TYPES
    ]

    selected, _ = plan_initial_action_card_distribution(
        definitions,
        player_count=5,
    )

    counts = Counter(
        card.effect_type for card in selected
    )

    assert len(counts) == 5
    assert max(counts.values()) == 1
