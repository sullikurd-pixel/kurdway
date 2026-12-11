"""Controlled geographic update planning.

No automatic production publication.
No deletion of existing geographic data.
"""

import re
import shutil

from atlas_data_sources import (
    SOURCES,
    MIN_FREE_BYTES,
    MAX_FILE_BYTES
)

CHECKSUM = re.compile(r"^[a-f0-9]{32}$")


def valid_checksum(value):

    return (
        isinstance(value, str)
        and CHECKSUM.fullmatch(value) is not None
    )


def plan_update(
    region,
    installed_checksum,
    available_checksum,
    available_bytes,
    free_bytes
):

    if region not in SOURCES:
        raise ValueError("Unknown region")

    if not valid_checksum(installed_checksum):
        raise ValueError("Invalid installed checksum")

    if not valid_checksum(available_checksum):
        raise ValueError("Invalid provider checksum")

    if (
        type(available_bytes) is not int
        or not 0 < available_bytes <= MAX_FILE_BYTES
    ):
        raise ValueError("Invalid source size")

    if type(free_bytes) is not int or free_bytes < 0:
        raise ValueError("Invalid free storage")

    changed = (
        installed_checksum != available_checksum
    )

    # Conservative reserve for source download
    # and subsequent staging preparation.
    required = available_bytes * 2 if changed else 0

    storage_ready = (
        free_bytes - required >= MIN_FREE_BYTES
    )

    if not changed:

        action = "unchanged"

    elif not storage_ready:

        action = "blocked_storage"

    else:

        action = "stage_update"

    return {
        "region": region,
        "installed_checksum": installed_checksum,
        "available_checksum": available_checksum,
        "available_bytes": available_bytes,
        "source_changed": changed,
        "estimated_required_bytes": required,
        "storage_ready": storage_ready,
        "action": action,
        "download_executed": False,
        "existing_data_preserved": True,
        "production_update_allowed": False,
        "founder_approval_required": True
    }


def check_storage(root):

    return shutil.disk_usage(root).free


def compare_inventory(previous, current):

    if not isinstance(previous, dict):
        raise ValueError("Invalid previous inventory")

    if not isinstance(current, dict):
        raise ValueError("Invalid current inventory")

    for data in (previous, current):

        for key, value in data.items():

            if (
                not isinstance(key, str)
                or type(value) is not int
                or value < 0
            ):
                raise ValueError("Invalid inventory count")

    changes = {}

    for category in sorted(
        set(previous) | set(current)
    ):

        before = previous.get(category, 0)
        after = current.get(category, 0)

        changes[category] = {
            "before": before,
            "after": after,
            "difference": after - before,
            "count_decreased": after < before
        }

    return {
        "categories": changes,
        "review_required": any(
            item["count_decreased"]
            for item in changes.values()
        ),
        "identity_comparison_required": True,
        "automatic_deletion_allowed": False,
        "public_release_approved": False
    }
