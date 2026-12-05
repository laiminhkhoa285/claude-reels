---
name: yt-package
description: >-
  Write and lint the title and thumbnail for a YouTube video as one pairing,
  checking truncation, duplication and vagueness before publish. Use for
  "title ideas", "what should I call this", "thumbnail text", "my CTR is
  bad", packaging, or any request to rename or repackage an existing video.
  Tiếng Việt: đặt tiêu đề, chữ thumbnail, ảnh bìa cho video YouTube.
---

# yt-package

The title and the thumbnail are ONE unit. Writing them separately is why most packaging fails: the
thumbnail repeats the title, and half the click surface says the same thing twice.

```bash
python3 title.py --title "..." --thumb "AI RAN IT"
python3 title.py titles.txt            # one per line, ranked
```

## Before you write

1. Read `.claude/youtube/voice.md` (ở gốc repo) if it exists. That is the user's voice profile: how they talk
   on camera, the words they never use, who they are talking to, what they will not claim. If it
   does not exist, ask for **three of their own videos**, read or transcribe them, infer the voice,
   and write the file. A script in the wrong voice is worse than no script, because they have to
   read it out loud.
2. Never invent a number, a result or a source. If a figure would strengthen it and you do not have
   one, ask for it or write the line without it.

## Rules the tool enforces, and why

- **60 characters** is where desktop search truncates, **40** is a mobile home feed. Both are
  reported because they fail differently: a desktop cut loses the tail, a mobile cut can lose the
  subject.
- **The thumbnail must not repeat the title.** Different words, same promise.
- **Three words maximum on the thumbnail.** At feed size a fourth word is a grey smear.
- **A number, a name or a date** beats every adjective available to you.
- **Two all-caps words is the ceiling** before a title reads as spam.

## Write ten, keep two

Generate ten titles, run them all through `title.py`, show the user the top three with their scores
and the specific issue on each. For the winner, write the thumbnail brief: the expression, the
framing, the three words, and what the background has to do to hold contrast at feed size.

## Kênh tiếng Việt (ghi đè các quy tắc ở trên khi mâu thuẫn)

Skill này lấy từ [youtube-agent-skill](https://github.com/Jakeschincariol/youtube-agent-skill) (MIT, xem `LICENSE`) và đã được chỉnh cho repo này: kênh **Shorts tiếng Việt, không lộ mặt, giọng AI**, video dựng bằng skill `edit-reels`.

- **Viết bằng tiếng Việt**, văn nói tự nhiên, ngôi "mình/bạn". Thuật ngữ thì giữ đúng cách người Việt hay gõ.
- **voice.md:** đọc `.claude/youtube/voice.md`. Kênh mới chưa có video nên đừng đòi "ba video cũ". Nếu file còn trống, hỏi nhanh 4 câu: kênh nói với ai, chủ đề gì, giọng AI nữ hay nam, những từ/hứa hẹn nào không dùng. Ghi câu trả lời vào file.
- **Không bịa số liệu, kết quả hay nguồn.** Không có thì hỏi người dùng hoặc viết câu không cần số.
- **Shorts:** tiêu đề vẫn quan trọng (hiện trong feed Shorts và tìm kiếm). Giữ ≤ 40 ký tự nếu được. Thumbnail của Shorts thường là một khung trong video, nên "chữ trên thumbnail" = **chữ trên khung mở đầu** (dùng `titles` trong `plan.json` của `edit-reels`, `pos: "top"`). Ghi rõ nên chọn khung nào làm ảnh bìa.
- **`title.py` chỉ dùng được phần đếm ký tự** (40 / 60) và đếm chữ viết hoa. Các kiểm tra theo từ (từ mơ hồ, lặp chữ giữa tiêu đề và thumbnail, 3 chữ đầu toàn từ đệm) dùng danh sách tiếng Anh, sai với tiếng Việt: tự kiểm tra các điểm đó bằng mắt.
- Tiêu đề có dấu đầy đủ, đừng viết không dấu. Có thể thêm `#Shorts` vào cuối tiêu đề hoặc mô tả.

## The gate

Nothing here publishes. This skill writes and you publish. Every output ends in a block the user
copies, and the last line of every run is the question: **ship it, or change it?** (tiếng Việt: **"Đăng luôn, hay sửa tiếp?"**)
