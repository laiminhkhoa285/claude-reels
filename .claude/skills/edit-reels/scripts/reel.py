#!/usr/bin/env python3
"""reel.py - dựng Reels/TikTok dọc 9:16 từ cảnh quay POV + giọng đọc (AI hoặc tự thu).

Lệnh:
  voice       Kịch bản -> giọng đọc AI (edge-tts) + words.json (thời gian từng chữ)
  transcribe  File thu âm của bạn -> words.json (Whisper), có thể sửa chữ theo kịch bản
  inspect     Xem nhanh các clip: thời lượng, độ phân giải, HDR, ảnh xem trước
  plan        Chia lời đọc thành các shot, in ra để chọn clip cho từng shot
  build       Dựng video cuối: cắt cảnh, 9:16, phụ đề, nhạc nền, chuẩn âm lượng

Chạy `python3 reel.py <lệnh> -h` để xem tuỳ chọn.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

W, H, FPS = 1080, 1920, 30
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm", ".mts"}
VOICES = {
    "nu": "vi-VN-HoaiMyNeural",
    "nam": "vi-VN-NamMinhNeural",
}
END_PUNCT = re.compile(r"[.!?…;:]+[\"'”’)\]]*$")
COMMA = re.compile(r"[,–—]+$")


# --------------------------------------------------------------------------- helpers
def die(msg: str) -> None:
    print(f"[reel] LỖI: {msg}", file=sys.stderr)
    sys.exit(1)


def log(msg: str) -> None:
    print(f"[reel] {msg}", file=sys.stderr)


def run(cmd: list[str], quiet: bool = True) -> None:
    res = subprocess.run(cmd, capture_output=quiet, text=True)
    if res.returncode != 0:
        tail = (res.stderr or "")[-2500:] if quiet else ""
        die(f"lệnh thất bại: {' '.join(cmd[:6])} ...\n{tail}")


def ffprobe(path: Path) -> dict:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True,
    )
    if res.returncode != 0:
        die(f"không đọc được file {path}: {res.stderr.strip()}")
    return json.loads(res.stdout)


def media_info(path: Path) -> dict:
    info = ffprobe(path)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    dur = float(info["format"].get("duration") or (v or {}).get("duration") or 0)
    out = {"duration": dur, "has_audio": a is not None, "has_video": v is not None}
    if v:
        w, h = int(v["width"]), int(v["height"])
        rot = 0
        for sd in v.get("side_data_list", []) or []:
            if "rotation" in sd:
                rot = int(float(sd["rotation"]))
        rot = int(v.get("tags", {}).get("rotate", rot) or rot)
        if abs(rot) % 180 == 90:
            w, h = h, w
        out.update(
            width=w, height=h,
            hdr=v.get("color_transfer") in ("arib-std-b67", "smpte2084"),
            transfer=v.get("color_transfer"),
        )
    return out


def norm(word: str) -> str:
    w = unicodedata.normalize("NFC", word).lower()
    return re.sub(r"[^\w]", "", w)


def list_clips(folder: Path) -> list[Path]:
    if not folder.is_dir():
        die(f"không thấy thư mục clip: {folder}")
    clips = sorted(p for p in folder.iterdir() if p.suffix.lower() in VIDEO_EXT)
    if not clips:
        die(f"thư mục {folder} không có video ({', '.join(sorted(VIDEO_EXT))})")
    return clips


def load_words(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    words = data["words"] if isinstance(data, dict) else data
    if not words:
        die(f"{path} không có chữ nào")
    return words


def save_words(path: Path, words: list[dict], source: str) -> None:
    path.write_text(
        json.dumps({"source": source, "words": words}, ensure_ascii=False, indent=1), encoding="utf-8"
    )


def attach_script_text(words: list[dict], script: str) -> list[dict]:
    """Thay chữ nhận dạng bằng chữ trong kịch bản (giữ dấu câu, đúng chính tả)."""
    from difflib import SequenceMatcher

    tokens = script.split()
    a = [norm(w["text"]) for w in words]
    b = [norm(t) for t in tokens]
    sm = SequenceMatcher(a=a, b=b, autojunk=False)
    out = [dict(w) for w in words]
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                out[i1 + k]["text"] = tokens[j1 + k]
        elif tag == "replace" and (i2 - i1) == (j2 - j1):
            for k in range(i2 - i1):
                out[i1 + k]["text"] = tokens[j1 + k]
        elif tag == "replace" and i2 > i1:
            # số chữ khác nhau: dồn chữ kịch bản vào khoảng thời gian tương ứng
            seg = tokens[j1:j2]
            t0, t1 = out[i1]["start"], out[i2 - 1]["end"]
            step = (t1 - t0) / max(len(seg), 1)
            repl = [{"text": t, "start": t0 + k * step, "end": t0 + (k + 1) * step} for k, t in enumerate(seg)]
            out[i1:i2] = [None] * (i2 - i1)  # type: ignore
            out[i1] = {"_multi": repl}  # type: ignore
    flat: list[dict] = []
    for w in out:
        if w is None:
            continue
        if "_multi" in w:
            flat.extend(w["_multi"])
        else:
            flat.append(w)
    # chèn dấu câu kết thúc cho chữ nằm trước chữ bị bỏ (tag 'delete' bên b) là chấp nhận được
    return flat


# --------------------------------------------------------------------------- voice
def cmd_voice(args) -> None:
    import edge_tts  # noqa

    # edge-tts ghim chứng chỉ của certifi; sau proxy có CA riêng thì dùng SSL_CERT_FILE.
    ca = os.environ.get("SSL_CERT_FILE")
    if ca and os.path.exists(ca):
        import ssl
        import edge_tts.communicate as _c
        import edge_tts.network as _n
        _n.SSL_CTX = _c.SSL_CTX = ssl.create_default_context(cafile=ca)

    script_path = Path(args.script)
    text = script_path.read_text(encoding="utf-8").strip()
    if not text:
        die("kịch bản trống")
    voice = VOICES.get(args.voice, args.voice)
    out_audio = Path(args.out)
    out_words = Path(args.words) if args.words else out_audio.with_suffix(".words.json")
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    # gộp xuống dòng thành khoảng trắng nhưng giữ ngắt câu
    spoken = re.sub(r"\s*\n+\s*", " ", text)

    async def synth():
        comm = edge_tts.Communicate(
            spoken, voice, rate=args.rate, pitch=args.pitch, volume=args.volume,
            boundary="WordBoundary", proxy=proxy,
        )
        words, audio = [], bytearray()
        async for ch in comm.stream():
            if ch["type"] == "audio":
                audio.extend(ch["data"])
            elif ch["type"] == "WordBoundary":
                s = ch["offset"] / 1e7
                words.append({"text": ch["text"], "start": round(s, 3), "end": round(s + ch["duration"] / 1e7, 3)})
        return words, bytes(audio)

    log(f"đang tạo giọng đọc ({voice}, tốc độ {args.rate})...")
    words, audio = asyncio.run(synth())
    if not audio:
        die("edge-tts không trả về âm thanh (kiểm tra mạng tới speech.platform.bing.com)")
    out_audio.parent.mkdir(parents=True, exist_ok=True)
    out_audio.write_bytes(audio)
    words = attach_script_text(words, spoken)
    save_words(out_words, words, f"edge-tts:{voice}")
    dur = media_info(out_audio)["duration"]
    log(f"xong: {out_audio} ({dur:.1f}s), {len(words)} chữ -> {out_words}")


# --------------------------------------------------------------------------- transcribe
def decode_audio(path: Path):
    import numpy as np

    raw = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
        capture_output=True,
    ).stdout
    return np.frombuffer(raw, np.float32)


def cmd_transcribe(args) -> None:
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    from faster_whisper import WhisperModel

    audio_path = Path(args.audio)
    log(f"đang nhận dạng giọng nói bằng Whisper '{args.model}' (lần đầu sẽ tải mô hình)...")
    model = WhisperModel(args.model, device="cpu", compute_type="int8")
    segs, _ = model.transcribe(
        decode_audio(audio_path), language=args.lang, word_timestamps=True, vad_filter=True,
        initial_prompt=(Path(args.script).read_text(encoding="utf-8")[:800] if args.script else None),
    )
    words = []
    for s in segs:
        for w in s.words or []:
            t = w.word.strip()
            if t:
                words.append({"text": t, "start": round(w.start, 3), "end": round(w.end, 3)})
    if not words:
        die("không nhận dạng được chữ nào")
    if args.script:
        words = attach_script_text(words, re.sub(r"\s+", " ", Path(args.script).read_text(encoding="utf-8")))
        log("đã sửa chữ theo kịch bản")
    out = Path(args.out) if args.out else audio_path.with_suffix(".words.json")
    save_words(out, words, f"whisper:{args.model}")
    log(f"xong: {len(words)} chữ -> {out}")
    print(" ".join(w["text"] for w in words))


# --------------------------------------------------------------------------- inspect
def cmd_inspect(args) -> None:
    clips = list_clips(Path(args.clips))
    sheets = Path(args.sheets) if args.sheets else None
    if sheets:
        sheets.mkdir(parents=True, exist_ok=True)
    rows = []
    for c in clips:
        mi = media_info(c)
        row = {
            "clip": c.name, "duration": round(mi["duration"], 2), "size": f"{mi.get('width')}x{mi.get('height')}",
            "orientation": "dọc" if mi.get("height", 0) > mi.get("width", 0) else "ngang",
            "hdr": mi.get("hdr", False), "audio": mi["has_audio"],
        }
        if sheets and mi["duration"] > 0:
            n = 6
            img = sheets / f"{c.stem}.jpg"
            # 6 khung hình đều nhau, ghép thành 1 ảnh (kèm mốc giây)
            step = mi["duration"] / n
            vf = (
                f"fps=1/{max(step, 0.05):.3f},scale=320:-2,"
                f"drawtext=text='%{{pts\\:hms}}':x=6:y=6:fontsize=20:fontcolor=white:box=1:boxcolor=black@0.6,"
                f"tile={n}x1"
            )
            subprocess.run(
                ["ffmpeg", "-v", "error", "-y", "-i", str(c), "-vf", vf, "-frames:v", "1", str(img)],
                capture_output=True,
            )
            row["preview"] = str(img)
        rows.append(row)
    print(json.dumps(rows, ensure_ascii=False, indent=1))


# --------------------------------------------------------------------------- shots
def split_shots(words: list[dict], max_shot: float, min_shot: float, audio_end: float) -> list[dict]:
    """Chia lời đọc thành các shot: ngắt ở cuối câu, câu dài thì ngắt thêm ở dấu phẩy/khoảng lặng."""
    # 1) gom thành câu
    sentences, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        gap = (nxt["start"] - w["end"]) if nxt else 0
        if END_PUNCT.search(w["text"]) or gap > 0.7 or nxt is None:
            sentences.append(cur)
            cur = []
    # 2) câu dài -> chia nhỏ, ưu tiên dấu phẩy và chỗ nghỉ, tránh cắt giữa cụm từ
    def dur_of(seq):
        return seq[-1]["end"] - seq[0]["start"]

    def cut(seq):
        if dur_of(seq) <= max_shot or len(seq) < 4:
            return [seq]
        mid = seq[0]["start"] + dur_of(seq) / 2
        best, best_score = None, None
        for j in range(1, len(seq) - 2):  # cắt sau chữ j, mỗi bên >= 2 chữ
            w, nxt = seq[j], seq[j + 1]
            score = abs(w["end"] - mid) / max(dur_of(seq), 0.1)
            if COMMA.search(w["text"]) or END_PUNCT.search(w["text"]):
                score -= 0.35
            score -= min(nxt["start"] - w["end"], 0.5)
            if best_score is None or score < best_score:
                best, best_score = j, score
        return cut(seq[: best + 1]) + cut(seq[best + 1:])

    pieces: list[list[dict]] = []
    for s in sentences:
        pieces.extend(cut(s))
    # 3) gộp mảnh quá ngắn (nếu gộp không vượt quá dài)
    merged: list[list[dict]] = []
    for p in pieces:
        if merged and dur_of(p) < min_shot and dur_of(merged[-1] + p) <= max_shot * 1.1:
            merged[-1] = merged[-1] + p
        else:
            merged.append(p)
    if len(merged) > 1 and dur_of(merged[0]) < min_shot and dur_of(merged[0] + merged[1]) <= max_shot * 1.1:
        merged[1] = merged[0] + merged[1]
        merged.pop(0)
    # 4) thời gian shot: liền mạch, từ 0 tới hết audio
    shots = []
    for k, p in enumerate(merged):
        start = 0.0 if k == 0 else merged[k][0]["start"] - 0.08
        end = (merged[k + 1][0]["start"] - 0.08) if k + 1 < len(merged) else audio_end
        shots.append({"index": k, "start": round(start, 3), "end": round(end, 3),
                      "duration": round(end - start, 3), "text": " ".join(w["text"] for w in p)})
    return shots


def auto_assign(shots: list[dict], clips: list[Path], infos: dict) -> list[dict]:
    """Gán clip theo thứ tự, quay vòng; dùng lại clip thì lấy đoạn khác trong clip."""
    used: dict[str, float] = {}
    plan = []
    for k, sh in enumerate(shots):
        c = clips[k % len(clips)]
        dur = infos[c.name]["duration"]
        need = sh["duration"]
        if dur <= need + 0.2:
            start = 0.0
        else:
            prev = used.get(c.name)
            start = (dur - need) * 0.25 if prev is None else prev + need * 0.2
            if start + need > dur - 0.1:
                start = max(0.0, (dur - need) * 0.6)
        used[c.name] = start + need
        plan.append({"shot": k, "clip": c.name, "start": round(start, 2), "text": sh["text"],
                     "duration": sh["duration"]})
    return plan


def audio_duration(voice: Path) -> float:
    return media_info(voice)["duration"]


def cmd_plan(args) -> None:
    words = load_words(Path(args.words))
    end = audio_duration(Path(args.voice)) + args.tail
    shots = split_shots(words, args.max_shot, args.min_shot, end)
    clips = list_clips(Path(args.clips))
    infos = {c.name: media_info(c) for c in clips}
    plan = auto_assign(shots, clips, infos)
    out = Path(args.out)
    out.write_text(json.dumps({"shots": plan}, ensure_ascii=False, indent=1), encoding="utf-8")
    for p in plan:
        print(f"#{p['shot']:02d} {p['duration']:5.2f}s  {p['clip']}@{p['start']:.1f}s  | {p['text']}")
    log(f"đã ghi {out}. Sửa 'clip' và 'start' cho hợp nội dung rồi chạy build --plan {out}")


# --------------------------------------------------------------------------- captions (ASS)
def ass_time(t: float) -> str:
    t = max(0.0, t)
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def ass_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("{", "(").replace("}", ")")


def caption_groups(words: list[dict], max_words: int, max_chars: int) -> list[list[dict]]:
    groups, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        chars = sum(len(x["text"]) + 1 for x in cur)
        brk = (
            nxt is None or len(cur) >= max_words or chars + len(nxt["text"]) > max_chars
            or END_PUNCT.search(w["text"]) or COMMA.search(w["text"])
            or (nxt["start"] - w["end"]) > 0.45
        )
        if brk:
            groups.append(cur)
            cur = []
    return groups


def hex_to_ass(color: str) -> str:
    c = color.lstrip("#")
    if len(c) != 6:
        die(f"màu không hợp lệ: {color} (dùng dạng #RRGGBB)")
    r, g, b = c[0:2], c[2:4], c[4:6]
    return f"&H00{b}{g}{r}".upper()


def write_ass(words: list[dict], path: Path, a) -> None:
    hl = hex_to_ass(a.highlight)
    base = hex_to_ass(a.text_color)
    style = (
        f"Style: Cap,{a.font},{a.font_size},{base},{base},&H00000000,&H64000000,"
        f"-1,0,0,0,100,100,0,0,1,{a.outline},2,2,80,80,{a.caption_y},1"
    )
    head = (
        "[Script Info]\nScriptType: v4.00+\nWrapStyle: 0\nScaledBorderAndShadow: yes\n"
        f"PlayResX: {W}\nPlayResY: {H}\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"{style}\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    groups = caption_groups(words, a.max_words, a.max_chars)
    lines = []
    for gi, g in enumerate(groups):
        g_end = g[-1]["end"]
        nxt_start = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else g_end + 0.4
        if nxt_start - g_end < 0.5:
            g_end = nxt_start  # giữ chữ trên màn hình tới nhóm sau, tránh nhấp nháy
        else:
            g_end += 0.25
        texts = [(w["text"].upper() if a.upper else w["text"]) for w in g]
        for wi, w in enumerate(g):
            t0 = g[0]["start"] if wi == 0 else w["start"]
            t1 = g[wi + 1]["start"] if wi + 1 < len(g) else g_end
            if t1 <= t0:
                continue
            parts = []
            for k, t in enumerate(texts):
                t = ass_escape(t)
                if k == wi and not a.no_highlight:
                    pop = r"\t(0,90,\fscx112\fscy112)\t(90,180,\fscx100\fscy100)" if a.pop else ""
                    parts.append(f"{{\\c{hl}{pop}}}{t}{{\\c{base}\\fscx100\\fscy100}}")
                else:
                    parts.append(t)
            fade = r"{\fad(60,0)}" if wi == 0 else ""
            lines.append(f"Dialogue: 0,{ass_time(t0)},{ass_time(t1)},Cap,,0,0,0,,{fade}{' '.join(parts)}")
    path.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- build
HDR_TO_SDR = (
    "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
    "tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p"
)


def shot_filter(info: dict, dur: float, fit: str, zoom: float, speed: float, grade: str) -> str:
    pre = []
    if info.get("hdr"):
        pre.append(HDR_TO_SDR)
    if speed != 1.0:
        pre.append(f"setpts=PTS/{speed:.4f}")
    pre.append(f"fps={FPS}")
    if fit == "blur" and info.get("width", 0) > info.get("height", 0):
        core = (
            f"split[bg][fg];[bg]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
            f"boxblur=30:3,eq=brightness=-0.08[bgb];[fg]scale={W}:-2[fgs];[bgb][fgs]overlay=(W-w)/2:(H-h)/2"
        )
    else:
        core = f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H}"
    post = []
    if zoom > 0:
        # zoom chậm (Ken Burns) để cảnh POV bớt tĩnh
        z = f"(1+{zoom:.4f}*t/{max(dur, 0.1):.3f})"
        post.append(f"scale=w='trunc({W}*{z}/2)*2':h='trunc({H}*{z}/2)*2':eval=frame:flags=bicubic,crop={W}:{H}")
    if grade == "warm":
        post.append("eq=contrast=1.06:saturation=1.15,colorbalance=rs=0.04:bs=-0.04")
    elif grade == "cool":
        post.append("eq=contrast=1.06:saturation=1.05,colorbalance=rs=-0.03:bs=0.05")
    elif grade == "vivid":
        post.append("eq=contrast=1.08:saturation=1.25")
    post.append("setsar=1,format=yuv420p")
    return ",".join(pre) + "," + core + "," + ",".join(post)


def render_shot(clip: Path, info: dict, start: float, dur: float, out: Path, a, ambient: bool) -> None:
    src_dur = info["duration"]
    speed = 1.0
    loop = False
    avail = max(0.0, src_dur - start)
    if avail < dur:
        if src_dur >= dur * 0.72:  # làm chậm nhẹ thay vì lặp
            start = max(0.0, src_dur - dur * 0.98) if src_dur > dur * 0.98 else 0.0
            avail = src_dur - start
            speed = max(0.72, min(1.0, avail / dur))
            if avail / speed < dur:
                loop = True
        else:
            loop = True
            start = 0.0
    vf = shot_filter(info, dur, a.fit, a.zoom, speed, a.grade)
    cmd = ["ffmpeg", "-v", "error", "-y"]
    if loop:
        cmd += ["-stream_loop", "-1"]
    cmd += ["-ss", f"{start:.3f}", "-i", str(clip)]
    if ambient and info["has_audio"] and speed == 1.0:
        amap = ["-map", "0:v:0", "-map", "0:a:0", "-af", f"aresample=48000,volume={a.ambient}", "-c:a", "pcm_s16le"]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        amap = ["-map", "0:v:0", "-map", "1:a:0", "-c:a", "pcm_s16le"]
    cmd += ["-t", f"{dur:.3f}", "-vf", vf, *amap, "-ac", "2", "-ar", "48000",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-r", str(FPS),
            "-shortest", str(out)]
    run(cmd)


def cmd_build(args) -> None:
    voice = Path(args.voice)
    words = load_words(Path(args.words))
    end = audio_duration(voice) + args.tail
    clips_dir = Path(args.clips)
    clips = list_clips(clips_dir)
    infos = {c.name: media_info(c) for c in clips}
    titles = []
    if args.plan:
        cfg = json.loads(Path(args.plan).read_text(encoding="utf-8"))
        plan = cfg["shots"]
        titles = cfg.get("titles", [])
        shots = split_shots(words, args.max_shot, args.min_shot, end)
        if len(plan) != len(shots):
            log(f"cảnh báo: plan có {len(plan)} shot, lời đọc chia ra {len(shots)} shot -> dùng thời lượng trong plan")
            t = 0.0
            shots = []
            for p in plan:
                shots.append({"start": t, "duration": float(p["duration"])})
                t += float(p["duration"])
            shots[-1]["duration"] = max(0.5, end - shots[-1]["start"])
    else:
        shots = split_shots(words, args.max_shot, args.min_shot, end)
        plan = auto_assign(shots, clips, infos)
    for p in plan:
        if p["clip"] not in infos:
            die(f"plan nhắc tới clip không có trong {clips_dir}: {p['clip']}")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="reel_"))
    try:
        # 1) render từng shot
        listing = []
        for k, (sh, p) in enumerate(zip(shots, plan)):
            dur = float(sh["duration"])
            seg = work / f"shot_{k:03d}.mov"
            log(f"shot {k + 1}/{len(plan)}: {p['clip']} @{float(p.get('start', 0)):.1f}s, {dur:.2f}s")
            render_shot(clips_dir / p["clip"], infos[p["clip"]], float(p.get("start", 0)), dur, seg, args,
                        ambient=args.ambient > 0)
            listing.append(f"file '{seg.as_posix()}'")
        (work / "list.txt").write_text("\n".join(listing) + "\n")
        joined = work / "joined.mov"
        run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "list.txt"),
             "-c", "copy", str(joined)])

        # 2) phụ đề
        ass = work / "captions.ass"
        if not args.no_captions:
            write_ass(words, ass, args)
            if args.keep_ass:
                shutil.copy(ass, out.with_suffix(".ass"))

        # 3) trộn âm thanh + ghép phụ đề
        inputs = ["-i", str(joined), "-i", str(voice)]
        fc = [f"[1:a]aresample=48000,aformat=channel_layouts=stereo,apad=whole_dur={end:.3f}[vo]"]
        if args.music:
            inputs += ["-stream_loop", "-1", "-i", str(args.music)]
            fade_st = max(0.0, end - 1.8)
            fc.append(f"[vo]asplit=2[vo1][sc]")
            fc.append(
                f"[2:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{end:.3f},"
                f"volume={args.music_volume},afade=t=in:d=0.6,afade=t=out:st={fade_st:.3f}:d=1.8[mu]"
            )
            fc.append("[mu][sc]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=350:makeup=1[duck]")
            mix = ["[vo1]", "[duck]"]
        else:
            mix = ["[vo]"]
        if args.ambient > 0:
            mix.append("[0:a]")
        fc.append(
            f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=first,"
            f"loudnorm=I={args.lufs}:TP=-1.5:LRA=11,aresample=48000[aout]"
        )
        if not args.no_captions:
            fontsdir = f":fontsdir='{args.fontsdir}'" if args.fontsdir else ""
            fc.append(f"[0:v]ass='{ass.as_posix()}'{fontsdir}[vcap]")
        else:
            fc.append("[0:v]null[vcap]")
        if titles:
            # chữ lớn (tiêu đề, mốc thời gian…) từ "titles" trong plan.json, vẽ đè lên phụ đề
            tass = work / "titles.ass"
            write_title_ass(tass, titles, args)
            tfd = args.fontsdir or (str(SKILL_FONTS) if SKILL_FONTS.is_dir() else "")
            tfd = f":fontsdir='{tfd}'" if tfd else ""
            fc.append(f"[vcap]ass='{tass.as_posix()}'{tfd}[vout]")
        else:
            fc.append("[vcap]null[vout]")
        vchain = "[vout]"
        cmd = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(fc),
               "-map", vchain, "-map", "[aout]", "-t", f"{end:.3f}",
               "-c:v", "libx264", "-preset", args.preset, "-crf", str(args.crf), "-profile:v", "high",
               "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k",
               "-movflags", "+faststart", str(out)]
        log("đang ghép phụ đề, nhạc và xuất file...")
        run(cmd)
    finally:
        if args.keep_temp:
            log(f"giữ file tạm ở {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)
    mi = media_info(out)
    log(f"XONG: {out} ({mi['duration']:.1f}s, {mi.get('width')}x{mi.get('height')}, {len(plan)} shot)")
    if args.preview:
        prev = out.with_suffix(".preview.jpg")
        n = 8
        step = mi["duration"] / n
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out), "-vf",
                        f"fps=1/{step:.3f},scale=270:-2,tile={n}x1", "-frames:v", "1", str(prev)])
        log(f"ảnh xem trước: {prev}")


# --------------------------------------------------------------------------- montage (chỉ nhạc)
SKILL_FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"


def write_title_ass(path: Path, titles: list[dict], a) -> None:
    """titles: [{text, start, end, pos: 'top'|'center'|'bottom'}]; '|' trong text = xuống dòng."""
    base = hex_to_ass(a.title_color)
    accent = hex_to_ass(a.title_accent)
    head = (
        "[Script Info]\nScriptType: v4.00+\nWrapStyle: 0\nScaledBorderAndShadow: yes\n"
        f"PlayResX: {W}\nPlayResY: {H}\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: T,{a.title_font},{a.title_size},{base},{base},&H00202020,&H78000000,"
        f"-1,0,0,0,100,100,1,0,1,{a.title_outline},4,5,60,60,0,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    ys = {"top": int(H * 0.24), "center": int(H * 0.45), "bottom": int(H * 0.72)}
    lines = []
    for t in titles:
        y = ys.get(t.get("pos", "top"), ys["top"])
        parts = [ass_escape(x.strip()) for x in t["text"].split("|")]
        # dòng 2 trở đi dùng màu nhấn, nhỏ hơn chút
        body = parts[0]
        for extra in parts[1:]:
            body += r"\N{\c" + accent + r"\fscx92\fscy92}" + extra + r"{\c" + base + r"\fscx100\fscy100}"
        intro = (r"{\an5\pos(%d,%d)\fad(450,450)\fscx80\fscy80\t(0,380,\fscx104\fscy104)"
                 r"\t(380,560,\fscx100\fscy100)}" % (W // 2, y))
        lines.append(f"Dialogue: 0,{ass_time(t['start'])},{ass_time(t['end'])},T,,0,0,0,,{intro}{body}")
    path.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")


def cmd_montage(args) -> None:
    plan_path = Path(args.plan)
    cfg = json.loads(plan_path.read_text(encoding="utf-8"))
    shots = cfg["shots"]
    if not shots:
        die("plan không có shot nào")
    clips_dir = Path(args.clips)
    infos = {}
    for sh in shots:
        if sh["clip"] not in infos:
            cp = clips_dir / sh["clip"]
            if not cp.exists():
                die(f"không thấy clip {cp}")
            infos[sh["clip"]] = media_info(cp)
    T = max(0.0, args.xfade)
    durs = [float(sh["duration"]) for sh in shots]
    total = sum(durs)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="montage_"))
    try:
        segs = []
        for k, sh in enumerate(shots):
            d = durs[k] + (T if k < len(shots) - 1 else 0)
            seg = work / f"s{k:02d}.mov"
            log(f"shot {k + 1}/{len(shots)}: {sh['clip']} @{float(sh.get('start', 0)):.1f}s, {durs[k]:.2f}s")
            render_shot(clips_dir / sh["clip"], infos[sh["clip"]], float(sh.get("start", 0)), d, seg, args,
                        ambient=args.ambient > 0)
            segs.append(seg)
        # ghép có chuyển cảnh mềm
        inputs = []
        for sgm in segs:
            inputs += ["-i", str(sgm)]
        fc = []
        if len(segs) == 1 or T == 0:
            fc.append("".join(f"[{i}:v][{i}:a]" for i in range(len(segs)))
                      + f"concat=n={len(segs)}:v=1:a=1[v][amb]")
        else:
            prev, aprev, off = "[0:v]", "[0:a]", 0.0
            for i in range(1, len(segs)):
                off += durs[i - 1]
                trans = args.transition
                fc.append(f"{prev}[{i}:v]xfade=transition={trans}:duration={T:.3f}:offset={off - T * 0:.3f}[v{i}]")
                fc.append(f"{aprev}[{i}:a]acrossfade=d={T:.3f}[a{i}]")
                prev, aprev = f"[v{i}]", f"[a{i}]"
            fc.append(f"{prev}null[v]")
            fc.append(f"{aprev}anull[amb]")
        vlabel = "[v]"
        titles = cfg.get("titles", [])
        if titles:
            ass = work / "titles.ass"
            write_title_ass(ass, titles, args)
            fontsdir = args.fontsdir or (str(SKILL_FONTS) if SKILL_FONTS.is_dir() else "")
            fd = f":fontsdir='{fontsdir}'" if fontsdir else ""
            fc.append(f"[v]ass='{ass.as_posix()}'{fd}[vt]")
            vlabel = "[vt]"
        n = len(segs)
        mix = []
        if args.music:
            inputs += ["-stream_loop", "-1", "-i", str(args.music)]
            fc.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{total:.3f},"
                      f"volume={args.music_volume},afade=t=in:d=0.3,afade=t=out:st={max(0, total - 1.5):.3f}:d=1.5[mu]")
            mix.append("[mu]")
        if args.ambient > 0:
            mix.append("[amb]")
        else:
            fc.append("[amb]anullsink")
        if mix:
            fc.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=longest,"
                      f"atrim=0:{total:.3f},loudnorm=I={args.lufs}:TP=-1.5:LRA=11,aresample=48000[aout]")
            amap = ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
        else:
            amap = ["-an"]
        fc.append(f"{vlabel}trim=0:{total:.3f},setpts=PTS-STARTPTS,fade=t=out:st={max(0, total - 0.5):.3f}:d=0.5[vo]")
        cmd = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(fc),
               "-map", "[vo]", *amap, "-t", f"{total:.3f}",
               "-c:v", "libx264", "-preset", args.preset, "-crf", str(args.crf), "-profile:v", "high",
               "-pix_fmt", "yuv420p", "-r", str(FPS), "-movflags", "+faststart", str(out)]
        log("đang ghép chuyển cảnh, chữ, nhạc và xuất file...")
        run(cmd)
    finally:
        if args.keep_temp:
            log(f"giữ file tạm ở {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)
    mi = media_info(out)
    log(f"XONG: {out} ({mi['duration']:.1f}s, {mi.get('width')}x{mi.get('height')}, {len(shots)} shot)")


# --------------------------------------------------------------------------- CLI
def add_shot_args(p):
    p.add_argument("--max-shot", type=float, default=3.0, help="độ dài lời đọc tối đa mỗi cảnh (giây), mặc định 3.0")
    p.add_argument("--min-shot", type=float, default=0.9, help="độ dài tối thiểu mỗi cảnh (giây)")
    p.add_argument("--tail", type=float, default=0.6, help="giữ hình thêm sau câu cuối (giây)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("voice", help="kịch bản -> giọng đọc AI + words.json")
    p.add_argument("script", help="file .txt chứa kịch bản")
    p.add_argument("-o", "--out", default="voice.mp3")
    p.add_argument("--words", help="file words.json (mặc định cạnh file âm thanh)")
    p.add_argument("--voice", default="nu", help="nu | nam | tên giọng edge-tts bất kỳ (mặc định: nu)")
    p.add_argument("--rate", default="+8%", help="tốc độ đọc, vd +0%%, +10%%, -5%% (mặc định +8%%)")
    p.add_argument("--pitch", default="+0Hz")
    p.add_argument("--volume", default="+0%")
    p.set_defaults(fn=cmd_voice)

    p = sub.add_parser("transcribe", help="file thu âm -> words.json (Whisper)")
    p.add_argument("audio")
    p.add_argument("-o", "--out")
    p.add_argument("--script", help="kịch bản gốc (nếu có) để sửa chính tả phụ đề")
    p.add_argument("--model", default="small", help="tiny|base|small|medium (mặc định small)")
    p.add_argument("--lang", default="vi")
    p.set_defaults(fn=cmd_transcribe)

    p = sub.add_parser("inspect", help="liệt kê clip + ảnh xem trước")
    p.add_argument("clips", help="thư mục chứa clip POV")
    p.add_argument("--sheets", help="thư mục ghi ảnh xem trước (6 khung/clip)")
    p.set_defaults(fn=cmd_inspect)

    p = sub.add_parser("plan", help="chia shot + gán clip tự động -> plan.json")
    p.add_argument("--voice", required=True)
    p.add_argument("--words", required=True)
    p.add_argument("--clips", required=True)
    p.add_argument("-o", "--out", default="plan.json")
    add_shot_args(p)
    p.set_defaults(fn=cmd_plan)

    p = sub.add_parser("build", help="dựng video cuối")
    p.add_argument("--voice", required=True, help="file giọng đọc (AI hoặc tự thu)")
    p.add_argument("--words", required=True, help="words.json từ lệnh voice/transcribe")
    p.add_argument("--clips", required=True, help="thư mục clip POV")
    p.add_argument("--plan", help="plan.json (nếu bỏ trống: gán clip tự động theo thứ tự tên file)")
    p.add_argument("--music", help="nhạc nền (mp3/wav/m4a), tự lặp và tự giảm khi có giọng")
    p.add_argument("--music-volume", type=float, default=0.22)
    p.add_argument("--ambient", type=float, default=0.0, help="giữ tiếng gốc của clip, 0-1 (vd 0.12)")
    p.add_argument("--fit", choices=["cover", "blur"], default="cover",
                   help="cover: cắt kín khung dọc; blur: clip ngang đặt giữa nền mờ")
    p.add_argument("--zoom", type=float, default=0.05, help="zoom chậm mỗi cảnh, 0 để tắt")
    p.add_argument("--grade", choices=["none", "warm", "cool", "vivid"], default="none")
    p.add_argument("--font", default="Inter Black")
    p.add_argument("--fontsdir", help="thư mục font riêng (.ttf/.otf)")
    p.add_argument("--font-size", type=int, default=88)
    p.add_argument("--outline", type=int, default=7)
    p.add_argument("--text-color", default="#FFFFFF")
    p.add_argument("--highlight", default="#FFE14D", help="màu chữ đang đọc")
    p.add_argument("--no-highlight", action="store_true")
    p.add_argument("--pop", action="store_true", default=True)
    p.add_argument("--no-pop", dest="pop", action="store_false")
    p.add_argument("--upper", action="store_true", help="phụ đề viết hoa")
    p.add_argument("--max-words", type=int, default=4)
    p.add_argument("--max-chars", type=int, default=22)
    p.add_argument("--caption-y", type=int, default=620, help="khoảng cách phụ đề tới đáy khung (px)")
    p.add_argument("--no-captions", action="store_true")
    p.add_argument("--keep-ass", action="store_true", help="lưu file phụ đề .ass cạnh video")
    p.add_argument("--title-font", default="Baloo 2", help='font cho "titles" trong plan.json')
    p.add_argument("--title-size", type=int, default=132)
    p.add_argument("--title-outline", type=int, default=8)
    p.add_argument("--title-color", default="#FFFFFF")
    p.add_argument("--title-accent", default="#FFD166")
    p.add_argument("--lufs", type=float, default=-14.0, help="độ lớn âm thanh chuẩn mạng xã hội")
    p.add_argument("--crf", type=int, default=19)
    p.add_argument("--preset", default="medium")
    p.add_argument("--preview", action="store_true", help="xuất thêm ảnh xem trước 8 khung")
    p.add_argument("--keep-temp", action="store_true")
    p.add_argument("-o", "--out", default="output/reel.mp4")
    add_shot_args(p)
    p.set_defaults(fn=cmd_build)

    p = sub.add_parser("montage", help="dựng video chỉ có nhạc (không giọng đọc) từ plan.json")
    p.add_argument("--plan", required=True,
                   help='JSON: {"shots":[{"clip","start","duration"}], "titles":[{"text","start","end","pos"}]}')
    p.add_argument("--clips", required=True)
    p.add_argument("--music", help="nhạc nền (hoặc tạo bằng gen_music.py)")
    p.add_argument("--music-volume", type=float, default=1.0)
    p.add_argument("--ambient", type=float, default=0.0, help="giữ tiếng gốc của clip, 0-1")
    p.add_argument("--xfade", type=float, default=0.35, help="độ dài chuyển cảnh mềm (giây), 0 = cắt thẳng")
    p.add_argument("--transition", default="fade", help="fade | smoothleft | smoothup | circleopen | dissolve ...")
    p.add_argument("--fit", choices=["cover", "blur"], default="cover")
    p.add_argument("--zoom", type=float, default=0.04)
    p.add_argument("--grade", choices=["none", "warm", "cool", "vivid"], default="warm")
    p.add_argument("--title-font", default="Baloo 2")
    p.add_argument("--title-size", type=int, default=132)
    p.add_argument("--title-outline", type=int, default=8)
    p.add_argument("--title-color", default="#FFFFFF")
    p.add_argument("--title-accent", default="#FFD166")
    p.add_argument("--fontsdir")
    p.add_argument("--lufs", type=float, default=-14.0)
    p.add_argument("--crf", type=int, default=19)
    p.add_argument("--preset", default="medium")
    p.add_argument("--keep-temp", action="store_true")
    p.add_argument("-o", "--out", default="output/montage.mp4")
    p.set_defaults(fn=cmd_montage)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
