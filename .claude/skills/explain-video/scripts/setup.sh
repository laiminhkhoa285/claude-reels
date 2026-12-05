#!/usr/bin/env bash
# Cài các thứ skill explain-video cần. Chạy lại nhiều lần vẫn an toàn.
set -euo pipefail
say() { printf '[explain-video] %s\n' "$*"; }

if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then
  say "cài ffmpeg"
  if command -v apt-get >/dev/null; then
    SUDO=""; [ "$(id -u)" -ne 0 ] && command -v sudo >/dev/null && SUDO=sudo
    $SUDO apt-get update -y && $SUDO apt-get install -y ffmpeg
  elif command -v brew >/dev/null; then brew install ffmpeg
  else say "hãy tự cài ffmpeg (https://ffmpeg.org)"; exit 1; fi
fi
FILTERS="$(ffmpeg -hide_banner -filters 2>/dev/null || true)"
grep -q " ass " <<<"$FILTERS" || say "cảnh báo: ffmpeg không có bộ lọc 'ass' (libass): sẽ không vẽ được phụ đề, dùng --no-captions"

python3 -c "import edge_tts, PIL" 2>/dev/null || {
  say "cài thư viện Python: edge-tts, pillow"
  python3 -m pip install -q --disable-pip-version-check edge-tts pillow 2>/dev/null \
    || python3 -m pip install -q --disable-pip-version-check --break-system-packages edge-tts pillow
}
command -v pdftotext >/dev/null || say "(tuỳ chọn) chưa có pdftotext: đọc PDF sẽ cần 'pip install pypdf' hoặc gói poppler-utils"
say "sẵn sàng. ffmpeg: $(ffmpeg -version | head -1 | cut -d' ' -f3)"
