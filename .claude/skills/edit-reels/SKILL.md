---
name: edit-reels
description: Dựng video dọc 9:16 (Reels, TikTok, Shorts) không lộ mặt từ cảnh quay POV + lồng tiếng tiếng Việt. Dùng khi người dùng muốn làm/edit/dựng reel, tiktok, video dọc, video POV, video lồng tiếng, tạo giọng đọc AI tiếng Việt từ kịch bản, thêm phụ đề tự động, ghép clip theo lời đọc, thêm nhạc nền. Hỗ trợ cả giọng AI (edge-tts, miễn phí) và file tự thu âm (Whisper).
---

# edit-reels: Reels/TikTok POV có lồng tiếng

Mọi việc chạy qua một script: `scripts/reel.py` (Python + ffmpeg, chạy trên máy, không cần API key).
Đường dẫn script tính từ thư mục chứa file SKILL.md này; dưới đây gọi là `$R`:

```bash
R=<thư mục skill>/scripts/reel.py
```

## 0. Chuẩn bị (lần đầu mỗi phiên)

```bash
bash <thư mục skill>/scripts/setup.sh
```

Mạng cần cho phép: `speech.platform.bing.com` (giọng AI) và `huggingface.co`, `us.aws.cdn.hf.co` (mô hình Whisper, chỉ cần khi dùng file tự thu).
Nếu proxy chặn (HTTP 403), đề xuất thêm các host đó vào environment.

## 1. Thư mục dự án

Mỗi video là một thư mục trong `projects/` ở gốc repo:

```
projects/<ten-video>/
  script.txt      # kịch bản (mỗi câu 1 dòng là đẹp nhất)
  clips/          # các clip POV (mp4/mov…), đặt tên theo thứ tự muốn dùng: 01_xxx.mp4, 02_xxx.mp4
  music.mp3       # (tuỳ chọn) nhạc nền
  voice.m4a       # (tuỳ chọn) nếu người dùng tự thu âm
  output/         # video xuất ra
```

Video và nhạc thường nặng. Chúng **không được commit** (đã có trong .gitignore). Chỉ commit `script.txt` và `plan.json` nếu người dùng muốn.

## 2. Quy trình chuẩn

### Bước A. Kịch bản
Nếu người dùng chỉ đưa ý tưởng, viết kịch bản giúp họ theo phong cách POV/faceless:
- Câu đầu là **hook** trong 1–2 giây đầu (câu hỏi, điều bất ngờ, "POV: …").
- Câu ngắn, 6–14 chữ, văn nói tự nhiên, ngôi "mình/bạn".
- 20–45 giây tổng cộng (khoảng 60–130 chữ), kết bằng câu hỏi hoặc lời kêu gọi (follow, lưu lại, bình luận).
- Viết số và từ viết tắt theo cách đọc ("2 ly" → "hai ly", "km" → "ki lô mét") để giọng AI đọc đúng.
Cho người dùng duyệt kịch bản trước khi tạo giọng.

### Bước B. Giọng đọc
**Giọng AI (mặc định):**
Nếu `.claude/youtube/voice.md` có ghi giọng, tốc độ, cao độ của kênh thì dùng đúng các thông số đó.
```bash
python3 $R voice projects/X/script.txt -o projects/X/voice.mp3 --voice nu    # hoặc --voice nam
```
- `--voice nu` = vi-VN-HoaiMyNeural, `--voice nam` = vi-VN-NamMinhNeural.
- `--rate +8%` (mặc định) cho nhịp Reels. Dùng `+15%` nếu muốn nhanh hơn, `+0%` nếu muốn chậm, tình cảm.
- Tạo ra `voice.mp3` và `voice.words.json` (thời gian chính xác từng chữ, đúng chính tả kịch bản).

**Tự thu âm:**
```bash
python3 $R transcribe projects/X/voice.m4a --script projects/X/script.txt -o projects/X/voice.words.json
```
- Có `--script` thì phụ đề được sửa đúng chính tả theo kịch bản. Không có kịch bản thì bỏ `--script` và đọc lại bản nhận dạng in ra, sửa chữ sai trong words.json.
- Nên cắt bỏ khoảng lặng thừa ở đầu file thu âm trước.

### Bước C. Xem clip và lên kế hoạch cảnh
```bash
python3 $R inspect projects/X/clips --sheets projects/X/.sheets
python3 $R plan --voice projects/X/voice.mp3 --words projects/X/voice.words.json --clips projects/X/clips -o projects/X/plan.json
```
- `inspect` in thời lượng, hướng (dọc/ngang), HDR và tạo ảnh 6 khung mỗi clip. **Hãy mở các ảnh này (Read) để xem nội dung clip.**
- `plan` chia lời đọc thành các shot (mỗi shot tối đa ~3 giây lời đọc, ngắt ở dấu câu) và gán clip tạm theo thứ tự.
- **Sửa `plan.json` cho khớp nội dung:** với mỗi shot, chọn `clip` có hình minh hoạ đúng câu đó, và `start` (giây) là đoạn đẹp nhất trong clip (xem mốc giờ trên ảnh). Câu nói "phở" thì dùng cảnh phở, v.v. Hạn chế dùng lại cùng một đoạn clip.
- Giữ nguyên số shot và `duration`. Nếu muốn nhịp khác thì chạy lại `plan` với `--max-shot 2.2` (nhanh) hoặc `--max-shot 4` (chậm).

### Bước D. Dựng video
```bash
python3 $R build --voice projects/X/voice.mp3 --words projects/X/voice.words.json \
  --clips projects/X/clips --plan projects/X/plan.json \
  --music projects/X/music.mp3 --ambient 0.1 --preview -o projects/X/output/reel.mp4
```
Kết quả: MP4 1080×1920, 30fps, H.264 + AAC, âm lượng chuẩn -14 LUFS, sẵn để đăng TikTok/Reels.

Tuỳ chọn hay dùng:
| Tuỳ chọn | Ý nghĩa |
|---|---|
| `--music file` / `--music-volume 0.22` | nhạc nền, tự lặp, **tự nhỏ đi khi có giọng đọc**, fade cuối |
| `--ambient 0.1` | giữ tiếng gốc của clip (tiếng phố, gió…) rất nhỏ cho cảm giác POV thật |
| `--fit blur` | clip quay ngang: đặt giữa nền mờ thay vì cắt (mặc định `cover` cắt kín khung) |
| `--zoom 0.05` | zoom chậm mỗi cảnh (0 để tắt) |
| `--grade warm/cool/vivid` | chỉnh màu nhanh |
| `--upper` | phụ đề viết hoa |
| `--highlight "#FFE14D"` | màu chữ đang đọc; `--no-highlight` để tắt |
| `--font "Inter Black" --font-size 88` | font phụ đề (phải hỗ trợ tiếng Việt) |
| `--caption-y 620` | vị trí phụ đề tính từ đáy (né thanh nút của TikTok) |
| `--max-words 4` | số chữ tối đa mỗi dòng phụ đề |
| `--no-captions` | không phụ đề |
| `--preset veryfast` | xuất nhanh để xem thử; bản cuối dùng mặc định `medium` |
| `"titles"` trong `plan.json` | chữ lớn đè lên video (hook, mốc thời gian…), cùng định dạng với `montage`; chỉnh bằng `--title-size 180 --title-font …` |

### Bước E. Kiểm tra trước khi giao
1. Mở `output/reel.preview.jpg` (8 khung) để xem cảnh có hợp lời không, phụ đề có bị che không.
2. Trích vài khung ở các thời điểm có phụ đề, kiểm tra dấu tiếng Việt hiển thị đúng:
   `ffmpeg -ss 3 -i output/reel.mp4 -frames:v 1 -vf scale=540:-2 f.jpg` rồi Read ảnh.
3. Báo cho người dùng: thời lượng, số cảnh, đường dẫn file. Hỏi có muốn chỉnh gì (giọng, nhịp, clip từng câu, màu phụ đề) không.


## 2b. Video chỉ có nhạc (không giọng đọc): lệnh `montage`

Dùng cho vlog ngắn, cảnh đẹp, khoảnh khắc gia đình…

1. `inspect` clip và **xem ảnh** để tìm khoảnh khắc đẹp (ví dụ người quay lại nhìn máy, cười). Cần chính xác thì trích thêm khung dày hơn quanh mốc đó.
2. Nhạc: dùng nhạc người dùng đưa, hoặc tự tạo nhạc không bản quyền:
   ```bash
   python3 <skill>/scripts/gen_music.py -o projects/X/music.wav --seconds 15 --bpm 120 --seed 1   # --mood chill để êm hơn, đổi --seed để có giai điệu khác
   ```
3. Viết `projects/X/plan.json`. Ở 120 BPM mỗi phách là 0,5 s, nên cho thời lượng cảnh là bội của 0,5 để chuyển cảnh khớp nhịp. Tổng các `duration` bằng độ dài video:
   ```json
   {"shots": [{"clip": "01.mov", "start": 0.2, "duration": 3.0}, ...],
    "titles": [{"text": "Dòng 1|dòng 2 (màu nhấn)", "start": 0.3, "end": 2.9, "pos": "top"}]}
   ```
   `pos` nhận `top`, `center` hoặc `bottom`. Không dùng emoji trong chữ vì libass hiển thị emoji không đẹp.
4. Dựng:
   ```bash
   python3 $R montage --plan projects/X/plan.json --clips projects/X/clips --music projects/X/music.wav -o projects/X/output/video.mp4
   ```
   Tuỳ chọn: `--xfade 0.35` (chuyển cảnh mềm, 0 = cắt thẳng), `--transition fade|smoothleft|circleopen…`, `--grade warm|cool|vivid|none` (mặc định warm), `--ambient 0.1` (giữ chút tiếng gốc), `--title-font "Baloo 2"` (font tròn có kèm trong `assets/fonts`, hỗ trợ tiếng Việt), `--title-size 132`, `--title-accent "#FFD166"`.
5. Nên xuất thêm bản **không nhạc** (bỏ `--music`) để người dùng tự gắn nhạc thịnh hành ngay trong TikTok/Instagram.

## 2c. Làm YouTube Shorts: kết hợp các skill `/yt-*`

Repo có thêm 5 skill YouTube (`yt-plan`, `yt-script`, `yt-package`, `yt-seo`, `yt-shorts`), đã chỉnh cho Shorts tiếng Việt. Giọng văn kênh nằm ở `.claude/youtube/voice.md`. Quy trình một Short:

1. `/yt-plan` (tuỳ chọn): chọn chủ đề, danh sách cảnh cần quay.
2. `/yt-script`: 5 hook theo 21 công thức, tự chấm 5 tiêu chí, ghi `projects/X/script.txt`. Thay cho Bước A ở trên.
3. Skill này, Bước B–E: giọng, plan, dựng. File 1080×1920 đúng chuẩn Shorts (≤ 3 phút). Nên giữ `--caption-y` khoảng 620 để né nút bên phải và tiêu đề ở đáy của Shorts.
4. `/yt-package`: tiêu đề + chữ trên khung mở đầu (đưa vào `titles` của `plan.json` nếu muốn có chữ trên video) và chọn khung làm ảnh bìa.
5. `/yt-seo`: mô tả, hashtag, tag.
6. Ghi tất cả nội dung cần copy vào `projects/X/youtube.md` (tiêu đề, mô tả, tag, khung ảnh bìa). **Không tự đăng**: người dùng tự upload.

## 3. Lưu ý
- Clip iPhone HDR được tự chuyển sang SDR để màu không bị bạc.
- Clip ngắn hơn shot: tự làm chậm nhẹ (tới 0.72×) hoặc lặp lại.
- Nhạc nền: chỉ dùng nhạc người dùng có quyền dùng (thư viện nhạc miễn phí của TikTok/CapCut, YouTube Audio Library, Mixkit…). Không tự tải nhạc có bản quyền.
- Giọng AI của edge-tts là dịch vụ đọc của Microsoft Edge, miễn phí nhưng không có cam kết chính thức. Nếu nó lỗi, người dùng có thể tự thu âm và dùng `transcribe`.
- Lỗi thường gặp:
  - `Cannot connect to host speech.platform.bing.com` hoặc 403: mạng chặn, cần thêm host.
  - `CERTIFICATE_VERIFY_FAILED` khi tạo giọng: mạng đi qua proxy có chứng chỉ riêng. Chạy với `SSL_CERT_FILE=<file CA của proxy>` (trong môi trường cloud của Claude là `/root/.ccr/ca-bundle.crt`); `reel.py voice` sẽ tự dùng file đó.
  - `403` khi tải mô hình Whisper: cần cho phép `huggingface.co` và `us.aws.cdn.hf.co`.
  - Phụ đề hiện ô vuông: font thiếu dấu tiếng Việt, đổi `--font` hoặc dùng `--fontsdir`.
