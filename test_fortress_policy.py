"""Regression tests for KurdWay Fortress policy."""

import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parent

POLICY = json.loads(
    (ROOT / "governance/fortress_policy.json").read_text()
)


def test_founder():
    assert POLICY["founder"] == "Sulli Kurd"


def test_production_not_approved():
    assert POLICY["production_approved"] is False


def test_founder_approval():
    assert POLICY["release_requirements"][
        "founder_approval_required"
    ] is True


@pytest.mark.parametrize("key", [
    "automatic_production_deployment",
    "force_push_allowed",
    "branch_deletion_allowed",
    "unreviewed_security_findings_allowed"
])
def test_release_restrictions(key):
    assert POLICY["release_requirements"][key] is False


@pytest.mark.parametrize("key", [
    "protected_production_branch",
    "pull_request_required"
])
def test_required_protection(key):
    assert POLICY["release_requirements"][key] is True


@pytest.mark.parametrize("key", [
    "sell_personal_data",
    "sponsor_access_to_private_data"
])
def test_member_data_protection(key):
    assert POLICY["security_requirements"][key] is False


@pytest.mark.parametrize("key", [
    "modify_production_without_approval",
    "access_private_messages",
    "access_passwords",
    "access_private_gps_history",
    "change_own_permissions"
])
def test_robot_restrictions(key):
    assert POLICY["robot_permissions"][key] is False


def test_mandatory_quality_checks():

    assert set(
        POLICY["release_requirements"]["required_checks"]
    ) == {
        "KurdWay Development Quality",
        "KurdWay Security Gate"
    }


def test_high_risk_vulnerability_policy():

    release = POLICY["release_requirements"]

    assert release["critical_vulnerabilities_allowed"] == 0
    assert release["high_vulnerabilities_allowed"] == 0


def test_local_qa_reserve_and_growth():
    from governance.quality_gate import check_budget, MIB
    check_budget([2400*MIB, 2400*MIB], 1024*MIB, 479*MIB)
    for disk, memory, growth in ((2299, 2048, 0), (4096, 1023, 0), (4096, 4096, 480)):
        with pytest.raises(RuntimeError):
            check_budget([4096*MIB, disk*MIB], memory*MIB, growth*MIB)


def test_local_qa_rejects_subprocess_failure():
    import sys
    from governance.quality_gate import execute
    with pytest.raises(RuntimeError):
        execute([sys.executable, "-c", "raise SystemExit(1)"], 5)
