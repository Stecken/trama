#!/usr/bin/env bash
set -eu

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

sg docker -c 'docker compose run --rm eda bash scripts/reproduce_testcpu.sh'
