"""KurdWay geographic coverage statistics."""

REGIONS = {
    "iq": "Basur",
    "ir": "Rojhilat",
    "tr": "Bakur",
    "sy": "Rojava"
}


def coverage_summary(db):
    regions = {
        code: {
            "name": name,
            "mountains": 0,
            "settlements": 0,
            "other_objects": 0,
            "total": 0,
            "categories": {}
        }
        for code, name in REGIONS.items()
    }

    queries = (
        (
            "mountains",
            "SELECT region, COUNT(*) "
            "FROM geographic_peaks GROUP BY region"
        ),
        (
            "settlements",
            "SELECT region, COUNT(*) "
            "FROM geographic_places GROUP BY region"
        ),
        (
            "other_objects",
            "SELECT region, COUNT(*) "
            "FROM public_geo_expansion GROUP BY region"
        )
    )

    for field, sql in queries:
        for region, count in db.execute(sql):
            if region in regions:
                regions[region][field] = count

    for region, category, count in db.execute("""
        SELECT region, category, COUNT(*)
        FROM public_geo_expansion
        GROUP BY region, category
    """):
        if region in regions:
            regions[region]["categories"][category] = count

    for data in regions.values():
        data["total"] = (
            data["mountains"]
            + data["settlements"]
            + data["other_objects"]
        )

    return {
        "version": "atlas-coverage-v1",
        "regions": regions,
        "total_records": sum(
            r["total"] for r in regions.values()
        ),
        "source": "OpenStreetMap",
        "attribution": "OpenStreetMap contributors (ODbL)",
        "coverage_complete": False,
        "offline_basemap": False,
        "verified_routes": False,
        "navigation_verified": False
    }
