#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
PYTHON="$PWD/.venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  echo "شغّل bash install.sh أولاً."
  exit 1
fi
if ! "$PYTHON" -c 'import telegram' >/dev/null 2>&1; then
  echo "مكتبة Telegram غير مثبتة. شغّل bash install_telegram.sh أولاً."
  exit 1
fi

read -rsp "الصق رمز البوت من BotFather (لن يظهر أثناء الكتابة): " TELEGRAM_BOT_TOKEN
printf '\n'
if [ -z "$TELEGRAM_BOT_TOKEN" ]; then
  echo "لم يتم إدخال رمز. إلغاء التشغيل."
  exit 1
fi
read -rp "Telegram Admin ID (اتركه فارغاً لوضع الإعداد فقط): " BOT_ADMIN_IDS
export TELEGRAM_BOT_TOKEN BOT_ADMIN_IDS
exec "$PYTHON" -m catalog_rescue.telegram_bot
