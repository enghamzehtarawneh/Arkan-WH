#!/bin/sh
# Warehouse Management System launcher (macOS / Linux)
cd "$(dirname "$0")" || exit 1
if command -v python3 >/dev/null 2>&1; then
  exec python3 server.py "$@"
fi
echo "Python 3.8+ is required: https://www.python.org/downloads/"
exit 1
