#!/bin/sh
# togomcp-primer-ja.html から PDF を作る（Chrome のヘッドレス印刷）。
# 原本は HTML。PDF を手で直さないこと。
set -e
cd "$(dirname "$0")"
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
"$CHROME" --headless --disable-gpu --no-pdf-header-footer \
  --print-to-pdf="$PWD/togomcp-primer-ja.pdf" "file://$PWD/togomcp-primer-ja.html" 2>/dev/null
echo "→ $PWD/togomcp-primer-ja.pdf"
