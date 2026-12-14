"""Source-preserving trail inventory.

OSM objects are candidates, not verified hiking routes.
"""

from collections import Counter

from atlas_pbf_inventory import (
    parse_opl,
    CATEGORIES
)

GROUPS = {
    key: CATEGORIES[key]
    for key in ("highway", "route")
}

ALLOWED = frozenset(
    key + "=" + value
    for key, values in GROUPS.items()
    for value in values
)


def expressions():

    return [
        "nwr/" + key + "=" + ",".join(values)
        for key, values in GROUPS.items()
    ]


def trail_inventory(lines):

    categories = Counter()
    unnamed = Counter()
    types = Counter()
    identities = set()

    for line in lines:

        if not line.strip():
            continue

        item = parse_opl(line)

        matches = [
            value
            for value in item["categories"]
            if value in ALLOWED
        ]

        if not matches:
            continue

        identity = item["identity"]

        if identity in identities:
            raise ValueError(
                "Duplicate source identity"
            )

        identities.add(identity)

        types[item["object_type"]] += 1

        categories.update(matches)

        if not item["named"]:
            unnamed.update(matches)

    return {
        "matching_objects": len(identities),
        "category_counts": dict(categories),
        "unnamed_categories": dict(unnamed),
        "object_types": dict(types),
        "mandatory_name_filter": False,
        "minimum_length_filter": False,
        "regional_quota_used": False,
        "geometry_reconstructed": False,
        "routing_graph_built": False,
        "access_verified": False,
        "navigation_verified": False,
        "safety_verified": False,
        "coverage_complete": False,
        "public_release_approved": False
    }


def _orient_members(parts, reversible):
    """Find a continuous traversal in source order using shared node IDs only."""
    # A two-state dynamic program retains both orientations until later members
    # resolve ambiguity. Explicit forward/backward roles have already been applied.
    paths = []
    for index, ids in enumerate(parts):
        choices = {}
        for reverse in ((False, True) if reversible[index] else (False,)):
            if not index:
                choices[reverse] = None
                continue
            start = ids[-1] if reverse else ids[0]
            previous = parts[index-1]
            for prior in paths[-1]:
                if (previous[0] if prior else previous[-1]) == start:
                    choices[reverse] = prior
                    break
        if not choices:
            return parts, False
        paths.append(choices)
    reverse = next(iter(paths[-1]))
    oriented = list(parts)
    for index in reversed(range(len(parts))):
        if reverse:
            oriented[index] = parts[index][::-1]
        reverse = paths[index][reverse]
    return oriented, True


def _route_parts(members, ways, nodes):
    """Keep member order and explicit roles. Never bridge gaps by proximity."""
    from trail_geometry import inspect_geometry

    parts = []
    reversible = []
    unresolved = []
    points = 0
    for index, (kind, ref, role) in enumerate(members):
        if kind == "n":
            # A stop or label node is not evidence of a trailhead or a line.
            continue
        if kind != "w" or role not in ("", "forward", "backward"):
            unresolved.append(index)
            continue
        ids = ways.get(ref, ())
        if len(ids) < 2 or any(node not in nodes for node in ids):
            unresolved.append(index)
            continue
        if role == "backward":
            ids = ids[::-1]
        points += len(ids)
        if points > 100_000:
            return None, "point_budget", ()
        parts.append(ids)
        reversible.append(role == "")

    if unresolved or not parts:
        return None, "unresolved" if unresolved else "no_ways", tuple(unresolved)

    # Even coincident coordinates can represent different bridges or levels.
    parts, connected = _orient_members(parts, reversible)
    lines = [[nodes[node] for node in part] for part in parts]
    if any(len(set(line)) < 2 for line in lines):
        return None, "degenerate", ()
    geometry = ({"type": "LineString", "coordinates": lines[0]} if len(lines) == 1
                else {"type": "MultiLineString", "coordinates": lines})
    inspect_geometry(geometry)
    return geometry, "ordered" if connected else "disconnected", ()


def expand_members(identity, relations, *, depth_limit=8, member_limit=10_000):
    """Expand only plain route memberships. Preserve repeated visits, never infer branches."""
    flat, issues = [], []
    visited = 0

    def visit(key, ancestors):
        nonlocal visited
        if key in ancestors:
            issues.append(("cycle", key))
        elif len(ancestors) > depth_limit:
            issues.append(("depth_limit", key))
        elif key not in relations:
            issues.append(("missing_or_non_route_child", key))
        elif not relations[key] and ancestors:
            issues.append(("empty_child", key))
        else:
            start = len(flat)
            for kind, ref, role in relations[key]:
                if visited >= member_limit:
                    issues.append(("member_limit", key))
                    return
                visited += 1
                if kind == "r" and not role:
                    visit(ref, ancestors + (key,))
                elif kind == "r" or (kind == "w" and role not in ("", "forward", "backward")):
                    issues.append(("unsupported_role", ref, role))
                elif kind in ("n", "w"):
                    flat.append((kind, ref, role))
                else:
                    issues.append(("unknown_member", ref))
            if ancestors and not any(m[0] == "w" for m in flat[start:]):
                issues.append(("child_without_ways", key))
    visit(identity, ())
    return tuple(flat), issues


def _topology(parts):
    """Count components using endpoints alone and then all documented node identities."""
    def components(endpoints):
        parent = list(range(len(parts)))
        owner = {}

        def root(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for i, ids in enumerate(parts):
            for node in (ids[0], ids[-1]) if endpoints else ids:
                parent[root(i)] = root(owner.setdefault(node, i))
        return len({root(i) for i in range(len(parts))})

    degree = Counter(n for ids in parts for n in (ids[0], ids[-1]))
    return {"endpoint_components": components(True), "node_components": components(False),
            "odd_endpoints": sum(d % 2 for d in degree.values()),
            "branch_nodes": sum(d > 2 for d in degree.values())}


def review_relation(identity, relations, ways, nodes, state, unresolved):
    """Add evidence without overwriting the original observation or reordering it."""
    members = relations[identity]
    nested = any(k == "r" for k, _, _ in members)
    roles = sorted({t for k, _, t in members if k == "w" and t not in ("", "forward", "backward")})
    flat, issues = expand_members(identity, relations)
    parts = []
    count = 0
    for kind, ref, _ in flat:
        if kind != "w":
            continue
        ids = ways.get(ref, ())
        count += len(ids)
        if count > 100_000:
            issues.append(("point_limit", ref))
            break
        if len(ids) < 2:
            issues.append(("missing_or_short_way", ref))
        elif any(n not in nodes for n in ids):
            issues.append(("missing_node", ref))
        else:
            parts.append(ids)
    topology = _topology(parts) if parts and not issues else None
    if state == "disconnected" and topology:
        category = "order_or_direction" if topology["endpoint_components"] == 1 else "separated"
    elif state == "unresolved":
        category = ("nested_and_role" if nested and roles else "nested" if nested else
                    "unsupported_role" if roles else "missing_way_or_node")
    else:
        category = state
    expanded_state = "blocked" if issues else _route_parts(flat, ways, nodes)[1]
    return {"category": category, "original_state": state, "original_member_count": len(members),
            "unresolved_indices": unresolved, "roles": roles, "issues": issues,
            "expanded_state": expanded_state, "expanded_members": len(flat),
            "topology": topology, "access_verified": False, "navigation_allowed": False,
            "trailhead_verified": False, "safety_verified": False, "public_release_approved": False}


def route_observations(path, expected_sha256):
    """Read one trusted OSM extract for private research. Requires pyosmium."""
    import osmium
    from atlas_data_sources import digest
    from atlas_file_security import safe_file

    path = safe_file(path)
    if path.resolve() != path.absolute() or digest(path) != expected_sha256:
        raise ValueError("Unexpected trail source")

    def entities(kind, selector):
        return osmium.FileProcessor(path, kind).with_filter(selector)

    relations = {}
    references = set()
    total = 0
    routes = osmium.filter.TagFilter(*(("route", tag) for tag in GROUPS["route"]))
    for relation in entities(osmium.osm.RELATION, routes):
        total += len(relation.members)
        if total > 250_000 or len(relations) >= 20_000:
            raise ValueError("Relation budget exceeded")
        if relation.id in relations:
            raise ValueError("Duplicate relation")
        members = tuple((m.type, m.ref, m.role) for m in relation.members)
        relations[relation.id] = members
        references.update(ref for kind, ref, _ in members if kind == "w")

    # Only route=hiking/foot children from this same verified snapshot can expand.
    # Other references are retained with an explicit missing/non-route disposition.
    # A trail-only tag filter would discard untagged and road members.
    ways = {}
    wanted = set()
    total = 0
    if references:
        for way in entities(osmium.osm.WAY, osmium.filter.IdFilter(references)):
            total += len(way.nodes)
            if total > 2_000_000:
                raise ValueError("Node reference budget exceeded")
            if way.id in ways:
                raise ValueError("Duplicate way")
            ways[way.id] = tuple(n.ref for n in way.nodes)
            wanted.update(ways[way.id])

    nodes = {}
    if wanted:
        for node in entities(osmium.osm.NODE, osmium.filter.IdFilter(wanted)):
            if node.id in nodes:
                raise ValueError("Duplicate node")
            if node.location.valid():
                nodes[node.id] = (node.lon, node.lat)

    if digest(path) != expected_sha256:
        raise ValueError("Trail source changed during reconstruction")
    for identity, members in relations.items():
        geometry, state, unresolved = _route_parts(members, ways, nodes)
        yield {
            "relation_id": identity, "members": members,
            "source_sha256": expected_sha256, "geometry": geometry,
            "state": state, "unresolved_member_indices": unresolved,
            "review": review_relation(identity, relations, ways, nodes, state, unresolved),
            "navigation_allowed": False, "trailhead_verified": False,
            "safety_verified": False, "public_release_approved": False,
        }
