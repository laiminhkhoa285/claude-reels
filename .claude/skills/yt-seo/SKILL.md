---
name: yt-seo
description: >-
  Write the description, tags and search-facing text for a YouTube video,
  aimed at the query a real person types. Use for "write my description",
  "tags", "SEO", "help this video get found", "nobody is finding this".
  Tiếng Việt: viết mô tả, tag, hashtag, SEO cho video YouTube.
---

# yt-seo

Search is a smaller lever than packaging and a bigger one than people think for evergreen videos.
For a video aimed at the subscriber feed, say so and spend the effort on `/yt-package` instead.

## Before you write

1. Read `.claude/youtube/voice.md` (ở gốc repo) if it exists. That is the user's voice profile: how they talk
   on camera, the words they never use, who they are talking to, what they will not claim. If it
   does not exist, ask for **three of their own videos**, read or transcribe them, infer the voice,
   and write the file. A script in the wrong voice is worse than no script, because they have to
   read it out loud.
2. Never invent a number, a result or a source. If a figure would strengthen it and you do not have
   one, ask for it or write the line without it.

## The description

- **The first two lines are the only ones anyone reads.** They show above "...more" and they are
  the search snippet. Say what the video gives them, in the words they would have typed.
- Then the link or the resource, if there is one, so it is above the fold.
- Then chapters (`/yt-chapters` writes them).
- Then the long version: what is covered, who it is for, what it assumes.

## Tags, honestly

Tags are a weak signal and YouTube has said so. Use them for disambiguation - spellings, the tool
names, the abbreviations people actually type - and stop. Fifteen is plenty. A wall of tags is not
a strategy and stuffing unrelated ones is against the terms.

## The query test

Before handing anything over, write the three search queries this video should win, and check the
title and first two description lines contain the words in those queries. If they do not, the
problem is the title, not the description.

## Kênh tiếng Việt (ghi đè các quy tắc ở trên khi mâu thuẫn)

Skill này lấy từ [youtube-agent-skill](https://github.com/Jakeschincariol/youtube-agent-skill) (MIT, xem `LICENSE`) và đã được chỉnh cho repo này: kênh **Shorts tiếng Việt, không lộ mặt, giọng AI**, video dựng bằng skill `edit-reels`.

- **Viết bằng tiếng Việt**, văn nói tự nhiên, ngôi "mình/bạn". Thuật ngữ thì giữ đúng cách người Việt hay gõ.
- **voice.md:** đọc `.claude/youtube/voice.md`. Kênh mới chưa có video nên đừng đòi "ba video cũ". Nếu file còn trống, hỏi nhanh 4 câu: kênh nói với ai, chủ đề gì, giọng AI nữ hay nam, những từ/hứa hẹn nào không dùng. Ghi câu trả lời vào file.
- **Không bịa số liệu, kết quả hay nguồn.** Không có thì hỏi người dùng hoặc viết câu không cần số.
- **Truy vấn tiếng Việt:** viết 3 truy vấn đúng như người Việt gõ, gồm cả bản **không dấu** nếu người ta hay gõ vậy (ví dụ "ca phe muoi hue"). Đưa bản không dấu vào tag, không vào tiêu đề.
- **Shorts:** mô tả ngắn: 1–2 dòng đầu, rồi 3–5 hashtag (`#Shorts` và hashtag chủ đề). Không cần chương (`/yt-chapters` chỉ dành cho video dài).
- Nếu dùng nhạc nền do `gen_music.py` tạo hoặc nhạc thư viện miễn phí, ghi nguồn nhạc ở cuối mô tả khi giấy phép yêu cầu.

## The gate

Nothing here publishes. This skill writes and you publish. Every output ends in a block the user
copies, and the last line of every run is the question: **ship it, or change it?** (tiếng Việt: **"Đăng luôn, hay sửa tiếp?"**)
