import math
import re
from collections.abc import Callable
from typing import Any


WORLD_CARD_TYPES = {
    "event",
    "room",
}

MAX_WORLD_CARD_TITLE_LENGTH = 100


CATEGORY_KEYS = {
    "biology",
    "profession",
    "physical_health",
    "mental_health",
    "character",
    "baggage",
    "hobby",
    "extra",
}

STRING_COMPARISONS = {
    "equals",
    "not_equals",
    "contains",
    "not_contains",
    "is_empty",
    "is_not_empty",
}

NUMBER_COMPARISONS = {
    "number_eq",
    "number_gt",
    "number_gte",
    "number_lt",
    "number_lte",
}

COUNT_COMPARISONS = {
    "eq",
    "ne",
    "gt",
    "gte",
    "lt",
    "lte",
}

VARIABLE_PATTERN = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]{0,31}$")
NUMBER_PATTERN = re.compile(r"-?\d+(?:[.,]\d+)?")

MAX_CONDITION_DEPTH = 12
MAX_CONDITION_NODES = 100
MAX_LOGICAL_CHILDREN = 20
MAX_TEXT_VALUE_LENGTH = 300


def _check_keys(
    node: dict,
    required: set[str],
    optional: set[str] | None = None,
) -> None:
    optional = optional or set()

    missing = required - set(node)
    unexpected = set(node) - required - optional

    if missing:
        raise ValueError(
            f"В условии отсутствуют поля: {sorted(missing)}"
        )

    if unexpected:
        raise ValueError(
            f"Неизвестные поля условия: {sorted(unexpected)}"
        )


def _validate_variable(value: Any) -> str:
    if (
        not isinstance(value, str)
        or not VARIABLE_PATTERN.fullmatch(value)
    ):
        raise ValueError(
            "Некорректное имя переменной игрока"
        )

    return value


def _validate_node(
    node: Any,
    scope: frozenset[str],
    depth: int,
    budget: list[int],
) -> None:
    if depth > MAX_CONDITION_DEPTH:
        raise ValueError(
            "Превышена максимальная глубина условий"
        )

    if not isinstance(node, dict):
        raise ValueError(
            "Условие должно быть JSON-объектом"
        )

    budget[0] += 1

    if budget[0] > MAX_CONDITION_NODES:
        raise ValueError(
            "Слишком большое количество условий"
        )

    op = node.get("op")

    # Логические операторы И / ИЛИ.
    if op in {"and", "or"}:
        _check_keys(
            node,
            {"op", "conditions"},
        )

        conditions = node["conditions"]

        if (
            not isinstance(conditions, list)
            or not 2 <= len(conditions)
            <= MAX_LOGICAL_CHILDREN
        ):
            raise ValueError(
                "И / ИЛИ должны содержать от 2 до 20 условий"
            )

        for child in conditions:
            _validate_node(
                child,
                scope,
                depth + 1,
                budget,
            )

        return

    # Логическое отрицание.
    if op == "not":
        _check_keys(
            node,
            {"op", "condition"},
        )

        _validate_node(
            node["condition"],
            scope,
            depth + 1,
            budget,
        )

        return

    # Существование хотя бы одного игрока.
    if op == "exists":
        _check_keys(
            node,
            {"op", "var", "where"},
            {"different_from"},
        )

        variable = _validate_variable(node["var"])

        if variable in scope:
            raise ValueError(
                f"Переменная {variable} уже используется"
            )

        different_from = node.get("different_from")

        if different_from is not None:
            different_from = _validate_variable(
                different_from
            )

            if different_from not in scope:
                raise ValueError(
                    "different_from ссылается "
                    "на неизвестного игрока"
                )

        _validate_node(
            node["where"],
            scope | {variable},
            depth + 1,
            budget,
        )

        return

    # Подсчёт количества игроков.
    if op == "count":
        _check_keys(
            node,
            {
                "op",
                "var",
                "where",
                "comparison",
                "value",
            },
            {"different_from"},
        )

        variable = _validate_variable(node["var"])

        if variable in scope:
            raise ValueError(
                f"Переменная {variable} уже используется"
            )

        different_from = node.get("different_from")

        if different_from is not None:
            different_from = _validate_variable(
                different_from
            )

            if different_from not in scope:
                raise ValueError(
                    "different_from ссылается "
                    "на неизвестного игрока"
                )

        if node["comparison"] not in COUNT_COMPARISONS:
            raise ValueError(
                "Неизвестный оператор подсчёта"
            )

        value = node["value"]

        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or not 0 <= value <= 1000
        ):
            raise ValueError(
                "Количество игроков должно быть "
                "целым числом от 0 до 1000"
            )

        _validate_node(
            node["where"],
            scope | {variable},
            depth + 1,
            budget,
        )

        return

    # Проверка того, открывалась ли карта события или помещения.
    if op == "world_card":
        _check_keys(
            node,
            {
                "op",
                "card_type",
                "card_title",
                "opened",
            },
        )

        if node["card_type"] not in WORLD_CARD_TYPES:
            raise ValueError(
                "Неизвестный тип мировой карты"
            )

        title = node["card_title"]

        if (
            not isinstance(title, str)
            or not title.strip()
            or len(title) > MAX_WORLD_CARD_TITLE_LENGTH
        ):
            raise ValueError(
                "Необходимо указать название мировой карты"
            )

        if not isinstance(node["opened"], bool):
            raise ValueError(
                "Поле opened должно быть логическим значением"
            )

        return

    # Проверка конкретной характеристики персонажа.
    if op == "category":
        _check_keys(
            node,
            {
                "op",
                "player",
                "category_key",
                "comparison",
            },
            {"value"},
        )

        variable = _validate_variable(node["player"])

        if variable not in scope:
            raise ValueError(
                f"Игрок {variable} не определён"
            )

        if node["category_key"] not in CATEGORY_KEYS:
            raise ValueError(
                "Неизвестная категория персонажа"
            )

        comparison = node["comparison"]

        if comparison in STRING_COMPARISONS:
            if comparison in {
                "is_empty",
                "is_not_empty",
            }:
                if "value" in node:
                    raise ValueError(
                        "Для проверки пустого значения "
                        "поле value не используется"
                    )
            else:
                value = node.get("value")

                if (
                    not isinstance(value, str)
                    or not value.strip()
                    or len(value) > MAX_TEXT_VALUE_LENGTH
                ):
                    raise ValueError(
                        "Необходимо указать корректное "
                        "текстовое значение"
                    )

        elif comparison in NUMBER_COMPARISONS:
            value = node.get("value")

            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise ValueError(
                    "Числовое сравнение требует "
                    "конечного числового значения"
                )

        else:
            raise ValueError(
                "Неизвестный оператор сравнения категории"
            )

        return

    raise ValueError(
        f"Неизвестный тип условия: {op}"
    )


def validate_ending_condition(
    condition: dict,
) -> None:
    """
    Проверяет структуру дерева логических условий.

    Переменные игроков доступны только внутри
    своей области вложенности.
    """

    _validate_node(
        condition,
        scope=frozenset(),
        depth=1,
        budget=[0],
    )


def validate_world_card_references(
    condition: dict,
    event_titles: set[str],
    room_titles: set[str],
) -> None:
    """
    Проверяет, что все карты из условий концовок
    присутствуют в колодах конкретной игры.
    """

    normalized_event_titles = {
        title.strip().casefold()
        for title in event_titles
    }

    normalized_room_titles = {
        title.strip().casefold()
        for title in room_titles
    }

    def visit(node: dict) -> None:
        if node.get("op") == "world_card":
            card_type = node["card_type"]
            card_title = node["card_title"].strip().casefold()

            available_titles = (
                normalized_event_titles
                if card_type == "event"
                else normalized_room_titles
            )

            if card_title not in available_titles:
                raise ValueError(
                    "Условие концовки ссылается на отсутствующую "
                    f"карту: {node['card_title']}"
                )

        for child in node.get("conditions", []):
            visit(child)

        for key in ("condition", "where"):
            child = node.get(key)

            if isinstance(child, dict):
                visit(child)

    visit(condition)


def _compare_numbers(
    left: float,
    comparison: str,
    right: float,
) -> bool:
    if comparison in {"eq", "number_eq"}:
        return left == right

    if comparison == "ne":
        return left != right

    if comparison in {"gt", "number_gt"}:
        return left > right

    if comparison in {"gte", "number_gte"}:
        return left >= right

    if comparison in {"lt", "number_lt"}:
        return left < right

    if comparison in {"lte", "number_lte"}:
        return left <= right

    return False


def _evaluate_node(
    node: dict,
    survivors: list,
    bindings: dict[str, Any],
    get_category_value: Callable[[Any, str], str],
    opened_world_cards: list,
) -> bool:

    op = node["op"]

    if op == "and":
        return all(
            _evaluate_node(
                child,
                survivors,
                bindings,
                get_category_value,
                opened_world_cards,
            )
            for child in node["conditions"]
        )

    if op == "or":
        return any(
            _evaluate_node(
                child,
                survivors,
                bindings,
                get_category_value,
                opened_world_cards,
            )
            for child in node["conditions"]
        )

    if op == "not":
        return not _evaluate_node(
            node["condition"],
            survivors,
            bindings,
            get_category_value,
            opened_world_cards,
        )

    if op == "exists":
        excluded_player = (
            bindings.get(node["different_from"])
            if node.get("different_from")
            else None
        )

        for player in survivors:
            if (
                excluded_player is not None
                and player.id == excluded_player.id
            ):
                continue

            nested_bindings = {
                **bindings,
                node["var"]: player,
            }

            if _evaluate_node(
                node["where"],
                survivors,
                nested_bindings,
                get_category_value,
                opened_world_cards,
            ):
                return True

        return False

    if op == "count":
        excluded_player = (
            bindings.get(node["different_from"])
            if node.get("different_from")
            else None
        )

        matched = 0

        for player in survivors:
            if (
                excluded_player is not None
                and player.id == excluded_player.id
            ):
                continue

            nested_bindings = {
                **bindings,
                node["var"]: player,
            }

            if _evaluate_node(
                node["where"],
                survivors,
                nested_bindings,
                get_category_value,
                opened_world_cards,
            ):
                matched += 1

        return _compare_numbers(
            matched,
            node["comparison"],
            node["value"],
        )

    if op == "world_card":
        card_type = node["card_type"]
        expected_title = node["card_title"].strip().casefold()

        was_opened = any(
            (
                card.get("card_type")
                if isinstance(card, dict)
                else getattr(card, "card_type", None)
            ) == card_type
            and (
                card.get("title")
                if isinstance(card, dict)
                else getattr(card, "title", "")
            ).strip().casefold() == expected_title
            for card in opened_world_cards
        )

        return was_opened is node["opened"]

    if op == "category":
        player = bindings[node["player"]]

        actual = get_category_value(
            player,
            node["category_key"],
        )

        actual = str(actual or "").strip()

        comparison = node["comparison"]

        if comparison == "is_empty":
            return not actual

        if comparison == "is_not_empty":
            return bool(actual)

        if comparison in STRING_COMPARISONS:
            left = actual.casefold()
            right = node["value"].strip().casefold()

            if comparison == "equals":
                return left == right

            if comparison == "not_equals":
                return left != right

            if comparison == "contains":
                return right in left

            if comparison == "not_contains":
                return right not in left

        if comparison in NUMBER_COMPARISONS:
            match = NUMBER_PATTERN.search(actual)

            if match is None:
                return False

            actual_number = float(
                match.group().replace(",", ".")
            )

            return _compare_numbers(
                actual_number,
                comparison,
                node["value"],
            )

    return False


def evaluate_ending_condition(
    condition: dict,
    survivors: list,
    get_category_value: Callable[[Any, str], str],
    opened_world_cards: list | None = None,
) -> bool:
    """
    Вычисляет условие концовки.

    Проверяет характеристики выживших и историю
    открытых событий и помещений.
    """

    validate_ending_condition(condition)

    return _evaluate_node(
        condition,
        survivors,
        bindings={},
        get_category_value=get_category_value,
        opened_world_cards=opened_world_cards or [],
    )
