# Bộ skill marketing (bản sao từ coreyhaines31/marketingskills)

16 thư mục skill dưới đây được chép nguyên văn (bỏ thư mục `evals/`) từ
https://github.com/coreyhaines31/marketingskills, commit `7f27586` (04/12/2026), giấy phép MIT (xem `LICENSE-marketingskills`).

| Nhóm | Skill |
|---|---|
| Nền tảng | product-marketing (tạo `.agents/product-marketing.md`, mọi skill khác đọc file này trước) |
| Nghiên cứu | customer-research, competitor-profiling, reverse-engineer-marketing, marketing-council |
| Chiến lược | marketing-plan, marketing-ideas, content-strategy, pricing, launch |
| Nội dung | social, video, copywriting, ad-creative, influencer-marketing, image |

Không sửa trực tiếp các file này, để còn cập nhật được. Phần tuỳ biến riêng của repo (cổng duyệt, xuất infographic)
nằm ở `CLAUDE.md` và skill `infographic`.

Cập nhật hoặc thêm skill khác trong bộ (ví dụ `cro`, `emails`, `seo-audit`):
```bash
git clone --depth 1 https://github.com/coreyhaines31/marketingskills /tmp/mks
for s in product-marketing customer-research; do rm -rf .claude/skills/$s && cp -r /tmp/mks/skills/$s .claude/skills/ && rm -rf .claude/skills/$s/evals; done
```
