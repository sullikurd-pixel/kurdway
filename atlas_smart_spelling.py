"""Private, bounded geographic spelling suggestions.

Exact search always takes priority.
Suggestions are sourced names, not translations.
"""

from atlas_intelligent_search import intelligent_search
from atlas_staging_search import normalize_name
from atlas_typo import edit_distance, typo_budget

MAX_CANDIDATES = 2000
MAX_SUGGESTIONS = 8


def spelling_candidates(db, normalized, country="all"):

    if not 5 <= len(normalized) <= 40:
        return []

    if not normalized.isalpha():
        return []

    budget = min(2, typo_budget(len(normalized)))

    if budget < 1:
        return []

    trigrams = sorted({
        normalized[index:index + 3]
        for index in range(len(normalized) - 2)
    })

    phrase = " OR ".join(
        '"' + gram.replace('"', '""') + '"'
        for gram in trigrams
    )

    rows = db.execute("""
        SELECT n.normalized_name

        FROM geographic_name_fts

        JOIN geographic_names AS n
          ON n.id = geographic_name_fts.rowid

        WHERE geographic_name_fts MATCH :phrase

          AND length(n.normalized_name)
              BETWEEN :minimum AND :maximum

          AND (
              :country = 'all'
              OR n.source_country = :country
          )

        GROUP BY n.normalized_name

        ORDER BY
            abs(length(n.normalized_name) - :length),
            n.normalized_name

        LIMIT :limit

    """, {
        "phrase": phrase,
        "minimum": len(normalized) - budget,
        "maximum": len(normalized) + budget,
        "length": len(normalized),
        "country": country,
        "limit": MAX_CANDIDATES
    }).fetchall()

    scored = []

    for (candidate,) in rows:

        if not candidate.isalpha():
            continue

        distance = edit_distance(
            normalized, candidate
        )

        if 0 < distance <= budget:

            scored.append((
                distance,
                abs(len(candidate) - len(normalized)),
                candidate
            ))

    scored.sort()

    return scored[:MAX_SUGGESTIONS]


def smart_spelling_search(
    db,
    query,
    language="en",
    country="all",
    limit=30
):

    direct = intelligent_search(
        db,
        query,
        language=language,
        country=country,
        limit=limit
    )

    response = {
        "query": query,
        "requested_language": language,
        "results": direct,
        "suggestions": [],
        "correction_applied": False,
        "candidate_recall_complete": False,
        "name_generated": False,
        "public_release_approved": False
    }

    if direct:
        return response

    normalized = normalize_name(query)

    candidates = spelling_candidates(
        db, normalized, country
    )

    seen = set()

    for distance, _, candidate in candidates:

        matches = intelligent_search(
            db,
            candidate,
            language=language,
            country=country,
            limit=100
        )

        for match in matches:

            if match["match_type"] != "exact":
                continue

            identity = match["identity"]

            if identity in seen:
                continue

            seen.add(identity)

            response["suggestions"].append({
                **match,
                "suggested_name": match["matched_name"],
                "match_type": "spelling_suggestion",
                "edit_distance": distance,
                "confirmation_required": True,
                "name_generated": False
            })

            if len(response["suggestions"]) >= limit:
                return response

    return response
