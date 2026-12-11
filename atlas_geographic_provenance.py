"""Private geographic provenance and identity lookup."""

from atlas_unified_registry import (
    encode_identity,
    COUNTRY_BITS,
    SOURCE_BITS
)

REGION_DISPLAY = {
    "ir": {
        "name": "Rojhelat",
        "subtitle": "Iranian Kurdistan"
    },
    "iq": {
        "name": "Başûr",
        "subtitle": "Iraqi Kurdistan"
    },
    "tr": {
        "name": "Bakur",
        "subtitle": "Turkish Kurdistan"
    },
    "sy": {
        "name": "Rojava",
        "subtitle": "Syrian Kurdistan"
    }
}


def region_display(country):

    if country not in REGION_DISPLAY:
        raise ValueError("Invalid region")

    return dict(REGION_DISPLAY[country])


def identity_provenance(db, identity):

    encoded = encode_identity(identity)

    row = db.execute("""
        SELECT country_mask,
               source_mask,
               observations
        FROM geographic_identity
        WHERE identity = ?
    """, (encoded,)).fetchone()

    if row is None:
        return None

    country_mask, source_mask, observations = row

    countries = [
        country
        for country, bit in COUNTRY_BITS.items()
        if country_mask & bit
    ]

    sources = [
        source
        for source, bit in SOURCE_BITS.items()
        if source_mask & bit
    ]

    return {
        "identity": identity,
        "source": "OpenStreetMap",
        "license": "ODbL-1.0",
        "attribution": "© OpenStreetMap contributors",
        "source_country_codes": countries,
        "source_groups": sources,
        "observation_count": observations,
        "cross_country": len(countries) > 1,
        "cross_source": len(sources) > 1,
        "source_country_group_pairs_verified": False,
        "geographic_content_verified": False,
        "region_assignment_verified": False,
        "navigation_verified": False,
        "public_release_approved": False
    }
