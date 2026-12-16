"""KurdWay development quality checks."""

import argparse
import hashlib
import os
import shutil
import signal
import tempfile
import time
import re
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

        execute(command, timeout)
        record(name, True)

    except Exception as exc:

        record(name, False, type(exc).__name__)


MIB = 1024**2


def check_budget(free, available, growth):
    # Leave headroom for writes between samples and for the final summary.
    if min(free) < 2304*MIB or available < 1024*MIB or growth >= 480*MIB:
        raise RuntimeError("Resource guard stopped QA")


class Budget:
    def __init__(self):
        self.volumes = {path.stat().st_dev: path for path in (Path(tempfile.gettempdir()), ROOT)}
        self.initial = self.space()
        self.minimum = min(self.initial)
        self.peak = 0
        self.sample()

    def space(self):
        return [shutil.disk_usage(path).free for path in self.volumes.values()]

    def sample(self):
        available = int(Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0])*1024
        free = self.space()
        self.minimum = min(self.minimum, *free)
        growth = sum(max(0, start-now) for start, now in zip(self.initial, free))
        self.peak = max(self.peak, growth)
        check_budget(free, available, growth)


def execute(command, timeout, budget=None, data=None):
    """Run one fixed argument vector. Keep local QA output private and bounded."""
    if budget:
        budget.sample()
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as source:
        if data:
            source.write(data)
            source.seek(0)
        deadline = time.monotonic() + timeout
        with subprocess.Popen(command, cwd=ROOT, start_new_session=True,
                              stdin=source, stdout=output if budget else None,
                              stderr=subprocess.STDOUT if budget else None) as proc:
            try:
                while proc.poll() is None:
                    if budget:
                        budget.sample()
                    if time.monotonic() >= deadline or output.tell() > 8*MIB:
                        raise RuntimeError("QA time or output budget")
                    try:
                        proc.wait(timeout=0.25)
                    except subprocess.TimeoutExpired:
                        continue
            except BaseException:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGKILL)
                raise
        if budget:
            budget.sample()
        if proc.returncode or output.tell() > 8*MIB:
            raise RuntimeError("QA command failed")
        output.seek(0)
        return output.read()


def snapshot(run):
    if run(["git", "branch", "--show-current"]).strip() != b"feature/v54-hiking-ui":
        raise RuntimeError("Wrong branch")
    head = run(["git", "rev-parse", "HEAD"]).decode().strip()
    run(["git", "diff", "--check"])
    run(["git", "diff", "--cached", "--check"])
    status = run(["git", "status", "--porcelain=v1", "--no-renames", "-zuall"])
    files = [os.fsdecode(row[3:]) for row in status.split(b"\0") if row]
    digest = hashlib.sha256(status)
    digest.update(run(["git", "ls-files", "-s"]))
    for name in files:
        path = ROOT / name
        if not path.exists() and not path.is_symlink():
            continue
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 8*MIB:
            raise RuntimeError("Review non-source change separately")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return head, files, digest.hexdigest()


def local_checks(full, brouter):
    import fcntl
    os.umask(0o077)
    os.environ.update(PYTHONDONTWRITEBYTECODE="1", PYTEST_ADDOPTS="-p no:cacheprovider",
                      KURDWAY_BROUTER_ENABLED="0", KURDWAY_VALHALLA_ENABLED="0")
    budget = Budget()
    folder = ROOT / "quality-reports"
    if folder.is_symlink():
        raise RuntimeError("Unsafe report directory")
    folder.mkdir(mode=0o700, exist_ok=True)
    lock = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    report = {"passed": False, "full": full, "production_approved": False,
              "checked_at": datetime.now(timezone.utc).isoformat(), "completed": []}

    def run(command, data=None):
        return execute(command, 420, budget, data)

    def step(name, command, data=None):
        report["current"] = name
        print(name, flush=True)
        result = run(command, data)
        report["completed"].append(name)
        return result

    try:
        initial = snapshot(run)
        head, files, fingerprint = initial
        report.update(head=head, changed_count=len(files), fingerprint=fingerprint)
        print(f"{head[:12]}  {len(files)} changes", flush=True)
        pytest = [sys.executable, "-m", "pytest", "-q"]
        if brouter:
            step("Pinned offline BRouter", pytest + ["security_tests/private_brouter_lab.py"])
        tests = ["test_api_v1.py", "test_brouter.py", "test_routing.py",
                 "test_preview_security.py", "test_mountain_trip_catalogue.py", "test_fortress_policy.py"]
        if any(f.endswith((".js", ".cjs", ".mjs", ".html")) for f in files) or full:
            js = sorted(p.name for ext in ("mjs", "cjs") for p in ROOT.glob("test-*."+ext))
            data = step("JavaScript", ["node", "--test", "--test-concurrency=1", "--test-reporter=tap", *js])
            report["javascript"] = int(re.search(rb"^# pass (\d+)", data, re.M)[1])
        selection = [] if full else tests
        data = step("Python including synthetic WAL restore and integrity", pytest + ["-s", *selection])
        report["python"] = int(re.findall(rb"(\d+) passed", data)[-1])
        report["subtests"] = int((re.findall(rb"(\d+) subtests passed", data) or [0])[-1])
        report["median_p95_ms"] = {
            k: [float(a), float(b)] for k, a, b in
            re.findall(r"^KW_TIMING (session|plan) ([\d.]+) ([\d.]+)$", data.decode(errors="replace"), re.M)}
        if set(report["median_p95_ms"]) != {"session", "plan"}:
            raise RuntimeError("Missing API timings")
        if full:
            if report["python"] < 2755 or report["javascript"] < 116 or report["subtests"] < 6:
                raise RuntimeError("Regression baseline missing")
            step("Quality Gate", [sys.executable, str(Path(__file__).resolve())])
        tools = Path.home() / "KURDWAY/security-tools"
        targets = ("server.py routing.py routing_channel.py routing_runtime.py KURDWAY_ROUTING_BUILD.py platform_preview.py api_access.py routing_preview.py backup.py "
                   "elevation_profile.py passkey_challenge.py passkey_storage.py passkey_identity.py "
                   "passkey_vault.py passkey_sessions.py passkey_service.py registration_authorization.py "
                   "shared_challenge.py account_security_epoch.py member_registration_guard.py intelligence "
                   "governance security_tests/offline_routes_lab.py security_tests/private_brouter_lab.py").split()
        targets += sorted(p.name for pattern in ("atlas_*.py", "mountain_trip*.py") for p in ROOT.glob(pattern))
        scan = step("Bandit", [str(tools/"venv/bin/bandit"), "-qr", *targets, "--exit-zero", "-f", "json"])
        analysis = json.loads(scan)
        report["bandit"] = {level: analysis["metrics"]["_totals"]["SEVERITY."+level]
                            for level in ("HIGH", "MEDIUM", "LOW")}
        if (analysis["errors"] or report["bandit"]["HIGH"] or report["bandit"]["MEDIUM"]
                or any(i["issue_severity"] != "LOW" for i in analysis["results"])):
            raise RuntimeError("Security review required")
        leaks = str(tools/"bin/gitleaks")
        if full:
            step("Gitleaks history", [leaks, "git", ".", "--log-opts=--all", "--redact=100"])
        report["current"] = "Gitleaks working files"
        for name in files:
            path = ROOT / name
            if path.is_symlink():
                raise RuntimeError("Unexpected symlink")
            if path.is_file():
                run([leaks, "stdin", "--redact=100"], path.read_bytes())
        report["completed"].append(report["current"])
        if run(["git", "diff", "--cached", "--name-only"]):
            step("Gitleaks index", [leaks, "git", "--staged", "--redact=100"])
        if snapshot(run) != initial:
            raise RuntimeError("Tree changed during QA")
        report.pop("current", None)
        report["passed"] = True
    finally:
        report.update(minimum_free=budget.minimum, peak_disk_growth=budget.peak)
        with tempfile.NamedTemporaryFile(mode="w", dir=folder, delete=False) as out:
            json.dump(report, out, indent=2)
        os.replace(out.name, folder/"local-qa.json")
        os.close(lock)
        print("Local QA", "PASS" if report["passed"] else "FAILED", folder/"local-qa.json")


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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", help="Guarded local API, integrity and security checks")
    parser.add_argument("--full", action="store_true", help="Run the full local regression and history scan")
    parser.add_argument("--brouter", action="store_true", help="Include cached isolated Docker engine lab")
    args = parser.parse_args()
    if args.local or args.full or args.brouter:
        local_checks(args.full, args.brouter)
    else:
        main()
