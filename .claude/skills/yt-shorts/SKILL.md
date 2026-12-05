---
name: yt-shorts
description: >-
  Find the Shorts hiding inside a long video and write them, using the
  transcript to pick self-contained moments. Use for "cut this into shorts",
  "clip this", "repurpose this video", "what should I clip".
  Tiếng Việt: cắt video dài thành Shorts, tìm đoạn hay để làm Shorts.
---

# yt-shorts

A Short cut out of a long video is not a clip of the best moment. It is a moment that **survives
without the video around it**, which is a much smaller set.

## Picking

Read the transcript and find spans of 20-55 seconds where all three are true:

1. It opens on a complete thought. If the first sentence needs the previous minute, it is not a Short.
2. There is a turn in it - a claim, then something that complicates or proves it.
3. It ends on a line, not a trail-off.

Rank the candidates and show the user the top five with their timecodes and first line, so they can
reject one without reading the whole transcript.

## Writing each one

- **A NEW first line.** The long video's line assumes context this viewer does not have. Write the
  replacement and run it through `../yt-script/hookscore.py`.
- **On-screen text for the first two seconds**, different words from the spoken line.
- **A loop point**: what the last line sets up so the first line answers it.
- Vertical framing note - what gets cropped out of a 16:9 frame and whether that matters.

## Kênh tiếng Việt (ghi đè các quy tắc ở trên khi mâu thuẫn)

Skill này lấy từ [youtube-agent-skill](https://github.com/Jakeschincariol/youtube-agent-skill) (MIT, xem `LICENSE`) và đã được chỉnh cho repo này: kênh **Shorts tiếng Việt, không lộ mặt, giọng AI**, video dựng bằng skill `edit-reels`.

- **Viết bằng tiếng Việt**, văn nói tự nhiên, ngôi "mình/bạn". Thuật ngữ thì giữ đúng cách người Việt hay gõ.
- **voice.md:** đọc `.claude/youtube/voice.md`. Kênh mới chưa có video nên đừng đòi "ba video cũ". Nếu file còn trống, hỏi nhanh 4 câu: kênh nói với ai, chủ đề gì, giọng AI nữ hay nam, những từ/hứa hẹn nào không dùng. Ghi câu trả lời vào file.
- **Không bịa số liệu, kết quả hay nguồn.** Không có thì hỏi người dùng hoặc viết câu không cần số.
- Dùng khi người dùng có video dài (hoặc buổi livestream, bản ghi âm) và muốn cắt thành Shorts. Lấy transcript bằng `python3 .claude/skills/edit-reels/scripts/reel.py transcribe <file>`.
- **Câu mở mới:** tự chấm theo 5 tiêu chí trong `.claude/skills/yt-script/SKILL.md` (phần tiếng Việt), không dùng `hookscore.py`.
- Đoạn đã chọn có thể dựng lại bằng `edit-reels` (lệnh `build` với `--voice` là đoạn âm thanh đã cắt) để có phụ đề tiếng Việt và khung 1080×1920.

## The gate

Nothing here publishes. This skill writes and you publish. Every output ends in a block the user
copies, and the last line of every run is the question: **ship it, or change it?** (tiếng Việt: **"Đăng luôn, hay sửa tiếp?"**)
