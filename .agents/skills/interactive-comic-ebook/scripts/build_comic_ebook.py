"""
Universal Builder for Special-Education High-DPI Dynamic-Focus Interactive Comic E-Books.
Usage:
    py build_comic_ebook.py --config lesson_config.json [--qa-only]
"""
import argparse
import asyncio
import base64
import json
import subprocess
from pathlib import Path

import cv2
import edge_tts
import fitz
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
SR = 48000

# Standard 6-panel 2x3 text origins for 896x1200 comic pages (scaled proportionally if image differs)
STD_W, STD_H = 896.0, 1200.0
SLOT_ORIGINS_STD = [
    (69, 65),
    (482, 65),
    (60, 432),
    (472, 432),
    (60, 815),
    (472, 815),
]


def load_page_image(pg_cfg: dict, work_dir: Path) -> Image.Image:
    if pg_cfg.get("image"):
        return Image.open(pg_cfg["image"]).convert("RGB")
    if pg_cfg.get("pdf"):
        doc = fitz.open(pg_cfg["pdf"])
        page = doc[int(pg_cfg.get("pdfPage", pg_cfg["page"])) - 1]
        imgs = page.get_images(full=True)
        if imgs:
            xref = imgs[0][0]
            base_img = doc.extract_image(xref)
            raw_path = work_dir / f"extracted_p{pg_cfg['page']}.{base_img['ext']}"
            raw_path.write_bytes(base_img["image"])
            return Image.open(raw_path).convert("RGB")
        pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0))
        return Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    raise ValueError(f"Page {pg_cfg['page']} requires either 'image' or 'pdf' field.")


def detect_panels_auto(img_rgb: np.ndarray, expected: int = 6):
    gray = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2GRAY)
    mask = (gray < 245).astype(np.uint8) * 255
    closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)))
    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    min_dim = min(img_rgb.shape[0], img_rgb.shape[1]) * 0.18
    boxes = [list(cv2.boundingRect(c)) for c in contours if cv2.boundingRect(c)[2] > min_dim and cv2.boundingRect(c)[3] > min_dim]
    row_step = max(80, img_rgb.shape[0] // 10)
    boxes.sort(key=lambda b: (b[1] // row_step, b[0]))
    if len(boxes) != expected:
        raise RuntimeError(f"Auto panel detection found {len(boxes)} boxes (expected {expected}). Provide explicit 'box' per panel in config.")
    return boxes


def upscale_2x_hd(orig_pil: Image.Image, out_path: Path, force: bool = False) -> Path:
    if out_path.exists() and not force:
        return out_path
    arr = np.array(orig_pil)
    clean = cv2.bilateralFilter(arr, d=5, sigmaColor=18, sigmaSpace=18)
    # Only upscale if width < 1600 so already-4K images aren't bloated
    target_w = orig_pil.width * 2 if orig_pil.width < 1600 else orig_pil.width
    target_h = orig_pil.height * 2 if orig_pil.width < 1600 else orig_pil.height
    up = Image.fromarray(clean, mode="RGB").resize((target_w, target_h), Image.Resampling.LANCZOS)
    up = up.filter(ImageFilter.UnsharpMask(radius=1.4, percent=75, threshold=3))
    up.save(out_path, quality=88, subsampling=0)
    return out_path


def resolve_panel_lines(img_w: int, img_h: int, box: list, slot_idx: int, raw_lines: list):
    sx, sy = img_w / STD_W, img_h / STD_H
    bx, by, bw, bh = box
    if slot_idx < len(SLOT_ORIGINS_STD):
        x_left = int(round(SLOT_ORIGINS_STD[slot_idx][0] * sx))
        y_start = int(round(SLOT_ORIGINS_STD[slot_idx][1] * sy))
    else:
        x_left = bx + int(bw * 0.05)
        y_start = by + int(bh * 0.05)

    resolved = []
    for li, item in enumerate(raw_lines):
        if isinstance(item, dict) and "rect" in item:
            resolved.append({"text": item["text"], "rect": list(item["rect"])})
            continue
        ltxt = item["text"] if isinstance(item, dict) else str(item)
        ly1 = int(round(y_start + li * 32 * sy))
        ly2 = int(round(ly1 + 26 * sy))
        char_w = (26.8 if len(ltxt) >= 14 else 29.6) * sx
        est_w = sum((char_w * 0.82 if ch in "，。、：「」！？" else char_w) for ch in ltxt)
        lx1 = x_left
        lx2 = min(bx + bw - int(10 * sx), int(round(lx1 + est_w)))
        resolved.append({"text": ltxt, "rect": [lx1, ly1, lx2, ly2]})

    ax1 = max(bx + 6, min(ln["rect"][0] for ln in resolved) - int(10 * sx))
    ay1 = max(by + 6, min(ln["rect"][1] for ln in resolved) - int(9 * sy))
    ax2 = min(bx + bw - 6, max(ln["rect"][2] for ln in resolved) + int(12 * sx))
    ay2 = min(by + bh - 6, max(ln["rect"][3] for ln in resolved) + int(9 * sy))
    return resolved, [ax1, ay1, ax2, ay2]


async def synth_one(text: str, out_mp3: Path, out_json: Path, voice: str, rate: str):
    if out_mp3.exists() and out_json.exists():
        return json.loads(out_json.read_text(encoding="utf-8"))
    comm = edge_tts.Communicate(text, voice=voice, rate=rate, boundary="WordBoundary")
    words = []
    buf = bytearray()
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            buf.extend(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            words.append({
                "text": chunk["text"],
                "start": chunk["offset"] / 1e7,
                "duration": chunk["duration"] / 1e7,
            })
    out_mp3.write_bytes(bytes(buf))
    out_json.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    return words


def align_words(text: str, words: list):
    spans = []
    pos = 0
    for w in words:
        tok = w["text"].strip()
        if not tok:
            continue
        idx = text.find(tok, pos)
        if idx == -1:
            idx = text.find(tok)
        if idx != -1:
            spans.append({
                "start_char": idx,
                "end_char": idx + len(tok),
                "start_t": w["start"],
                "end_t": w["start"] + w["duration"],
                "token": tok,
            })
            pos = idx + len(tok)
    return spans


def load_pcm(mp3_path: Path) -> np.ndarray:
    r = subprocess.run(
        [FFMPEG, "-y", "-i", str(mp3_path), "-f", "f32le", "-acodec", "pcm_f32le", "-ac", "1", "-ar", str(SR), "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
    )
    return np.frombuffer(r.stdout, dtype=np.float32)


async def run_build(cfg: dict, qa_only: bool = False):
    work_dir = Path(cfg.get("workDir", "./_comic_work"))
    work_dir.mkdir(parents=True, exist_ok=True)
    qa_dir = work_dir / "qa_verify"
    qa_dir.mkdir(exist_ok=True)
    clips_dir = work_dir / "tts_clips"
    clips_dir.mkdir(exist_ok=True)

    voice = cfg.get("voice", "zh-TW-HsiaoChenNeural")
    rate = cfg.get("rate", "-20%")
    base_speed = float(cfg.get("baseSpeedNumber", 0.8))

    # 1. Load pages, detect panels/lines, emit QA overlays, and upscale 2x HD
    pages_meta = []
    pages_b64 = {}
    global_idx = 0
    ref_w, ref_h = None, None

    for pg in cfg["pages"]:
        pnum = int(pg["page"])
        orig_pil = load_page_image(pg, work_dir)
        iw, ih = orig_pil.size
        if ref_w is None:
            ref_w, ref_h = iw, ih

        auto_boxes = None
        if any("box" not in p for p in pg["panels"]):
            auto_boxes = detect_panels_auto(np.array(orig_pil), expected=len(pg["panels"]))

        ov = Image.new("RGBA", (iw, ih), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)

        pg_panels = []
        for idx, p in enumerate(pg["panels"]):
            global_idx += 1
            box = p.get("box", auto_boxes[idx])
            lines_res, spotA = resolve_panel_lines(iw, ih, box, idx, p["lines"])
            if "spotA" in p:
                spotA = p["spotA"]
            spots = p.get("spots") or [{"t": 0.0, "oval": [box[0] + box[2] // 2, box[1] + int(box[3] * 0.62), int(box[2] * 0.38), int(box[3] * 0.32)]}]

            # Draw QA verification overlay
            for ln in lines_res:
                d.rectangle(ln["rect"], fill=(255, 235, 59, 120), outline=(230, 81, 0, 230), width=2)
            d.rounded_rectangle(spotA, radius=8, outline=(0, 188, 212, 220), width=2)
            colors = [(0, 210, 255, 225), (255, 152, 0, 230), (255, 64, 129, 230)]
            seen = []
            for sp in spots:
                if sp["oval"] not in seen:
                    seen.append(sp["oval"])
            for si, (cx, cy, rx, ry) in enumerate(seen):
                d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=colors[min(si, 2)], width=3)

            pg_panels.append({
                "id": global_idx,
                "page": pnum,
                "localIdx": idx + 1,
                "label": p["label"],
                "title": p.get("title", p["label"]),
                "text": p["text"],
                "box": box,
                "lines": lines_res,
                "spotA": spotA,
                "spots": spots,
                "fx": p.get("fx", "sparkle_warm"),
                "postPad": float(p.get("postPad", 0.95)),
            })

        qa_path = qa_dir / f"debug_p{pnum}_verify.png"
        Image.alpha_composite(orig_pil.convert("RGBA"), ov).convert("RGB").save(qa_path)
        print(f"[QA] Saved {qa_path}", flush=True)

        if not qa_only:
            hd_path = upscale_2x_hd(orig_pil, work_dir / f"page_{pnum:02d}_2x_hd.jpg")
            pages_b64[str(pnum)] = "data:image/jpeg;base64," + base64.b64encode(hd_path.read_bytes()).decode("ascii")

        pages_meta.append({"page": pnum, "title": pg.get("title", f"第 {pnum} 頁"), "panels": pg_panels})

    if qa_only:
        print("[QA-ONLY] Verification images generated. Inspect debug_p*_verify.png before final build.")
        return

    # 2. Synthesize 0.8x narration concurrently
    sem = asyncio.Semaphore(5)
    async def tts_job(p):
        async with sem:
            gid = p["id"]
            mp3 = clips_dir / f"panel_{gid:02d}.mp3"
            js = clips_dir / f"panel_{gid:02d}.json"
            words = await synth_one(p["text"], mp3, js, voice, rate)
            return gid, words

    all_tasks = [tts_job(p) for pg in pages_meta for p in pg["panels"]]
    word_map = dict(await asyncio.gather(*all_tasks))
    print(f"[TTS] Synthesized / cached {len(word_map)} panels ({voice}, rate={rate})", flush=True)

    # 3. Assemble continuous normalized MP3 + exact timeline
    chunks = []
    t_cursor = 0.0
    lead_open = 0.40
    chunks.append(np.zeros(int(lead_open * SR), dtype=np.float32))
    t_cursor += lead_open

    pages_out = []
    panels_flat = []

    for pg in pages_meta:
        pnum = pg["page"]
        pg_start = t_cursor
        for idx, p in enumerate(pg["panels"]):
            gid = p["id"]
            pcm = load_pcm(clips_dir / f"panel_{gid:02d}.mp3")
            dur = len(pcm) / SR
            pre_pad = 0.85 if (pnum > 1 and idx == 0) else (0.25 if idx == 0 else 0.52)
            post_pad = p["postPad"]

            seg_start = t_cursor
            speech_start = seg_start + pre_pad
            speech_end = speech_start + dur
            seg_end = speech_end + post_pad

            spans = align_words(p["text"], word_map[gid])
            abs_spans = [{
                "s": sp["start_char"], "e": sp["end_char"],
                "t0": round(speech_start + sp["start_t"], 3),
                "t1": round(speech_start + sp["end_t"], 3),
                "w": sp["token"],
            } for sp in spans]

            full_txt = p["text"]
            c_cur = 0
            lines_timed = []
            for ln in p["lines"]:
                ltxt = ln["text"]
                c0 = full_txt.find(ltxt, c_cur)
                if c0 == -1:
                    c0 = c_cur
                c1 = c0 + len(ltxt)
                c_cur = c1
                l_spans = [sp for sp in abs_spans if sp["e"] > c0 and sp["s"] < c1]
                lt0 = l_spans[0]["t0"] if l_spans else round(speech_start, 3)
                lt1 = l_spans[-1]["t1"] if l_spans else round(speech_end, 3)
                pts = []
                for sp in l_spans:
                    r0 = max(0.0, (sp["s"] - c0) / max(1, len(ltxt)))
                    r1 = min(1.0, (sp["e"] - c0) / max(1, len(ltxt)))
                    pts.append([sp["t0"], round(r0, 4)])
                    pts.append([sp["t1"], round(r1, 4)])
                if pts and pts[-1][1] < 1.0:
                    pts.append([round(lt1 + 0.08, 3), 1.0])
                lines_timed.append({
                    "text": ltxt, "rect": ln["rect"],
                    "t0": lt0, "t1": round(lt1 + 0.08, 3), "pts": pts,
                })

            panels_flat.append({
                "id": gid, "page": pnum, "localIdx": p["localIdx"],
                "label": p["label"], "title": p["title"], "text": full_txt,
                "box": p["box"], "spotA": p["spotA"], "spotFrames": p["spots"],
                "fx": p["fx"],
                "segStart": round(seg_start, 3), "speechStart": round(speech_start, 3),
                "speechEnd": round(speech_end, 3), "segEnd": round(seg_end, 3),
                "lines": lines_timed, "spans": abs_spans,
            })

            chunks.append(np.zeros(int(pre_pad * SR), dtype=np.float32))
            chunks.append(pcm)
            chunks.append(np.zeros(int(post_pad * SR), dtype=np.float32))
            t_cursor = seg_end

        pages_out.append({"page": pnum, "title": pg["title"], "start": round(pg_start, 3), "end": round(t_cursor, 3)})

    chunks.append(np.zeros(int(1.2 * SR), dtype=np.float32))
    total_dur = t_cursor + 1.2

    full_pcm = np.concatenate(chunks)
    peak = float(np.max(np.abs(full_pcm)))
    if peak > 1e-6:
        full_pcm = full_pcm * (0.86 / peak)

    master_mp3 = work_dir / "master_audio.mp3"
    pcm16 = np.clip(full_pcm * 32767.0, -32768, 32767).astype(np.int16)
    subprocess.run(
        [FFMPEG, "-y", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", "libmp3lame", "-b:a", "64k", str(master_mp3)],
        input=pcm16.tobytes(), stderr=subprocess.PIPE, check=True,
    )

    timeline_obj = {
        "lessonTitle": cfg["lessonTitle"],
        "shortTitle": cfg.get("shortTitle", cfg["lessonTitle"]),
        "badgeText": cfg.get("badgeText", f"國中特教國文・互動動態繪本"),
        "baseSpeed": base_speed,
        "imgW": ref_w, "imgH": ref_h,
        "duration": round(total_dur, 3),
        "pages": pages_out,
        "panels": panels_flat,
    }
    (work_dir / "timeline.json").write_text(json.dumps(timeline_obj, ensure_ascii=False, indent=2), encoding="utf-8")

    # 4. Load HTML template from sibling template file and populate
    tpl_path = Path(__file__).parent / "ebook_template.html"
    tpl = tpl_path.read_text(encoding="utf-8")
    dur_str = f"{int(total_dur // 60):02d}:{int(total_dur % 60):02d}"
    n_pages = len(pages_out)
    n_panels = len(panels_flat)

    html_out = (
        tpl
        .replace("__PAGE_TITLE__", f"{cfg['lessonTitle']}｜高畫質動態聚焦互動繪本")
        .replace("__BADGE_TEXT__", timeline_obj["badgeText"])
        .replace("__SHORT_TITLE__", timeline_obj["shortTitle"])
        .replace("__SPLASH_SUB__", f"全課 {n_pages} 頁（共 {n_panels} 格漫畫）｜高 DPI 原畫直繪＋語音同步動態聚焦")
        .replace("__DURATION_STR__", dur_str)
        .replace("__BASE_SPEED_STR__", f"{base_speed:g}")
        .replace("__N_PAGES__", str(n_pages))
        .replace("__N_PANELS__", str(n_panels))
        .replace("__AUDIO_B64__", base64.b64encode(master_mp3.read_bytes()).decode("ascii"))
        .replace("__TIMELINE_JSON__", json.dumps(timeline_obj, ensure_ascii=False))
        .replace("__PAGES_B64_JSON__", json.dumps(pages_b64, ensure_ascii=False))
    )

    out_html = Path(cfg["outputHtml"])
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(html_out, encoding="utf-8")
    print(f"[DONE] Built {out_html} ({out_html.stat().st_size / (1024 * 1024):.2f} MB | {n_pages} pages, {n_panels} panels, {dur_str})", flush=True)


def main():
    ap = argparse.ArgumentParser(description="Build Special-Ed High-DPI Dynamic-Focus Interactive Comic E-Book HTML")
    ap.add_argument("--config", required=True, help="Path to lesson_config.json")
    ap.add_argument("--qa-only", action="store_true", help="Only generate debug_p*_verify.png alignment overlays")
    args = ap.parse_args()
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    asyncio.run(run_build(cfg, qa_only=args.qa_only))


if __name__ == "__main__":
    main()
