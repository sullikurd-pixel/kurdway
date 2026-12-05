#!/usr/bin/env python3
"""Kjør releasekontroller og HTTP-funksjonstester i KurdWay Codespace."""

import argparse
import http.client
import os
from pathlib import Path
import subprocess
import tempfile


def check_http(port, path, expected_status, expected_type=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        media_type = response.getheader("Content-Type", "").split(";", 1)[0]
        has_body = bool(response.read(1))
        passed = response.status == expected_status and (
            expected_type is None or (media_type == expected_type and has_body)
        )
        print(f"{'PASS' if passed else 'FAIL'} {path} HTTP {response.status} {media_type}")
        return passed
    except (OSError, http.client.HTTPException) as error:
        print(f"FAIL {path}: {error}")
        return False
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--port", type=int, default=8782)
    parser.add_argument("--ny-gren", help="Opprett en lokal arbeidsgren etter beståtte tester.")
    args = parser.parse_args()
    repo = args.repo.resolve()
    python = repo / ".venv/bin/python"
    if not (repo / "release_ops.py").is_file() or not python.is_file():
        parser.error("Kjør fra KurdWay-mappen i Codespaces med prosjektets .venv installert.")

    subprocess.run(["git", "status", "--short", "--branch"], cwd=repo, check=True)
    subprocess.run(["git", "log", "-1", "--oneline"], cwd=repo, check=True)
    with tempfile.TemporaryDirectory(prefix="kurdway-qa-") as home:
        release = subprocess.run(
            [str(python), "release_ops.py", "check"],
            cwd=repo,
            env={**os.environ, "HOME": home},
            check=False,
        )

    checks = [
        ("/", 200, "text/html"),
        ("/api/health", 200, "application/json"),
        ("/maps", 200, "text/html"),
        ("/brand-logo", 200, "image/jpeg"),
        ("/offline-routes", 200, "text/html"),
        ("/media-studio", 200, "text/html"),
        ("/admin", 403, None),
        ("/account", 403, None),
    ]
    checks.extend((f"/outdoor-photo/{region}", 200, "image/jpeg")
                  for region in ("iq", "ir", "sy", "tr"))
    results = [check_http(args.port, *check) for check in checks]
    print(f"HTTP-funksjonstester: {sum(results)}/{len(results)} besto.")
    if release.returncode or not all(results):
        return 1

    if args.ny_gren:
        changes = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=repo, text=True
        ).strip()
        if changes:
            print("Arbeidsgrenen ble ikke opprettet fordi prosjektet har lokale endringer.")
            return 1
        return subprocess.run(
            ["git", "switch", "-c", args.ny_gren], cwd=repo, check=False
        ).returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
