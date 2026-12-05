# claude-reels

Bộ skill Claude Code để **nghiên cứu thị trường → làm nội dung → xuất infographic và video dọc**.

| Skill | Việc |
|---|---|
| `edit-reels` | Dựng Reels/TikTok POV có lồng tiếng tiếng Việt (chi tiết bên dưới) |
| `infographic` | Xuất infographic PNG / PDF carousel / MP4 từ nội dung **đã duyệt**, tiếng Việt chuẩn dấu ([SKILL.md](.claude/skills/infographic/SKILL.md)) |
| 16 skill marketing | Nghiên cứu khách hàng, đối thủ, kế hoạch, nội dung… từ [coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills) ([danh sách](.claude/skills/MARKETING-SKILLS.md)) |

Ví dụ:

> Nghiên cứu khách hàng của quán cà phê nhỏ ở Hà Nội qua bình luận TikTok và Google Maps.

Sau khi bạn duyệt kết quả:

> Làm carousel 4 trang từ bản nghiên cứu này, theme warm.

Quy trình đầy đủ xem [CLAUDE.md](CLAUDE.md). Xuất infographic cần Node 18+ và Playwright (`npm i -g playwright && npx playwright install chromium`).

## edit-reels

Skill để dựng **video dọc 9:16 (Reels / TikTok / Shorts) không lộ mặt** từ cảnh quay POV, có lồng tiếng tiếng Việt.

## Làm được gì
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
