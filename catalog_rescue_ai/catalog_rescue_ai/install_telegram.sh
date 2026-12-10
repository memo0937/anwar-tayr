#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
PYTHON="$PWD/.venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  echo "شغّل bash install.sh أولاً."
  exit 1
fi
"$PYTHON" -m pip install -r requirements-telegram.txt
"$PYTHON" -c 'import telegram; print("Telegram library installed:", telegram.__version__)'
