#!/usr/bin/env bash
# User-local installation; does not install dependencies or require sudo.
set -euo pipefail
command -v python3 >/dev/null || { echo 'Install Python 3.8+ first.' >&2; exit 1; }
python3 -c 'import sys; sys.exit(sys.version_info < (3,8))' || { echo 'Python 3.8+ is required.' >&2; exit 1; }
exec python3 "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)/manage.py" install "$@"
