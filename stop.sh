#!/data/data/com.termux/files/usr/bin/bash
pkill -f "uvicorn anwar_app:app" 2>/dev/null || true
echo "تم إرسال أمر إيقاف خادم ANWAR TAYR."
