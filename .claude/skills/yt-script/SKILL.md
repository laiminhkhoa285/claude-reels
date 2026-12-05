---
name: yt-script
description: >-
  Write a YouTube video script from a raw idea - hook options off 21
  formulas, scored, then the full spoken script with the retention beats
  marked. Use whenever the user wants a video script, a hook, an opening
  line, "what should I say", "write my next video", or is about to record
  and does not have the first fifteen seconds yet.
  Tiếng Việt: viết kịch bản, hook, câu mở đầu cho YouTube Shorts.
---

# yt-script

One idea into a script somebody finishes.

Two tools live in this folder and both actually run. Use them. Do not eyeball the hook.

```bash
python3 hookscore.py hooks.txt              # rank your hook options
python3 hookscore.py --hook "one line"      # score a single one
```

## Before you write

1. Read `.claude/youtube/voice.md` (ở gốc repo) if it exists. That is the user's voice profile: how they talk
   on camera, the words they never use, who they are talking to, what they will not claim. If it
   does not exist, ask for **three of their own videos**, read or transcribe them, infer the voice,
   and write the file. A script in the wrong voice is worse than no script, because they have to
   read it out loud.
2. Never invent a number, a result or a source. If a figure would strengthen it and you do not have
   one, ask for it or write the line without it.

## The shape

**The first 15 seconds is the whole job.** It does three things or the video leaks: confirm the
click the title promised, open a question the viewer cannot close, and prove the payoff exists.

1. **Hook.** Write FIVE against [the 21 formulas](hooks.json), run them through `hookscore.py`,
   keep the top two, and show the user both with their scores. Never hand over one hook.
2. **The turn** (0:15-0:45). Say what the video is going to do, in one sentence, and start doing it.
   No channel intro, no "before we get started", no subscribe pitch. Those are the single most
   common cause of the 0:30 cliff.
3. **The body.** One idea per beat. Mark each beat with what is ON SCREEN, not just what is said -
   a talking head with nothing to look at is a podcast.
4. **The payoff.** Deliver the thing the hook promised, explicitly, and say that you are delivering
   it: "that is the prompt, it is in the description".
5. **The close.** One ask. Not three.

## What to hand back

- the two best hooks with their scored panels
- the script, beat by beat, with `[ON SCREEN: ...]` on every beat
- the runtime estimate at 150 words per minute
- one line naming which formula the winning hook used and why it fits this idea

## Kênh tiếng Việt (ghi đè các quy tắc ở trên khi mâu thuẫn)

Skill này lấy từ [youtube-agent-skill](https://github.com/Jakeschincariol/youtube-agent-skill) (MIT, xem `LICENSE`) và đã được chỉnh cho repo này: kênh **Shorts tiếng Việt, không lộ mặt, giọng AI**, video dựng bằng skill `edit-reels`.

- **Viết bằng tiếng Việt**, văn nói tự nhiên, ngôi "mình/bạn". Thuật ngữ thì giữ đúng cách người Việt hay gõ.
- **voice.md:** đọc `.claude/youtube/voice.md`. Kênh mới chưa có video nên đừng đòi "ba video cũ". Nếu file còn trống, hỏi nhanh 4 câu: kênh nói với ai, chủ đề gì, giọng AI nữ hay nam, những từ/hứa hẹn nào không dùng. Ghi câu trả lời vào file.
- **Không bịa số liệu, kết quả hay nguồn.** Không có thì hỏi người dùng hoặc viết câu không cần số.
- **Khung Shorts thay cho khung video dài:** 20–45 giây, khoảng 60–130 chữ (giọng AI `--rate +8%` đọc khoảng 3 chữ/giây). Hook nằm trong **1–2 giây đầu**, không phải 15 giây. Bỏ phần "The turn" riêng: câu thứ hai bắt đầu làm luôn điều hook hứa. Kết bằng **một** lời kêu gọi hoặc câu hỏi để bình luận.
- **Không dùng `hookscore.py` với tiếng Việt.** Script tách từ bằng `[a-z0-9]`, chữ có dấu bị cắt vụn, từ khoá chỉ có tiếng Anh, nên điểm sai. Thay vào đó, tự chấm mỗi hook theo 5 tiêu chí của nó (0–100, giải thích ngắn):
  1. **Cụ thể:** có số, tên riêng, địa danh, mốc thời gian thay cho tính từ chung chung ("ngon", "tuyệt vời").
  2. **Nói với người xem:** có "bạn" trong 6 chữ đầu.
  3. **Cái giá:** nói ra người xem mất gì nếu cứ làm như cũ.
  4. **Tò mò:** mở câu hỏi mà chưa trả lời ngay ("vì sao", "chưa ai", "trừ khi"…). Hook tự giải thích ("vì…", "nên…") là hook đã đóng.
  5. **Ngắn:** 8–20 chữ, đọc một hơi.
  Tổng điểm = 0,6 × trung bình + 0,4 × điểm thấp nhất (giống công thức gốc). Từ 72 trở lên là mạnh, 55–71 dùng được, dưới 55 là yếu.
- Vẫn dùng [21 công thức](hooks.json) để viết 5 hook, ghi rõ hook theo công thức nào.
- **Đầu ra** dùng thẳng cho `edit-reels`: ghi `projects/<ten-video>/script.txt`, mỗi câu một dòng, số và chữ viết tắt viết theo cách đọc ("5 giờ" → "năm giờ"). `[ON SCREEN: …]` không ghi vào script.txt mà đưa vào phần mô tả cảnh cho người dùng, để họ biết cần quay clip gì.

## The gate

Nothing here publishes. This skill writes and you publish. Every output ends in a block the user
copies, and the last line of every run is the question: **ship it, or change it?** (tiếng Việt: **"Đăng luôn, hay sửa tiếp?"**)
