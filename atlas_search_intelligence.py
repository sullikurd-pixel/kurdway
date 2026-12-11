"""Conservative fallback for geographic spelling errors."""

import re
from atlas_names import search_index_text
from atlas_typo import typo_score, typo_budget

MAX_FUZZY_ROWS = 2000


def fuzzy_rank(query, names):
    query = search_index_text(query.strip())

    if (
        not query.isalpha()
        or not typo_budget(len(query))
        or len(query) > 100
    ):
        return None

    scores = []

    for name in names:
        if not isinstance(name, str):
            continue

        candidates = [name, *name.split()]

        for candidate in candidates:
            score = typo_score(query, candidate)

            if score is not None:
                scores.append(score)

            canonical = search_index_text(candidate)

            if (
                query.isascii()
                and query.isalpha()
                and canonical.isascii()
                and canonical.isalpha()
                and len(query) >= 5
            ):
                folded_query = re.sub(
                    r"([a-z])\1+", r"\1", query
                )
                folded_candidate = re.sub(
                    r"([a-z])\1+", r"\1", canonical
                )

                if (
                    folded_query != query
                    or folded_candidate != canonical
                ):
                    alias_score = typo_score(
                        folded_query,
                        folded_candidate
                    )

                    if alias_score is not None:
                        scores.append(alias_score)

    if not scores:
        return None

    return 4 + min(scores)


def smart_search(db, q, region, category, language, limit):
    from fast_search_engine import indexed_search
    from geographic_search import search_rows

    results = indexed_search(
        db, q, region, category, language, limit
    )

    if results:
        return results

    needle = search_index_text(q.strip())

    if (
        not needle.isalpha()
        or not typo_budget(len(needle))
        or len(needle) > 100
    ):
        return []

    from atlas_indexed_fuzzy import indexed_fuzzy

    return indexed_fuzzy(
        db, q, region, category, language, limit
    )
