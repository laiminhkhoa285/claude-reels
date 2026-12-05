# claude-reels

Repo làm nội dung mạng xã hội: nghiên cứu thị trường → nội dung → infographic / reel.

## Skill trong repo (`.claude/skills/`)
- `edit-reels`: dựng video dọc 9:16 có lồng tiếng tiếng Việt.
- `infographic`: xuất infographic (PNG, PDF carousel, MP4) từ nội dung đã duyệt.
- 16 skill marketing của coreyhaines31/marketingskills (danh sách ở `.claude/skills/MARKETING-SKILLS.md`).
  Chúng viết bằng tiếng Anh, nhưng **luôn trả lời người dùng bằng tiếng Việt**.

## Quy trình mặc định
1. **Bối cảnh:** dự án mới thì chạy `product-marketing` để tạo `.agents/product-marketing.md` (sản phẩm, khách hàng, đối thủ, giọng văn).
2. **Nghiên cứu:** `customer-research`, `competitor-profiling`, `reverse-engineer-marketing`, hoặc `deep-research` cho nghiên cứu thị trường hay ngành rộng.
   Lưu kết quả vào `projects/<ten>/research/*.md`, ghi nguồn và mức tin cậy cho từng kết luận.
3. **Duyệt:** trình bày tóm tắt kết quả và hỏi người dùng duyệt. Chưa duyệt thì chưa xuất bản chính thức.
4. **Sau khi duyệt:** chủ động đề xuất xuất infographic bằng skill `infographic`. Gợi ý khổ phù hợp: carousel `portrait`, story/bìa reel `story`, LinkedIn `--pdf`, reel dạng slide `--mp4`.
   Dàn ý infographic cũng phải được duyệt trước khi đặt `"status": "approved"`.
5. **Video:** kịch bản reel dùng `social` (thư viện hook ở `social/references/short-form-video.md`), dựng bằng `edit-reels`.

## Quy ước
- Mỗi chủ đề là một thư mục `projects/<ten>/`. Media và ảnh xuất ra không commit (xem `.gitignore`).
- Không bịa số liệu hay trích dẫn. Số liệu minh hoạ phải ghi rõ ngay trên ảnh.
