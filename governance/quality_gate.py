"""KurdWay development quality checks."""

import json
import subprocess
import sys

from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "governance" / "constitution.json"

results = []


def record(name, passed, detail=""):

    results.append({
        "name": name,
        "passed": bool(passed),
        "detail": detail
    })

    print(
        "PASS" if passed else "FAIL",
        name,
        detail,
        flush=True
    )


def run_check(name, command, timeout=300):

    try:

        result = subprocess.run(
            command,
            cwd=ROOT,
            timeout=timeout,
            check=False
        )

        record(name, result.returncode == 0)

    except Exception as exc:

        record(name, False, type(exc).__name__)


def main():

    policy = json.loads(POLICY.read_text())

    record(
        "Founder identity",
        policy.get("founder") == "Sulli Kurd"
    )

    record(
        "Independent platform policy",
        policy["principles"]["independent_platform"] is True
    )

    record(
        "Founder approval policy",
        policy["automation"]["founder_approval_required"] is True
        and policy["automation"]["automatic_production_code_changes"] is False
    )

    record(
        "Long-term development policy",
        policy["planning_horizon_years"] >= 10
    )

    violations = []

    for path in (ROOT / "intelligence").rglob("*"):

        if not path.is_file():
            continue

        if path.suffix not in (".py", ".json"):
            continue

        text = path.read_text(
            encoding="utf-8",
            errors="replace"
        ).casefold()

        if any(term in text for term in (
            "atlas.kurd.sh",
            "atlas_connector",
            "kurdistan atlas"
        )):
            violations.append(str(path.relative_to(ROOT)))

    record(
        "Intelligence independence",
        not violations,
        ", ".join(violations)
    )

    run_check(
        "Git validation",
        ["git", "diff", "--check"]
    )

    run_check(
        "Python dependency compatibility",
        [sys.executable, "-m", "pip", "check"]
    )

    run_check(
        "Intelligence regression",
        [
            sys.executable,
            "-m", "unittest", "discover",
            "-s", "intelligence",
            "-p", "test_*.py"
        ]
    )

    run_check(
        "Navigation regression",
        [
            "node", "--test",
            "test-smart-navigation.cjs",
            "test-live-navigation.cjs",
            "test-navigation-eta.cjs",
            "test-elevation-navigation.cjs"
        ]
    )

    run_check(
        "Backend and admin regression",
        [
            sys.executable, "-m", "pytest", "-q",
            "test_elevation_profile.py",
            "test_brouter.py",
            "test_routing.py",
            "test_mountain_trip.py",
            "test_admin.py"
        ]
    )

    run_check(
        "Preview access security",
        [
            sys.executable, "-m", "pytest", "-q",
            "test_preview_security.py"
        ]
    )

    run_check(
        "Fortress policy regression",
        [
            sys.executable, "-m", "pytest", "-q",
            "test_fortress_policy.py"
        ]
    )

    run_check(
        "Passkey challenge security",
        [
            sys.executable, "-m", "pytest", "-q",
            "test_passkey_challenge.py"
        ]
    )

    run_check(
        "Passkey credential storage",
        [
            sys.executable, "-m", "pytest", "-q",
            "test_passkey_storage.py"
        ]
    )

    run_check(
        "Passkey identity bridge",
        [
            sys.executable, "-m", "pytest", "-q",
            "test_passkey_identity.py"
        ]
    )

    run_check(
        "Account-bound credential vault",
        [
            sys.executable, "-m", "pytest", "-q",
            "test_passkey_vault.py"
        ]
    )

    run_check(
        "Atomic passkey session security",
        [
            sys.executable, "-m", "pytest", "-q",
            "test_passkey_sessions.py"
        ]
    )

    run_check(
        "Integrated identity security",
        [
            sys.executable, "-m",
            "security_tests.integrated_identity_lab"
        ]
    )

    run_check(
        "Passkey registration authorization",
        [
            sys.executable, "-m", "pytest", "-q",
            "test_registration_authorization.py"
        ]
    )

    run_check(
        "Shared passkey challenge security",
        [
            sys.executable, "-m", "pytest", "-q",
            "test_shared_challenge.py"
        ]
    )

    run_check(
        "Atomic credential verification",
        [
            sys.executable, "-m", "pytest", "-q",
            "test_atomic_credential.py"
        ]
    )

    run_check(
        "Integrated account security and registration",
        [
            sys.executable, "-m", "pytest", "-q",
            "test_account_security_epoch.py",
            "test_integrated_epoch.py",
            "test_atomic_registration.py"
        ]
    )

    passed = all(r["passed"] for r in results)

    report = {
        "project": "KurdWay",
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "development_gate_passed": passed,
        "production_approved": False,
        "full_security_audit_completed": False,
        "checks": results
    }

    output = Path.home() / "KURDWAY" / "quality"

    output.mkdir(parents=True, exist_ok=True)

    temporary = output / "quality-report.tmp"

    temporary.write_text(
        json.dumps(report, indent=2)
    )

    temporary.replace(output / "quality-report.json")

    print("\n===== QUALITY GATE SUMMARY =====")

    print("CHECKS:", len(results))
    print("PASSED:", sum(r["passed"] for r in results))
    print("FAILED:", sum(not r["passed"] for r in results))

    print("PRODUCTION APPROVED: NO")

    print("REPORT:", output / "quality-report.json")

    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
