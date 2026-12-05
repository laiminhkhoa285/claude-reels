# claude-reels

Bộ skill Claude Code làm video ngắn tiếng Việt:

- **edit-reels**: dựng **video dọc 9:16 (Reels / TikTok / Shorts) không lộ mặt** từ cảnh quay POV, có lồng tiếng tiếng Việt.
- **explain-video**: đọc bài báo/văn bản, viết tóm tắt và dựng video diễn giải (xem cuối trang).

## edit-reels: làm được gì
- Viết kịch bản kiểu POV, câu mở đầu thu hút.
- **Giọng đọc AI tiếng Việt** miễn phí (giọng nữ HoaiMy và giọng nam NamMinh), hoặc dùng **file tự thu âm**.
- Tự chia cảnh theo lời đọc và ghép clip POV, crop 1080×1920, zoom chậm, chỉnh màu.
- **Phụ đề tiếng Việt** đúng chính tả, chữ đang đọc được tô màu.
- Nhạc nền tự nhỏ đi khi có giọng đọc, âm lượng chuẩn -14 LUFS.

## Cách dùng
Mở repo này trong Claude Code, rồi nói ví dụ:

> Làm reel từ các clip trong projects/pho-co, giọng nữ, kịch bản về buổi sáng ở phố cổ Hà Nội.

Claude sẽ dùng skill ở `.claude/skills/edit-reels/`. Chi tiết xem [SKILL.md](.claude/skills/edit-reels/SKILL.md).

Chạy tay:
```bash
R=.claude/skills/edit-reels/scripts/reel.py
bash .claude/skills/edit-reels/scripts/setup.sh
python3 $R voice projects/X/script.txt -o projects/X/voice.mp3 --voice nu
python3 $R plan  --voice projects/X/voice.mp3 --words projects/X/voice.words.json --clips projects/X/clips -o projects/X/plan.json
python3 $R build --voice projects/X/voice.mp3 --words projects/X/voice.words.json --clips projects/X/clips \
  --plan projects/X/plan.json --music projects/X/music.mp3 -o projects/X/output/reel.mp4
```

## Yêu cầu
ffmpeg và Python 3.10 trở lên, cùng hai thư viện `edge-tts` và `faster-whisper` (script `setup.sh` sẽ cài).
Mạng cần vào được `speech.platform.bing.com`; với file tự thu thì cần thêm `huggingface.co` và `us.aws.cdn.hf.co`.

## explain-video: bài báo thành video diễn giải

Đưa link bài báo, file PDF/DOCX hoặc dán văn bản, rồi nói ví dụ:

> Tóm tắt bài này và làm video diễn giải 1 phút, khung dọc, giọng nam: https://...

Claude sẽ đọc bài, viết `summary.md`, lên `storyboard.json` (từng cảnh: chữ trên màn hình + lời đọc), cho xem thử ảnh các cảnh, rồi dựng video có giọng đọc AI, chữ hiện dần theo lời, phụ đề, thanh tiến độ. Không cần cảnh quay. Ra cả 9:16 (TikTok/Reels) và 16:9 (YouTube), kèm file phụ đề `.srt`.

Chạy tay (ví dụ có sẵn trong `projects/vi-du-giac-ngu/`):
```bash
X=.claude/skills/explain-video/scripts/explain.py
bash .claude/skills/explain-video/scripts/setup.sh
python3 $X fetch https://... -o projects/Y/source.md     # hoặc file .pdf/.docx/.txt
python3 $X check  projects/Y/storyboard.json
python3 $X slides projects/Y/storyboard.json             # xem thử hình các cảnh
python3 $X build  projects/Y/storyboard.json --preview   # -> projects/Y/output/video.mp4
```
Chi tiết xem [SKILL.md](.claude/skills/explain-video/SKILL.md). Cần ffmpeg (có libass), Python 3.10+, `edge-tts`, `pillow`; mạng vào được `speech.platform.bing.com`.
