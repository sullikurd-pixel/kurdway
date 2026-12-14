import pytest

from atlas_trail_inventory import (
    trail_inventory,
    expressions,
    ALLOWED
)


@pytest.mark.parametrize("tag", [
    "highway=path",
    "highway=footway",
    "highway=track",
    "highway=steps",
    "highway=bridleway",
    "highway=trailhead",
    "route=hiking",
    "route=foot"
])
def test_unnamed_trail_retained(tag):

    prefix = (
        "r" if tag.startswith("route=")
        else "w"
    )

    result = trail_inventory([
        f"{prefix}1 T{tag}"
    ])

    assert result["matching_objects"] == 1

    assert result[
        "unnamed_categories"
    ][tag] == 1


def test_small_trail_retained():

    result = trail_inventory([
        "w1 Thighway=path Nn1,n2"
    ])

    assert result["matching_objects"] == 1

    assert result["minimum_length_filter"] is False


def test_multiple_categories():

    result = trail_inventory([
        "w1 Thighway=path,route=foot Nn1,n2"
    ])

    assert result["matching_objects"] == 1

    assert len(result["category_counts"]) == 2


def test_non_trail_excluded():

    result = trail_inventory([
        "n1 Tnatural=peak x44 y36"
    ])

    assert result["matching_objects"] == 0


def test_duplicate_identity():

    with pytest.raises(ValueError):

        trail_inventory([
            "w1 Thighway=path",
            "w1 Thighway=path"
        ])


def test_object_types_separate():

    result = trail_inventory([
        "n1 Thighway=trailhead x44 y36",
        "w1 Thighway=path Nn1,n2",
        "r1 Troute=hiking Mw1@"
    ])

    assert result["matching_objects"] == 3


def test_no_name_requirement():

    assert all(
        "name=" not in value
        for value in expressions()
    )


def test_no_false_safety_claims():

    result = trail_inventory([])

    for key in (
        "geometry_reconstructed",
        "routing_graph_built",
        "access_verified",
        "navigation_verified",
        "safety_verified",
        "coverage_complete",
        "public_release_approved"
    ):

        assert result[key] is False


def test_ordered_members_require_shared_node_identity():
    from atlas_trail_inventory import _route_parts
    nodes = {1: (1, 1), 2: (2, 1), 3: (3, 1), 4: (2, 1)}
    members = (("w", 10, ""), ("w", 11, "backward"))
    ways = {10: (1, 2), 11: (3, 2)}
    geometry, state, missing = _route_parts(members, ways, nodes)
    assert state == "ordered" and not missing
    assert geometry["type"] == "MultiLineString"
    assert geometry["coordinates"][1] == [nodes[2], nodes[3]]
    ways[11] = (3, 4)
    assert _route_parts(members, ways, nodes)[1] == "disconnected"


def test_relation_cannot_skip_missing_or_unsupported_segments():
    from atlas_trail_inventory import _route_parts
    ways = {1: (1, 2), 2: (2, 3)}
    nodes = {1: (1, 1), 2: (2, 1)}
    members = (("w", 1, ""), ("w", 2, ""), ("r", 5, ""), ("w", 7, ""))
    assert _route_parts(members, ways, nodes) == (None, "unresolved", (1, 2, 3))
    assert _route_parts([("n", 1, "")], ways, nodes) == (None, "no_ways", ())
    assert _route_parts([("w", 1, "")], ways, nodes)[0]["type"] == "LineString"


def test_unmarked_ways_may_reverse_but_explicit_roles_are_binding():
    from atlas_trail_inventory import _route_parts
    nodes = {index: (index, 1) for index in range(1, 5)}
    ways = {1: (2, 1), 2: (2, 3), 3: (4, 3)}
    members = [("w", 1, ""), ("w", 2, "forward"), ("w", 3, "")]
    geometry, state, _ = _route_parts(members, ways, nodes)
    assert state == "ordered"
    assert geometry["coordinates"] == [[nodes[i], nodes[i+1]] for i in range(1, 4)]
    members[0] = ("w", 1, "forward")
    assert _route_parts(members, ways, nodes)[1] == "disconnected"


def test_compact_index_snapshot_and_network(tmp_path, monkeypatch):
    from contextlib import closing
    import sqlite3
    import atlas_trail_index as index

    source = tmp_path / "synthetic.osm.pbf"
    source.write_bytes(b"synthetic")
    source.chmod(0o600)
    checksum = index.digest(source)
    scale = index.SCALE
    a = (1, -scale, scale)
    b = (2, -scale + 1, scale)
    c = (3, -scale + 2, scale)
    ways = [
        (1, {"highway": "path", "surface": "gravel"}, [a, b]),
        (2, {"highway": "track"}, [b, c]),
        (3, {}, [(4, *b[1:]), (5, *c[1:])]),
        (4, {}, [c, None]), (5, {"area": "yes"}, [a, b, a]), (6, {}, [a, a])
    ]
    monkeypatch.setattr(index, "_stream", lambda path: iter(ways))
    monkeypatch.setattr(index.shutil, "disk_usage", lambda path: type("Usage", (), {"free": 4*1024**3}))
    target = index.build(source, checksum, tmp_path)
    assert target.stat().st_mode & 0o077 == 0
    monkeypatch.setattr(index, "_stream", lambda path: pytest.fail("unnecessary rebuild"))
    assert index.build(source, checksum, tmp_path) == target
    with closing(index._open(target)) as db:
        with pytest.raises(sqlite3.OperationalError):
            db.execute("DELETE FROM ways")
        bounds = (-1, 0, 0, 1)
        assert index.candidates(db, *bounds, limit=2) == ([1, 2], 2)
        assert index.candidates(db, *bounds, after=2) == ([3], None)
        assert index.candidates(db, 0, 0, 1, 1) == ([], None)
        with pytest.raises(ValueError):
            index.candidates(db, *bounds, limit=201)
        first = index.way_geometry(db, 1)
        assert first["geometry"]["coordinates"][1] == [-0.9999999, 1]
        assert first["tags"]["surface"] == "gravel"
        assert not first["navigation_allowed"]
        for key in (4, 5, 6):
            assert index.way_geometry(db, key)["geometry"] is None
        report = index.connectivity(db, bounds)
        assert report["components"] == 2 and report["node_count"] == 5
        assert report["complete_window"]
        assert not index.connectivity(db, bounds, max_points=3)["complete_window"]
        assert not index.connectivity(db, bounds, max_ways=2)["complete_window"]
    source.write_bytes(b"changed")
    with pytest.raises(ValueError):
        index.build(source, checksum, tmp_path)


def test_inconsistent_nodes_block_connectivity():
    import sqlite3
    import atlas_trail_index as index
    db = sqlite3.connect(":memory:")
    try:
        index._schema(db)
        index._insert(db, 1, {}, [(1, 1, 1), (2, 2, 2)])
        index._insert(db, 2, {}, [(2, 3, 3), (3, 4, 4)])
        with pytest.raises(ValueError, match="coordinate conflict"):
            index.connectivity(db, (0, 0, 1, 1))
    finally:
        db.close()


def test_budget_or_interruption_cannot_publish_partial_index(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import atlas_trail_index as index

    source = tmp_path / "source.osm.pbf"
    source.touch(mode=0o600)
    checksum = index.digest(source)
    monkeypatch.setattr(index.shutil, "disk_usage", lambda path: SimpleNamespace(free=index.RESERVE))
    with pytest.raises(RuntimeError, match="Insufficient space"):
        index.build(source, checksum, tmp_path)

    def interrupted(path):
        yield 1, {}, [(1, 0, 0), (2, 1, 1)]
        raise InterruptedError("Interrupted source")

    monkeypatch.setattr(index.shutil, "disk_usage", lambda path: SimpleNamespace(free=4*1024**3))
    monkeypatch.setattr(index, "_stream", interrupted)
    with pytest.raises(InterruptedError):
        index.build(source, checksum, tmp_path)
    assert not list(tmp_path.glob("*.sqlite3"))
    assert index.digest(source) == checksum


def test_explicit_areas_are_never_network_edges():
    from contextlib import closing
    import sqlite3
    import atlas_trail_index as index

    a, b, c, d = (1, 0, 0), (2, 20, 0), (3, 20, 20), (4, 0, 20)
    with closing(sqlite3.connect(":memory:")) as db:
        index._schema(db)
        for key, ring in enumerate(([a, b, c, d, a], [a, c, b, d, a],
                                    [a, b, c, d], [a, b, c, d, (5, 0, 0)]), 1):
            index._insert(db, key, {"area": "yes"}, ring)
        polygon = index.way_geometry(db, 1)
        assert polygon["geometry"]["type"] == "Polygon"
        assert not polygon["navigation_allowed"]
        for key in (2, 3, 4):
            assert index.way_geometry(db, key)["geometry"] is None
        assert index.candidates(db, 0, 0, 1, 1) == ([], None)


def test_reconstruction_guard_enforces_shared_limits_and_restores(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import atlas_trail_index as index
    before = index.resource.getrlimit(index.resource.RLIMIT_AS)
    usage = SimpleNamespace(free=4*1024**3)
    monkeypatch.setattr(index.shutil, "disk_usage", lambda _: usage)
    with index.reconstruction_guard(tmp_path) as admit:
        assert 0 < index.resource.getrlimit(index.resource.RLIMIT_AS)[0] <= index.MEMORY
        with pytest.raises(RuntimeError, match="already running"):
            with index.reconstruction_guard(tmp_path):
                pytest.fail("overlapping jobs")
        admit(index.ALLOCATION)
        usage.free -= 1
        with pytest.raises(RuntimeError, match="Insufficient"):
            admit(index.ALLOCATION)
        usage.free = index.RESERVE
        with pytest.raises(RuntimeError, match="Insufficient"):
            admit()
    assert index.resource.getrlimit(index.resource.RLIMIT_AS) == before


def test_nested_memberships_keep_order_and_do_not_authorize():
    from atlas_trail_inventory import expand_members, review_relation
    relations = {1: (("w", 11, ""), ("r", 2, "")), 2: (("w", 12, "backward"),)}
    flat, issues = expand_members(1, relations)
    assert flat == (("w", 11, ""), ("w", 12, "backward")) and not issues
    result = review_relation(1, relations, {11: (1, 2), 12: (3, 2)},
                             {1: (0, 0), 2: (0, 1), 3: (0, 2)}, "unresolved", (1,))
    assert result["expanded_state"] == "ordered"
    assert result["original_state"] == "unresolved"
    assert not any(result[k] for k in ("navigation_allowed", "public_release_approved",
                                       "safety_verified", "access_verified", "trailhead_verified"))
    relations[2] += (("r", 1, ""),)
    assert ("cycle", 1) in expand_members(1, relations)[1]
    assert ("depth_limit", 2) in expand_members(1, relations, depth_limit=0)[1]
    assert ("member_limit", 1) in expand_members(1, relations, member_limit=1)[1]


def test_nested_missing_role_and_repeated_members():
    from atlas_trail_inventory import expand_members
    member = ("r", 2, "")
    relations = {1: (member, member, ("r", 3, ""), ("w", 4, "alternative")),
                 2: (("w", 8, "forward"),)}
    flat, errors = expand_members(1, relations)
    assert flat == relations[2]*2
    assert ("missing_or_non_route_child", 3) in errors
    assert ("unsupported_role", 4, "alternative") in errors
    assert ("child_without_ways", 2) in expand_members(1, {1: (member,), 2: (("n", 4, ""),)})[1]


def test_review_differentiates_internal_intersection_and_separate_components():
    from atlas_trail_inventory import _topology
    result = _topology([(1, 2, 3), (4, 2, 5), (6, 7)])
    assert result["endpoint_components"] == 3 and result["node_components"] == 2
    result = _topology([(1, 2), (1, 3), (1, 4)])
    assert result["odd_endpoints"] == 4 and result["branch_nodes"] == 1
