---
name: infographic
description: Xuất infographic (PNG, carousel PDF, video MP4 cho Reels/Story) từ nội dung ĐÃ ĐƯỢC NGƯỜI DÙNG DUYỆT, ví dụ kết quả nghiên cứu thị trường, khách hàng, đối thủ, kế hoạch nội dung, mẹo, số liệu. Dùng khi người dùng muốn làm infographic, carousel Instagram/Facebook/LinkedIn, ảnh tóm tắt số liệu, ảnh bìa reel, slide tóm tắt, "xuất ảnh", hoặc vừa duyệt xong một bản nghiên cứu từ các skill marketing (customer-research, competitor-profiling, marketing-plan, content-strategy, social…). Tiếng Việt chuẩn dấu, có tự co chữ và gắn chữ BẢN NHÁP cho bản chưa duyệt.
---

# infographic: xuất infographic sau khi duyệt nội dung

Mọi việc chạy qua một script: `scripts/render.mjs` (Node 18+ và Playwright, không cần API key).
Gọi `$G` là đường dẫn script, tính từ thư mục chứa file SKILL.md này:

```bash
G=<thư mục skill>/scripts/render.mjs
node $G <spec.json> [-o thư_mục_ra] [--pdf] [--mp4 [giây/trang]] [--scale 2] [--draft]
```

Nếu báo thiếu Playwright: `npm i -g playwright && npx playwright install chromium`. Riêng `--mp4` cần thêm ffmpeg.

## Nguyên tắc: có cổng duyệt
Infographic thường được đăng công khai, nên **nội dung phải được người dùng duyệt trước khi xuất bản chính thức**.

- Spec có trường `"status"`. Khác `"approved"` thì script luôn xuất **bản nháp**: có chữ chéo "BẢN NHÁP · CHƯA DUYỆT" và tên file có đuôi `-draft`.
- Chỉ đổi sang `"status": "approved"` khi người dùng **nói rõ là đồng ý** ("ok", "duyệt", "chốt", "xuất đi"…) với *nội dung* (chữ và số liệu) của đúng bản đó. Nếu họ sửa gì sau đó, việc duyệt phải làm lại.
- Không bao giờ tự đặt `approved` để bỏ qua bước này.

## Quy trình

### Bước 1. Lấy nội dung nguồn
Nguồn thường là kết quả của skill khác: `customer-research`, `competitor-profiling`, `marketing-plan`, `content-strategy`, `social`, `pricing`, `deep-research`, hoặc kịch bản reel. Nếu có `.agents/product-marketing.md` thì đọc để lấy tên thương hiệu, giọng văn và màu.

### Bước 2. Soạn dàn ý và cho người dùng duyệt (bắt buộc)
Rút nội dung thành dàn ý từng trang **ngay trong chat**, ngắn gọn:

```
Khổ: portrait 1080×1350 · 3 trang · theme warm
Trang 1: [tiêu đề] Người trẻ uống cà phê khi nào và vì sao? · 3 số: 68% uống trước 9h | 3,2 ly/tuần | 45K/ly
Trang 2: [biểu đồ cột] Lý do chọn quán (5 mục, nhấn "Không gian yên tĩnh") · [trích dẫn] …
Trang 3: [so sánh] … · [3 bước] … · [chốt] …
Nguồn ghi ở chân trang: …
```

Viết sao cho đọc nhanh trên điện thoại:
- Mỗi trang **một ý chính**, tối đa 3–4 khối. Tiêu đề không quá khoảng 12 chữ, mỗi dòng danh sách không quá khoảng 12 chữ.
- Số liệu phải **có trong nguồn**, giữ đúng giá trị và ghi nguồn. Mức tin cậy thấp thì ghi rõ (ví dụ "mẫu nhỏ, n=12"). Số liệu minh hoạ hay ước tính phải được ghi rõ là như vậy trên chính ảnh (trường `source`), không chỉ ghi trong chat.
- Không bịa trích dẫn. Trích dẫn phải là câu chữ thật từ nguồn.
- Trang đầu cần có câu móc (hook), trang cuối có lời kêu gọi (lưu lại, theo dõi, bình luận).

Hỏi người dùng: "Duyệt nội dung này chưa, hay cần sửa gì?" Trong lúc chờ, có thể xuất bản nháp (bước 3) để họ xem bố cục.

### Bước 3. Viết spec và xuất bản nháp
Lưu spec ở `projects/<ten>/infographic/<ten>.json` (ảnh ra ở `output/` bên cạnh, không commit). Chạy:

```bash
node $G projects/<ten>/infographic/<ten>.json
```

Script in ra JSON có `png`, `fit` và `warnings`. **Xem từng ảnh PNG** (dùng Read) trước khi gửi cho người dùng:
- `fit` < 0,8 hoặc có cảnh báo tràn trang nghĩa là quá nhiều chữ. Cắt bớt hoặc tách thêm trang, đừng để chữ nhỏ.
- Cảnh báo tương phản màu: đổi `brand.accent` sang màu đậm hơn.
- Kiểm tra bằng mắt: chữ không đè nhau, dấu tiếng Việt đủ, nhãn không bị cắt.

### Bước 4. Duyệt xong thì xuất bản chính thức
Đặt `"status": "approved"` rồi chạy lại với định dạng phù hợp nơi đăng:

| Nơi đăng | Khổ (`size`) | Lệnh thêm |
|---|---|---|
| Carousel Instagram/Facebook | `portrait` (1080×1350) | (mặc định PNG) |
| Carousel LinkedIn | `portrait` hoặc `square` | `--pdf` (LinkedIn đăng carousel bằng PDF) |
| Story, ảnh bìa Reels/TikTok | `story` (1080×1920, đã chừa vùng nút bấm) | |
| Reels/TikTok dạng slide | `story` | `--mp4 4` (4 giây/trang, chuyển cảnh mờ) |
| Slide, YouTube, blog | `landscape` (1920×1080) | |
| In ấn, xem trên màn hình lớn | bất kỳ | `--scale 2` (ảnh gấp đôi độ phân giải) |

Gửi file cho người dùng (SendUserFile nếu có). Muốn thêm nhạc hoặc giọng đọc cho bản MP4 thì chuyển sang skill `edit-reels`.

## Cấu trúc spec

```json
{
  "name": "ten-file",
  "status": "draft",
  "size": "portrait",
  "theme": "light",
  "headingFont": "vietnam",
  "align": "center",
  "brand": { "name": "Tên thương hiệu", "handle": "@taikhoan", "accent": "#c2410c", "logo": "logo.png" },
  "source": "Nguồn: khảo sát 120 bình luận TikTok, 11/2026",
  "pages": [ { "align": "top", "source": "nguồn riêng trang này", "blocks": [ … ] } ]
}
```

- `size`: `story` | `portrait` | `square` | `landscape` | `{"w":1200,"h":1500}`.
- `theme`: `light` | `dark` | `warm`. `brand.accent` thay màu nhấn; script cảnh báo nếu độ tương phản dưới 3:1.
- `headingFont`: `vietnam` (Be Vietnam Pro, gọn, nghiêm túc) | `baloo` (Baloo 2, tròn, vui, cùng font phụ đề của edit-reels).
- `align`: `center` (mặc định) | `top` | `spread` (giãn đều, hợp với khổ story).
- Trong mọi chữ: `**chữ**` thành chữ đậm màu nhấn; `\n` xuống dòng.
- Đường dẫn ảnh/logo tính từ thư mục chứa spec.

### Các khối (`blocks`)

| type | Trường | Dùng khi |
|---|---|---|
| `title` | `kicker`, `text`, `sub` | Mở đầu, hook |
| `stats` | `title`, `items:[{value, unit, label, note}]`, `columns` | 1–4 con số nổi bật. `value` là số thì tự định dạng kiểu Việt (3,2) |
| `bars` | `title`, `items:[{label, value}]`, `unit`, `highlight` (nhãn hoặc mảng nhãn), `max`, `digits`, `note` | So sánh độ lớn hoặc xếp hạng; nên sắp giảm dần, tối đa khoảng 7 cột |
| `segments` | `title`, `items:[{label, value}]`, `note` | Tỉ trọng của một tổng (tối đa 8 phần; nên ≤ 5, gộp phần nhỏ vào "Khác") |
| `list` | `title`, `style`: `steps`/`bullets`/`check`/`cross`, `items`: chuỗi hoặc `{title, text}` | Các bước, mẹo, nên/không nên |
| `compare` | `title`, `left{title, items}`, `right{title, items}` | So sánh 2 lựa chọn; cột phải là bên được nhấn |
| `quote` | `text`, `author` | Câu nói thật của khách hàng |
| `callout` | `title`, `text` | Kết luận chính, lời kêu gọi |
| `timeline` | `title`, `items:[{time, text}]` | Mốc thời gian, quy trình theo giờ |
| `text` | `title`, `text` | Đoạn ngắn |
| `image` | `src`, `height`, `fit`, `caption` | Ảnh sản phẩm hoặc ảnh chụp màn hình |
| `divider` | | Đường kẻ ngăn |

Chọn khối theo việc mà số liệu cần làm: một con số chính thì dùng `stats`, không vẽ biểu đồ. So sánh độ lớn dùng `bars`. Phần của một tổng dùng `segments`. Không dùng biểu đồ tròn hay 2 trục.

Ví dụ đầy đủ: `examples/carousel.json` (3 trang portrait, theme warm) và `examples/story.json` (story, theme dark, màu nhấn riêng).

## Ghi chú
- Font Be Vietnam Pro và Baloo 2 (giấy phép OFL) nằm trong `assets/fonts/`, nên không phụ thuộc font của máy.
- Script tự co chữ (xuống tối đa 60%) cho vừa trang. Nếu vẫn tràn, nó báo trong `warnings`.
- File `.html` cạnh ảnh dùng để xem trước, giống hệt ảnh xuất ra.
