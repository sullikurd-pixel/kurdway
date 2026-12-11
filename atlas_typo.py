"""Conservative multilingual geographic typo matching."""

from atlas_names import search_index_text


MAX_NAME_LENGTH = 100
MAX_DISTANCE = 2


def edit_distance(left, right):
    """Optimal string alignment distance."""

    if len(left) > MAX_NAME_LENGTH:
        raise ValueError("Input too long")

    if len(right) > MAX_NAME_LENGTH:
        raise ValueError("Input too long")

    previous_previous = None
    previous = list(range(len(right) + 1))

    for i, a in enumerate(left, 1):

        current = [i]

        for j, b in enumerate(right, 1):

            cost = int(a != b)

            value = min(
                previous[j] + 1,
                current[j - 1] + 1,
                previous[j - 1] + cost
            )

            if (
                i > 1
                and j > 1
                and a == right[j - 2]
                and left[i - 2] == b
            ):
                value = min(
                    value,
                    previous_previous[j - 2] + 1
                )

            current.append(value)

        previous_previous = previous
        previous = current

    return previous[-1]


def typo_budget(length):

    if length < 5:
        return 0

    if length < 9:
        return 1

    return MAX_DISTANCE


def typo_score(query, candidate):
    """Return an approximate match distance or None."""

    if not isinstance(query, str):
        return None

    if not isinstance(candidate, str):
        return None

    if max(len(query), len(candidate)) > MAX_NAME_LENGTH:
        return None

    query = search_index_text(query.strip())
    candidate = search_index_text(candidate.strip())

    if not query or not candidate:
        return None

    if max(len(query), len(candidate)) > MAX_NAME_LENGTH:
        return None

    if query == candidate:
        return 0

    # Avoid fuzzy matching numeric identifiers,
    # punctuation, or very short geographic names.

    if not query.isalpha() or not candidate.isalpha():
        return None

    budget = typo_budget(
        min(len(query), len(candidate))
    )

    if not budget:
        return None

    if abs(len(query) - len(candidate)) > budget:
        return None

    distance = edit_distance(query, candidate)

    return distance if distance <= budget else None
