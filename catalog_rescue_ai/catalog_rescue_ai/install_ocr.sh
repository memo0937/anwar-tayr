#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

pkg update -y
pkg install -y tesseract poppler curl
mkdir -p "$PREFIX/share/tessdata"

if [ ! -s "$PREFIX/share/tessdata/ara.traineddata" ]; then
  echo "تنزيل بيانات OCR العربية من مستودع Tesseract الرسمي..."
  curl -fL --retry 3 \
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/ara.traineddata" \
    -o "$PREFIX/share/tessdata/ara.traineddata.tmp"
  mv "$PREFIX/share/tessdata/ara.traineddata.tmp" "$PREFIX/share/tessdata/ara.traineddata"
fi

if [ ! -s "$PREFIX/share/tessdata/eng.traineddata" ]; then
  echo "بيانات الإنجليزية غير موجودة؛ تنزيلها من مستودع Tesseract الرسمي..."
  curl -fL --retry 3 \
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/eng.traineddata" \
    -o "$PREFIX/share/tessdata/eng.traineddata.tmp"
  mv "$PREFIX/share/tessdata/eng.traineddata.tmp" "$PREFIX/share/tessdata/eng.traineddata"
fi

echo
echo "لغات OCR المثبتة:"
tesseract --list-langs

echo
echo "اكتمل تثبيت OCR الاختياري. شغّل المشروع من جديد: bash run.sh"
