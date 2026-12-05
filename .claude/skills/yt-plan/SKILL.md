---
name: yt-plan
description: >-
  Plan a week or a month of YouTube uploads - what to post, when, and in
  what order, sized to the creator's actual capacity. Use for "plan my
  week", "content calendar", "what should I post", "I have no idea what to
  make next".
  Tiếng Việt: lên lịch đăng, kế hoạch nội dung tuần/tháng, không biết làm video gì tiếp.
---

# yt-plan

A plan that does not fit the week is a list of regrets. Ask two questions before writing anything:
**how many hours do you actually have**, and **what is already half-made**.

## Before you write

1. Read `.claude/youtube/voice.md` (ở gốc repo) if it exists. That is the user's voice profile: how they talk
   on camera, the words they never use, who they are talking to, what they will not claim. If it
   does not exist, ask for **three of their own videos**, read or transcribe them, infer the voice,
   and write the file. A script in the wrong voice is worse than no script, because they have to
   read it out loud.
2. Never invent a number, a result or a source. If a figure would strengthen it and you do not have
   one, ask for it or write the line without it.

## The shape of a week

- **One anchor.** The video the week is for. It gets the most time and it goes out on the day the
  channel's own analytics say is best - ask for that, do not assume Tuesday.
- **One cheap one.** Built from something that exists: a clip, a reaction, a follow-up to the
  comment that got the most replies last week.
- **Shorts from the anchor.** Three, cut from the long video, not written separately. `/yt-shorts`
  finds them.

Three uploads on a seven-day week, not seven. A plan that posts daily is not a plan anyone
recognises, and the empty days are what make the filled ones survive a bad week.

## What to hand back

A table: day, format, working title, the one sentence it promises, and what already exists for it.
Then the honest line at the bottom - how many hours this costs, and what to drop first if the week
goes wrong.

## Kênh tiếng Việt (ghi đè các quy tắc ở trên khi mâu thuẫn)

Skill này lấy từ [youtube-agent-skill](https://github.com/Jakeschincariol/youtube-agent-skill) (MIT, xem `LICENSE`) và đã được chỉnh cho repo này: kênh **Shorts tiếng Việt, không lộ mặt, giọng AI**, video dựng bằng skill `edit-reels`.

- **Viết bằng tiếng Việt**, văn nói tự nhiên, ngôi "mình/bạn". Thuật ngữ thì giữ đúng cách người Việt hay gõ.
- **voice.md:** đọc `.claude/youtube/voice.md`. Kênh mới chưa có video nên đừng đòi "ba video cũ". Nếu file còn trống, hỏi nhanh 4 câu: kênh nói với ai, chủ đề gì, giọng AI nữ hay nam, những từ/hứa hẹn nào không dùng. Ghi câu trả lời vào file.
- **Không bịa số liệu, kết quả hay nguồn.** Không có thì hỏi người dùng hoặc viết câu không cần số.
- **Kênh Shorts:** đổi khung tuần thành **3 Short / tuần** mặc định (hoặc theo số giờ người dùng có). Mỗi Short tốn: quay clip POV + viết kịch bản (`/yt-script`) + dựng (`edit-reels`) + đóng gói (`/yt-package`, `/yt-seo`). Hỏi người dùng đã có clip nào sẵn, vì clip có sẵn là thứ rẻ nhất.
- Mỗi dòng trong bảng kế hoạch thêm cột **"cần quay"**: danh sách cảnh POV cần có, để người dùng quay một lần cho nhiều video.
- Tạo sẵn thư mục `projects/<ten-video>/` cho từng video trong kế hoạch.

## The gate

Nothing here publishes. This skill writes and you publish. Every output ends in a block the user
copies, and the last line of every run is the question: **ship it, or change it?** (tiếng Việt: **"Đăng luôn, hay sửa tiếp?"**)
