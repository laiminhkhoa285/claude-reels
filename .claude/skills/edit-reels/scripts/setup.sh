#!/usr/bin/env bash
# Cài các thứ skill edit-reels cần. Chạy lại nhiều lần vẫn an toàn.
set -euo pipefail
say() { printf '[edit-reels] %s\n' "$*"; }

if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then
  say "cài ffmpeg"
  if command -v apt-get >/dev/null; then
    SUDO=""; [ "$(id -u)" -ne 0 ] && command -v sudo >/dev/null && SUDO=sudo
    $SUDO apt-get update -y && $SUDO apt-get install -y ffmpeg
  elif command -v brew >/dev/null; then brew install ffmpeg
  else say "hãy tự cài ffmpeg (https://ffmpeg.org)"; exit 1; fi
fi

python3 -c "import edge_tts, faster_whisper, numpy" 2>/dev/null || {
  say "cài thư viện Python: edge-tts, faster-whisper"
  python3 -m pip install -q --disable-pip-version-check edge-tts faster-whisper numpy 2>/dev/null \
    || python3 -m pip install -q --disable-pip-version-check --break-system-packages edge-tts faster-whisper numpy
}

fc-list : family | grep -qi "Inter" || say "chưa có font Inter: phụ đề sẽ dùng font thay thế (có thể đặt --font / --fontsdir)"
say "sẵn sàng. ffmpeg: $(ffmpeg -version | head -1 | cut -d' ' -f3)"
