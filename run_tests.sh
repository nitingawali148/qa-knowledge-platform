#!/usr/bin/env bash
# Convenience runner. Usage:
#   ./run_tests.sh          unit tests + DeepEval suites (needs a judge key in .env)
#   ./run_tests.sh unit     offline unit tests only
set -euo pipefail
cd "$(dirname "$0")"
PY=python
[ -x venv/bin/python ] && PY=venv/bin/python
[ -x venv/Scripts/python.exe ] && PY=venv/Scripts/python.exe
if [ "${1:-}" = "unit" ]; then
  exec "$PY" -m pytest backend/tests/test_unit.py -q
fi
exec "$PY" -m pytest backend/tests/test_unit.py tests -v -s
