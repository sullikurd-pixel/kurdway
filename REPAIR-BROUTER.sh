#!/usr/bin/env bash
# Readiness only. Recovery belongs to the bounded supervisor.
set -eu
cd "$(dirname "$0")"
exec .venv/bin/python KURDWAY_ROUTING_BUILD.py status
