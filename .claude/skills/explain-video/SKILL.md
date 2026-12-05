---
name: explain-video
description: Đọc một bài báo hoặc văn bản (link, PDF, DOCX, TXT hay nội dung dán vào), viết bản tóm tắt, rồi dựng thành video diễn giải có lồng tiếng tiếng Việt, chữ động, phụ đề. Dùng khi người dùng muốn tóm tắt bài báo/tài liệu/báo cáo/nghiên cứu, làm video giải thích, video tin tức, "tóm tắt 1 phút", explainer, biến bài viết thành video TikTok/Reels/YouTube. Ra cả khung dọc 9:16 và ngang 16:9. Không cần cảnh quay: hình được vẽ tự động từ nội dung.
---

# explain-video: bài báo → tóm tắt → video diễn giải

Mọi việc chạy qua `scripts/explain.py` (Python + Pillow + ffmpeg, không cần API key).
Đường dẫn tính từ thư mục chứa SKILL.md này:

```bash
X=<thư mục skill>/scripts/explain.py
bash <thư mục skill>/scripts/setup.sh      # lần đầu mỗi phiên
```

Mạng cần `speech.platform.bing.com` (giọng đọc AI). Nếu proxy chặn (403), đề xuất thêm host đó vào environment.

## Thư mục dự án

```
projects/<ten-bai>/
  source.md         # văn bản gốc đã làm sạch
  summary.md        # bản tóm tắt (giao cho người dùng)
  storyboard.json   # kịch bản video: từng cảnh, chữ trên màn hình, lời đọc
  images/           # (tuỳ chọn) ảnh minh hoạ người dùng có quyền dùng
  output/           # video.mp4, video.srt, video.script.txt, slides.jpg
```

## Quy trình

### Bước 1. Lấy nội dung
- Link: `python3 $X fetch <url> -o projects/<ten>/source.md`. Nếu bị chặn (403, trang cần JavaScript, đăng nhập, lấy được rất ít chữ), dùng công cụ đọc web của bạn, hoặc nhờ người dùng dán nội dung.
- Wikipedia: lệnh `fetch` tự gọi API của Wikipedia (UA mô tả rõ), bỏ chú thích, bảng điều hướng và phần "Tham khảo". Gặp 429 thì chờ vài phút rồi thử lại, đừng gọi dồn dập.
- File PDF / DOCX / HTML / TXT: `python3 $X fetch <file> -o projects/<ten>/source.md`.
- Người dùng dán văn bản: ghi thẳng vào `source.md`.
Đọc **toàn bộ** `source.md` trước khi tóm tắt. Bỏ phần rác (quảng cáo, "đọc thêm", bình luận) nếu còn sót.

### Bước 2. Viết `summary.md`
```markdown
# Tóm tắt: <tiêu đề bài>
**Nguồn:** <báo/tác giả, ngày đăng, link>
**Một câu:** <ý cốt lõi trong 1–2 câu>
## Ý chính
1. ... (3–6 ý, mỗi ý 1–2 câu, theo mức quan trọng)
## Số liệu đáng chú ý
- <con số> — <nghĩa là gì> (<ai đưa ra>)
## Bối cảnh / ý kiến khác     (nếu bài có)
## Lưu ý khi diễn giải         (điều bài chưa khẳng định, giới hạn của nghiên cứu, thuật ngữ cần giải thích)
```
Cho người dùng xem bản tóm tắt và hỏi muốn nhấn vào ý nào, video dài bao lâu, khung dọc hay ngang, trước khi làm storyboard (nếu họ đã nói rõ thì làm luôn).

**Nguyên tắc chính xác (bắt buộc):**
- Chỉ dùng thông tin có trong bài. Mọi con số, tên, trích dẫn trên màn hình phải khớp nguyên văn với nguồn. Không bịa, không làm tròn sai.
- Phân biệt sự thật và ý kiến: "theo bài báo", "theo Bộ Y tế", "tác giả cho rằng".
- Giữ đúng mức chắc chắn: "có liên quan" không thành "gây ra"; "có thể" không thành "chắc chắn"; nghiên cứu trên chuột không thành "trên người".
- Trích dẫn nguyên văn chỉ vài câu ngắn; còn lại diễn đạt lại bằng lời của mình (không đọc lại cả bài).
- Luôn ghi nguồn ở cảnh mở đầu (trường `source`).

### Bước 3. Viết `storyboard.json`
Độ dài nên chọn: **45–75 giây** cho Reels/TikTok (9:16, 6–9 cảnh, khoảng 180–280 tiếng), **2–4 phút** cho YouTube (16:9, 10–20 cảnh).
Mạch gợi ý: **hook** (câu hỏi/con số gây tò mò) → bối cảnh → 2–4 ý chính (mỗi ý một cảnh) → ý nghĩa với người xem → **tóm lại** + lời kêu gọi.

```json
{
 "title": "...", "source": "Nguồn: VnExpress, 03/12/2026", "brand": "TÓM TẮT 1 PHÚT",
 "format": "9:16", "theme": "dark", "voice": "nu", "rate": "+5%",
 "scenes": [ { "type": "...", ..., "say": "lời đọc" } ]
}
```
- `format`: `9:16` | `16:9` | `1:1`. `theme`: `dark` | `light` | `ocean` | `forest` | `sepia` (tông tư liệu, hợp đề tài lịch sử). `accent`, `accent2`: tự chọn màu `#RRGGBB`.
- `voice`: `nu` (HoaiMy) | `nam` (NamMinh). `rate`: `+0%` chậm rãi, `+5%` mặc định, `+12%` nhanh.
- `brand`: chữ nhỏ góc trên (tên kênh). `"counter": false` để ẩn số cảnh "02/08".

**Các loại cảnh** (chữ trong `**...**` được tô màu nhấn):

| type | trường | dùng cho |
|---|---|---|
| `title` | `kicker`, `title`, `subtitle`, `source` | mở đầu, hook |
| `point` | `label`, `heading`, `body` | một ý chính. `say` 2 đoạn thì `body` hiện ở đoạn 2 |
| `bullets` | `label`, `heading`, `items[]`, `numbered` (mặc định true) | liệt kê 2–5 ý |
| `number` | `value` ("42%", "1,2 triệu", "12.500"), `label`, `note`, `label_top`, `count` | con số nổi bật, tự đếm lên khi ≥ 10 |
| `quote` | `text`, `author` | trích dẫn ngắn nguyên văn |
| `compare` | `heading`, `left{title,items[]}`, `right{title,items[]}` | so sánh trước/sau, ưu/nhược |
| `timeline` | `heading`, `items[{time,text}]` | diễn biến theo thời gian |
| `image` | `image` (đường dẫn tương đối), `caption`, `credit`, `pan` (-1..1), `zoom`, `zoom_out` | ảnh minh hoạ, có hiệu ứng zoom chậm |
| `map` | `heading`, `aspect` (rộng/cao), `rim`, `river` ([[x,y],...]), `points[]` ({x,y,label,color,shape: circle/square/diamond, size, pos: right/left/top/bottom, slot}), `arrows[]` ({from:[x,y], to:[x,y], color, width, slot}), `note` | sơ đồ vị trí/hướng tiến công; toạ độ 0..1, phần tử hiện theo `slot` (khớp đoạn `say`). Mặc định ghi "Sơ đồ minh hoạ, không theo tỉ lệ" |
| `outro` | `heading` (mặc định "Tóm lại"), `items[]`, `cta` | tổng kết + kêu gọi |

Mọi cảnh có thêm: `hold` (giữ thêm giây), `scale` (phóng/thu chữ, vd 0.9), `align: "center"`.

**`say` và nhịp hiện chữ.** `say` là chuỗi, hoặc **mảng các đoạn**. Với cảnh có `items`/`left,right`:
- `say` có `số ý + 1` đoạn: đoạn đầu là câu dẫn, mỗi ý hiện đúng lúc bắt đầu đọc đoạn tương ứng (khuyên dùng).
- `say` có `số ý` đoạn: ý thứ i hiện khi đọc đoạn i.
- `compare` tính là 2 ý (trái, phải).

**Viết lời đọc:**
- Văn nói, câu ngắn 8–20 tiếng, ngôi "bạn". Lời đọc **giải thích** chữ trên màn hình, không đọc y nguyên; chữ trên màn hình là từ khoá ngắn.
- Chữ trên màn hình viết gọn (mỗi ý ≤ 10 từ), dùng số (7+, 1/3, 30 phút).
- Trong `say`, viết số/ký hiệu theo cách đọc nếu có thể đọc sai: "type 2" → "tuýp hai", "km" → "ki lô mét", "COVID-19" → "Cô-vít mười chín", "1/3" → "một phần ba". Số thường và năm (2024, 42%) giọng AI đọc đúng.
- Câu cuối: tóm ý + kêu gọi (lưu lại, theo dõi, bình luận ý kiến).

### Bước 4. Kiểm tra nhanh (chưa tốn thời gian tạo giọng)
```bash
python3 $X check  projects/<ten>/storyboard.json     # thời lượng ước tính, cảnh báo số đoạn lời không khớp số ý
python3 $X slides projects/<ten>/storyboard.json     # -> output/slides.jpg
```
**Mở `slides.jpg` (Read) để xem**: chữ có bị nhỏ quá (cảnh quá nhiều chữ sẽ tự thu nhỏ: hãy cắt bớt), xuống dòng có đẹp không, dấu tiếng Việt đúng không. Sửa storyboard rồi chạy lại.

### Bước 5. Dựng video
```bash
python3 $X build projects/<ten>/storyboard.json --preview
```
Ra `output/video.mp4` (H.264 + AAC, 30fps, âm lượng chuẩn -14 LUFS), kèm `video.srt` (phụ đề rời để tải lên YouTube) và `video.script.txt` (lời đọc).
Giọng đọc được cache trong `.cache/tts/`, nên sửa hình rồi dựng lại sẽ nhanh.

| Tuỳ chọn | Ý nghĩa |
|---|---|
| `--format 16:9` / `--theme light` / `--accent "#FF6B6B"` | ghi đè storyboard |
| `--voice nam` / `--rate +10%` | giọng và tốc độ |
| `--music file.mp3` / `--music-volume 0.18` | nhạc nền, tự lặp, tự nhỏ đi khi có giọng |
| `--lead 0.35 --gap 0.3 --tail 0.5` | khoảng nghỉ đầu cảnh / giữa các đoạn / cuối cảnh |
| `--trans 0.35` | độ dài chuyển cảnh |
| `--no-captions`, `--no-highlight`, `--caption-size 70`, `--caption-y 400`, `--max-words 5` | phụ đề |
| `--no-progress` | tắt thanh tiến độ trên cùng |
| `--preset veryfast` | xuất nhanh để xem thử |

**Nhạc nền không bản quyền** (tự tổng hợp, lặp liền mạch):
```bash
python3 .claude/skills/explain-video/scripts/make_music.py -o projects/<ten>/music.wav --mood history --seconds 128
```
`--mood history` (trầm, trang nghiêm: lịch sử, tư liệu) | `tense` (căng, tối: điều tra, thảm hoạ) | `hopeful` (sáng, nhẹ: khoa học, đời sống). Skill edit-reels cũng có `gen_music.py --mood chill` cho nội dung nhẹ nhàng. Nếu người dùng có bản nhạc riêng được phép dùng, truyền thẳng vào `--music`.

### Bước 5b (tuỳ chọn). Cắt thành clip ~1 phút cho TikTok / Reels / Shorts
```bash
python3 $X split projects/<ten>/storyboard.json --format 9:16 --outdir projects/<ten>/clips \
        --brand "{brand}" --label "Tập 01"              # -> clips/part01.json, part02.json...
python3 $X build projects/<ten>/clips/part01.json --cache projects/<ten>/.cache/tts \
        --music projects/<ten>/music.wav -o projects/<ten>/clips/out/p01.mp4
```
- Cắt đúng ranh giới cảnh, chọn điểm cắt để mỗi clip gần `--target` (60 giây), trong khoảng `--min` 40 – `--max` 80 giây.
- Mỗi clip trừ clip cuối có thêm cảnh "Xem tiếp phần k" (lời đọc đổi bằng `--next-say`). Góc phải trên hiện "PHẦN k/n" (đổi bằng `--corner`).
- Luôn truyền `--cache` trỏ về cache của storyboard gốc để không phải tạo lại giọng đọc.
- Clip không có cảnh mở đầu riêng: nếu cần "móc câu", sửa cảnh đầu của `partNN.json` trước khi dựng.

### Bước 6. Kiểm tra trước khi giao
1. Mở `output/video.preview.jpg` (8 khung).
2. Trích vài khung giữa cảnh để soát chữ và phụ đề:
   `ffmpeg -ss 12 -i output/video.mp4 -frames:v 1 -vf scale=540:-2 f.jpg` rồi Read ảnh.
3. Đối chiếu lại mọi con số trên màn hình với `source.md`.
4. Báo người dùng: đường dẫn `summary.md` và `video.mp4`, thời lượng, số cảnh; hỏi muốn chỉnh gì (giọng, tốc độ, màu, cảnh nào thêm/bớt, khung dọc/ngang).

## Lưu ý
- Ảnh từ bài báo thường có bản quyền: chỉ dùng ảnh người dùng xác nhận có quyền dùng, hoặc bỏ cảnh `image`.
- Series nhiều tập: mỗi tập một thư mục `epNN/storyboard.json`, dùng chung `brand`, `theme`, `voice`, `rate`; kicker dạng "Tập 02 · Tháng 1/1954", `cta` ở outro giới thiệu tập sau.
- Đề tài lịch sử: khi nguồn ghi nhiều con số khác nhau, nêu khoảng ("1.747 – 2.293") hoặc ghi rõ nguồn của con số; tên nước ngoài trong `say` viết theo cách đọc (Na-va, Đờ Cát) còn chữ trên màn hình giữ tên gốc.
- Video là bản diễn giải; nên giữ dòng nguồn để người xem tìm đọc bài gốc.
- Lỗi thường gặp:
  - `edge-tts lỗi` / 403: mạng chặn `speech.platform.bing.com`.
  - ffmpeg báo `No such filter: 'ass'`: ffmpeg thiếu libass, cài bản ffmpeg đầy đủ hoặc dùng `--no-captions`.
  - Chữ quá nhỏ trong một cảnh: cảnh có quá nhiều chữ, tách thành 2 cảnh.
