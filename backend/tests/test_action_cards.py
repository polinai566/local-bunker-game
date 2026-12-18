from collections import Counter
from types import SimpleNamespace

import pytest

from action_card_constants import ACTION_CARD_TYPES
from services.action_cards import plan_initial_action_card_distribution


def make_card(
    effect_type,
    max_copies=1,
):
    return SimpleNamespace(
        effect_type=effect_type,
        max_copies=max_copies,
    )


def test_distribution_keeps_excess_instances_in_reserve_and_balances_types():
    definitions = [
        make_card("exchange_any_category", 2),
        make_card("protect_from_vote", 2),
        make_card("block_vote_against_owner", 2),
    ]

    selected, reserve = plan_initial_action_card_distribution(
        definitions,
        player_count=3,
    )

    assert len(selected) == 3
    assert len(reserve) == 3

    selected_counts = Counter(
        card.effect_type
        for card in selected
    )

    assert selected_counts == Counter({
        "exchange_any_category": 1,
        "protect_from_vote": 1,
        "block_vote_against_owner": 1,
    })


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


def test_distribution_rejects_single_type_for_multiple_players():
    definitions = [
        make_card("exchange_any_category", max_copies=3),
    ]

    with pytest.raises(ValueError):
        plan_initial_action_card_distribution(
            definitions,
            player_count=3,
        )
