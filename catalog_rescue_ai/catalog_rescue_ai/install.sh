#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
cd "$(dirname "$0")"

pkg update -y
pkg install -y python python-pillow

# Inherit Termux's native Pillow package; install pure-Python app dependencies in a venv.
python -m venv --system-site-packages .venv
.venv/bin/python -m pip install -r requirements.txt

mkdir -p data/inbox data/output data/reports

echo
echo "تم التثبيت. شغّل الاختبارات: .venv/bin/python -m unittest discover -s tests -v"
echo "ثم شغّل اللوحة: bash run.sh"
