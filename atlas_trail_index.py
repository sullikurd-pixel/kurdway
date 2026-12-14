"""Private source geometry. No network service, access decisions or routing."""

import argparse
import json
import math
import os
import resource
import shutil
import sqlite3
import struct
import tempfile
from collections import Counter
from contextlib import closing, contextmanager
from pathlib import Path

from atlas_data_sources import digest
from atlas_file_security import atomic_private_write, acquisition_lock, private_directory, safe_file
from atlas_spatial_index import validate_viewport
from atlas_trail_inventory import ALLOWED, route_observations
from trail_geometry import inspect_geometry

# OSM integer coordinates preserve all seven source decimal places.
NODE = struct.Struct("<qii")
SCALE = 10_000_000
RESERVE = 2 * 1024**3
ALLOCATION = 576 * 1024**2
MEMORY = 2560 * 1024**2
MAX_BYTES = 384 * 1024**2
TAGS = ("highway", "route", "surface", "smoothness", "tracktype", "sac_scale",
        "access", "foot", "bicycle", "wheelchair", "oneway", "incline", "area",
        "bridge", "tunnel", "layer", "seasonal", "access:conditional", "foot:conditional")


def _schema(db):
    db.executescript("""
        PRAGMA page_size=4096;
        PRAGMA max_page_count=98304;
        PRAGMA cache_size=-32768;
        PRAGMA trusted_schema=OFF;
        PRAGMA user_version=1;
        CREATE TABLE snapshot(sha256 TEXT PRIMARY KEY, complete INTEGER NOT NULL);
        CREATE TABLE ways(id INTEGER PRIMARY KEY, tags TEXT NOT NULL, nodes BLOB,
                          status TEXT NOT NULL, point_count INTEGER NOT NULL);
        CREATE VIRTUAL TABLE bounds USING rtree_i32(id,west,east,south,north);
    """)


def _insert(db, identity, tags, points):
    if not 0 < identity < 2**63 or len(points) > 100_000:
        raise ValueError("Invalid way or point budget exceeded")
    metadata = json.dumps({k: tags[k] for k in TAGS if k in tags}, separators=(",", ":"))
    status = "line"
    if len(points) < 2 or None in points:
        status = "unresolved"
    elif tags.get("area") == "yes":
        status = "area_review"
    elif all(p[1:] == points[0][1:] for p in points):
        status = "degenerate"
    raw = None
    if status != "unresolved":
        for ref, x, y in points:
            if not (0 < ref < 2**63 and abs(x) <= 180*SCALE and abs(y) <= 90*SCALE):
                raise ValueError("Invalid source node")
        raw = b"".join(NODE.pack(*p) for p in points)
    db.execute("INSERT INTO ways VALUES(?,?,?,?,?)",
               (identity, metadata, raw, status, len(points)))
    if status == "line":
        xs = [p[1] for p in points]
        ys = [p[2] for p in points]
        db.execute("INSERT INTO bounds VALUES(?,?,?,?,?)",
                   (identity, min(xs), max(xs), min(ys), max(ys)))


def _stream(source):
    import osmium
    processor = (osmium.FileProcessor(source).with_locations("sparse_mem_array")
                 .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
                 .with_filter(osmium.filter.TagFilter(*(tuple(t.split("=")) for t in ALLOWED))))
    for way in processor:
        if len(way.nodes) > 100_000:
            raise ValueError("Way exceeds processing budget")
        yield way.id, dict(way.tags), [
            (n.ref, n.location.x, n.location.y) if n.location.valid() else None
            for n in way.nodes
        ]


def _check(db, sha256):
    if (db.execute("PRAGMA user_version").fetchone() != (1,)
            or db.execute("SELECT sha256,complete FROM snapshot").fetchall() != [(sha256, 1)]
            or db.execute("PRAGMA integrity_check").fetchone() != ("ok",)
            or db.execute("SELECT rtreecheck('bounds')").fetchone() != ("ok",)
            or db.execute("SELECT count(*) FROM bounds").fetchone()
            != db.execute("SELECT count(*) FROM ways WHERE status='line'").fetchone()):
        raise ValueError("Invalid trail index")


def _open(path):
    safe_file(path)
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    return db


def build(source, sha256, directory):
    """Build one immutable file per extract. Never overwrite or resume partial data."""
    source = safe_file(source)
    if source.resolve() != source.absolute() or digest(source) != sha256:
        raise ValueError("Unexpected trail source")
    directory = private_directory(directory)
    target = directory / f"trail-v1-{sha256}.sqlite3"
    with acquisition_lock(directory):
        if target.exists():
            with closing(_open(target)) as db:
                _check(db, sha256)
            return target
        if shutil.disk_usage(directory).free < RESERVE + MAX_BYTES + 128*1024**2:
            raise RuntimeError("Insufficient space for private index")
        with tempfile.TemporaryDirectory(dir=directory) as work:
            scratch = Path(work) / "building.sqlite3"
            scratch.touch(mode=0o600, exist_ok=False)
            with closing(sqlite3.connect(scratch)) as db:
                _schema(db)
                for number, row in enumerate(_stream(source), 1):
                    _insert(db, *row)
                    if number % 5000 == 0:
                        db.commit()
                        if shutil.disk_usage(directory).free < RESERVE + 128*1024**2:
                            raise RuntimeError("Working reserve reached")
                if not db.execute("SELECT 1 FROM ways LIMIT 1").fetchone():
                    raise ValueError("No matching ways")
                if digest(source) != sha256:
                    raise ValueError("Source changed during indexing")
                db.execute("INSERT INTO snapshot VALUES(?,1)", (sha256,))
                db.commit()
                _check(db, sha256)
            os.link(scratch, target)
    return target


def candidates(db, west, south, east, north, *, after=0, limit=200):
    """Return research IDs for overlapping envelopes, never a routing decision."""
    validate_viewport(west, south, east, north)
    if type(limit) is not int or not 1 <= limit <= 200 or type(after) is not int or not 0 <= after < 2**63:
        raise ValueError("Invalid candidate pagination")
    rows = db.execute("""
        SELECT id FROM bounds WHERE east>=? AND west<=? AND north>=? AND south<=?
        AND id>? ORDER BY id LIMIT ?
    """, (math.floor(west*SCALE), math.ceil(east*SCALE), math.floor(south*SCALE),
          math.ceil(north*SCALE), after, limit+1)).fetchall()
    ids = [row[0] for row in rows[:limit]]
    return ids, ids[-1] if len(rows) > limit else None


def _simple_ring(points):
    """Validate a small OSM outer ring with exact integer predicates."""
    if not 4 <= len(points) <= 512 or points[0] != points[-1]:
        return False
    xy = [(x, y) for _, x, y in points]
    if len(set(xy)) != len(xy) - 1 or len({p[0] for p in points}) != len(points) - 1:
        return False

    def turn(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])

    edges = list(zip(xy, xy[1:]))
    for i, (a, b) in enumerate(edges):
        if abs(a[0] - b[0]) > 180 * SCALE:
            return False
        previous = edges[i-1][0]
        if turn(previous, a, b) == 0 and sum(
                (previous[k]-a[k])*(b[k]-a[k]) for k in (0, 1)) > 0:
            return False
        for j in range(i+2, len(edges)):
            if i == 0 and j == len(edges)-1:
                continue
            c, d = edges[j]
            if any(max(a[k], b[k]) < min(c[k], d[k]) or max(c[k], d[k]) < min(a[k], b[k])
                   for k in (0, 1)):
                continue
            if turn(a, b, c)*turn(a, b, d) <= 0 and turn(c, d, a)*turn(c, d, b) <= 0:
                return False
    return sum(a[0]*b[1]-a[1]*b[0] for a, b in edges) != 0


def way_geometry(db, identity):
    if type(identity) is not int or not 0 < identity < 2**63:
        raise ValueError("Invalid way id")
    row = db.execute("SELECT tags,nodes,status,point_count FROM ways WHERE id=?", (identity,)).fetchone()
    if row is None:
        return None
    tags, raw, status, count = row
    result = {"way_id": identity, "status": status, "tags": json.loads(tags),
              "navigation_allowed": False, "public_release_approved": False, "geometry": None}
    if status not in {"line", "area_review"}:
        return result
    if not 2 <= count <= 100_000 or len(raw) != count * NODE.size:
        raise ValueError("Invalid indexed point count")
    ids, coords = [], []
    for ref, x, y in NODE.iter_unpack(raw):
        ids.append(ref)
        coords.append([x/SCALE, y/SCALE])
    if status == "area_review":
        if count <= 512 and _simple_ring(list(NODE.iter_unpack(raw))):
            result.update(status="polygon", node_ids=ids,
                          geometry={"type": "Polygon", "coordinates": [coords]},
                          safety_verified=False, trailhead_verified=False)
        return result
    geometry = {"type": "LineString", "coordinates": coords}
    result.update(node_ids=ids, geometry=geometry, **inspect_geometry(geometry))
    return result


def _audit_sample(db, path):
    """Independently resolve a bounded sample via separate way and node passes."""
    import osmium
    ids = {row[0] for row in db.execute(
        "SELECT id FROM ways WHERE status='line' ORDER BY id LIMIT 32"
    )}
    if not ids:
        raise ValueError("No line sample available")
    refs = {}
    for way in osmium.FileProcessor(path, osmium.osm.WAY).with_filter(osmium.filter.IdFilter(ids)):
        refs[way.id] = [node.ref for node in way.nodes]
    if refs.keys() != ids:
        raise ValueError("Indexed way absent from source")
    wanted = {ref for sequence in refs.values() for ref in sequence}
    coords = {}
    for node in osmium.FileProcessor(path, osmium.osm.NODE).with_filter(osmium.filter.IdFilter(wanted)):
        coords[node.id] = [node.lon, node.lat]
    for identity, sequence in refs.items():
        way = way_geometry(db, identity)
        if (sequence != way["node_ids"] or [coords[n] for n in sequence] != way["geometry"]["coordinates"]
                or way["navigation_allowed"] or way["public_release_approved"]):
            raise ValueError("Source parity check failed")
    return len(ids)


@contextmanager
def reconstruction_guard(root):
    """One local reconstruction per data root. Limit the entire CLI address space."""
    with acquisition_lock(root):
        initial = shutil.disk_usage(root).free
        def admit(pending=0):
            free = shutil.disk_usage(root).free
            if (pending < 0 or free - pending < RESERVE + 32 * 1024**2
                    or max(0, initial - free) + pending > ALLOCATION):
                raise RuntimeError("Insufficient space for bounded reconstruction")

        admit()
        limits = resource.getrlimit(resource.RLIMIT_AS)
        soft = limits[0]
        if soft == resource.RLIM_INFINITY or soft > MEMORY:
            resource.setrlimit(resource.RLIMIT_AS, (MEMORY, limits[1]))
        try:
            yield admit
        finally:
            resource.setrlimit(resource.RLIMIT_AS, limits)


def reconcile_inventory(db, historical, reviews):
    """Compare every staged way identity in order, and account for every non-way."""
    import osmium
    historical = safe_file(historical)
    if historical.resolve() != historical.absolute():
        raise ValueError("Invalid history path")
    checksum = digest(historical)
    ids = iter(db.execute("SELECT id FROM ways ORDER BY id"))
    other = {}
    seen = set()
    ways = 0
    tags = osmium.filter.TagFilter(*(tuple(t.split("=")) for t in ALLOWED))
    for obj in osmium.FileProcessor(historical).with_filter(tags):
        if obj.is_way():
            if next(ids, None) != (obj.id,):
                raise ValueError("Staged and indexed way identities differ")
            ways += 1
            continue
        key = f"{obj.type_str()}{obj.id}"
        if key in other or len(other) >= 100_000:
            raise ValueError("Duplicate or excessive non-way inventory")
        if obj.is_node():
            other[key] = "point"
        elif obj.id in reviews:
            if tuple((m.type, m.ref, m.role) for m in obj.members) != reviews[obj.id]["members"]:
                raise ValueError("Historical route membership changed")
            seen.add(obj.id)
            other[key] = "route_relation"
        else:
            other[key] = "other_relation"
    if next(ids, None) is not None or seen != reviews.keys() or digest(historical) != checksum:
        raise ValueError("Historical inventory mismatch")
    return {"historical_sha256": checksum, "matched_ways": ways, "non_ways": other}


def index_extracts(root, *, check=False, review=None):
    if review is not None and not check:
        raise ValueError("Review requires read-only verification")
    reports = {}
    with reconstruction_guard(root) as admit:
        _process_extracts(root, check, admit, reports if review else None)
        if review:
            directory = private_directory(review)
            report = directory / "trail-review-v1.json"
            if report.exists():
                raise FileExistsError("Use a new private review directory")
            data = json.dumps({"version": 1, "sources": reports}, separators=(",", ":"))
            size = len(data.encode())
            if size > 32*1024**2 or shutil.disk_usage(directory).free < RESERVE + size + 1024**2:
                raise RuntimeError("Review budget exceeded")
            admit(size)
            atomic_private_write(report, data)


def _process_extracts(root, check, admit, reports):
    """Use only the acquisition manifests beside the original private extracts."""
    manifests = private_directory(root / "manifests")
    raw = private_directory(root / "raw")
    output = private_directory(root / "processed")
    sources = sorted(raw.glob("*.osm.pbf"), key=lambda p: p.stat().st_size)
    if not sources:
        raise ValueError("No local extracts")
    for path in sources:
        manifest = safe_file(manifests / (path.name.removesuffix(".osm.pbf") + ".json"))
        info = json.loads(manifest.read_text())
        if (info["file"] != path.name or info["bytes"] != path.stat().st_size
                or info["source"] != "OpenStreetMap" or info["provider_checksum_matched"] is not True):
            raise ValueError("Invalid acquisition manifest")
        admit()
        if check:
            safe_file(path)
            if digest(path) != info["sha256"]:
                raise ValueError("Unexpected source digest")
            target = output / f"trail-v1-{info['sha256']}.sqlite3"
        else:
            if not (output / f"trail-v1-{info['sha256']}.sqlite3").exists():
                admit(MAX_BYTES + 128 * 1024**2)
            target = build(path, info["sha256"], output)
        with closing(_open(target)) as db:
            if check:
                _check(db, info["sha256"])
                sampled = _audit_sample(db, path)
                states = Counter()
                rows = {}
                for row in route_observations(path, info["sha256"]):
                    states[row["state"]] += 1
                    if reports is not None:
                        rows[row["relation_id"]] = dict(row["review"], members=row["members"])
                if reports is not None:
                    region = info["region"]
                    if region not in ("iq", "ir", "tr", "sy") or region in reports:
                        raise ValueError("Unexpected or duplicate source")
                    history = root / "staging" / "trails-V198C3F-20261211-221923" / (region + ".osm.pbf")
                    evidence = reconcile_inventory(db, history, rows)
                    reports[region] = dict(evidence, relations=rows, source_sha256=info["sha256"])
                    print(region, "non-ways", dict(Counter(evidence["non_ways"].values())))
                print(info["region"], "exact samples", sampled, "relations", dict(states), flush=True)
            stats = db.execute("SELECT count(*),sum(point_count) FROM ways").fetchone()
            indexed = db.execute("SELECT count(*) FROM bounds").fetchone()[0]
            print(info["region"], "ways", stats[0], "references", stats[1],
                  "indexed", indexed, "bytes", target.stat().st_size, "sha256", digest(target),
                  flush=True)


def connectivity(db, bounds, *, max_ways=200, max_points=50_000):
    """Measure mapped connectivity in a small search window without offering directions."""
    if type(max_points) is not int or not 2 <= max_points <= 100_000:
        raise ValueError("Invalid point budget")
    ids, cursor = candidates(db, *bounds, limit=max_ways)
    owners = {}
    locations = {}
    parents = {}

    def root(key):
        while parents[key] != key:
            parents[key] = parents[parents[key]]
            key = parents[key]
        return key

    total = 0
    for identity in ids:
        way = way_geometry(db, identity)
        if way is None or way["status"] != "line":
            raise ValueError("Inconsistent trail bounds")
        if total + way["points"] > max_points:
            cursor = identity - 1
            break
        total += way["points"]
        parents[identity] = identity
        for ref, coords in zip(way["node_ids"], way["geometry"]["coordinates"], strict=True):
            if locations.setdefault(ref, coords) != coords:
                raise ValueError("Source node coordinate conflict")
            owner = owners.setdefault(ref, identity)
            parents[root(identity)] = root(owner)

    return {
        "way_count": len(parents), "node_count": len(owners),
        "components": len({root(identity) for identity in parents}),
        "complete_window": cursor is None,
        "navigation_allowed": False, "access_verified": False, "safety_verified": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Audit existing indexes without building")
    parser.add_argument("--review", type=Path, help="Private output directory for the V19.8C3F snapshot")
    args = parser.parse_args()
    index_extracts(Path.home() / "KURDWAY/geodata", check=args.check, review=args.review)
