"""Preserve geographic identity and deterministic ranking."""


def geographic_identity(feature):

    props = feature.get("properties", {})

    osm_type = props.get("osm_type")
    osm_id = props.get("osm_id")

    if (
        osm_type in {"node", "way", "relation"}
        and osm_id is not None
        and str(osm_id).isdigit()
    ):
        return ("osm", osm_type, str(osm_id))

    return None


def unique_ranked(records, key, limit):
    """Keep the highest-ranked observation of each OSM object."""

    if limit <= 0:
        return []

    best = {}
    unidentified = []

    for item in records:

        feature = item[3]

        identity = geographic_identity(feature)

        if identity is None:
            unidentified.append(item)
            continue

        previous = best.get(identity)

        if previous is None or key(item) < key(previous):
            best[identity] = item

    ranked = sorted(
        [*best.values(), *unidentified],
        key=key
    )

    return ranked[:limit]
