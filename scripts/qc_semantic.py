# -*- coding: utf-8 -*-
"""
语义核对  qc_semantic.py

技术检（h3qc）只看帧数、响度、接缝差异，画面里「吉他只剩琴头」「凭空长出一只手」
它一律给满分。这一层专门把该看的帧摆出来，只问三个问题。

用法：
    python qc_semantic.py 成片.mp4 --json 分镜.json
    python qc_semantic.py 成片.mp4 --json 分镜.json --out 成片/核对

产出：
    semantic_sheet.jpg       每段 3 帧（段首/段中/段尾）× N 段，一张表看完
    semantic_checklist.txt   每段三问 + 本段该有的道具/人数

它不自动判对错——语义判断给不出可靠的退出码。规矩是：这张表不看，就不许说成片过了。
"""
import os
import re
import sys
import json
import glob
import argparse
import subprocess

sys.stdout.reconfigure(encoding="utf-8")

def _which(name):
    """按 PATH 找可执行（Windows 补 .exe）。找不到返回 None。"""
    exe = name + (".exe" if os.name == "nt" else "")
    for d in (os.environ.get("PATH") or "").split(os.pathsep):
        if not d:
            continue
        p = os.path.join(d, exe)
        if os.path.isfile(p):
            return p
    return None


# 解析顺序：环境变量 → PATH → 绘世自带（Windows 老环境）→ 报错说清楚（V2.6.2）
FFDIR = r"D:\comfyui_V10.3_整合版（绘世）\.ext\Library\bin"
FFMPEG = (os.environ.get("WINLY_FFMPEG") or _which("ffmpeg")
          or os.path.join(FFDIR, "ffmpeg.exe"))
FFPROBE = (os.environ.get("WINLY_FFPROBE") or _which("ffprobe")
           or os.path.join(FFDIR, "ffprobe.exe"))
if not os.path.exists(FFMPEG):
    alt = os.environ.get("WINLY_FFMPEG") or r"D:\comfyui_V10.3_整合版（绘世）\python\ffmpeg.exe"
    if os.path.exists(alt):
        FFMPEG = alt
        FFPROBE = os.path.join(os.path.dirname(alt),
                               "ffprobe" + (".exe" if os.name == "nt" else ""))
if not os.path.exists(FFMPEG):
    sys.exit("× 找不到 ffmpeg：设 WINLY_FFMPEG 指向它，或装 ffmpeg（Linux: sudo apt install ffmpeg）")

FPS = 24.0
COL_W = 384  # 每格宽度


def legal_frames(seconds):
    f = round(float(seconds) * FPS)
    return round((f - 5) / 17.0) * 17 + 5


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout + p.stderr)


def probe_duration(path):
    rc, out = run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                   "-of", "default=nw=1:nk=1", path])
    m = re.search(r"(\d+\.?\d*)", out or "")
    return float(m.group(1)) if m else 0.0


def grab(video, t, out):
    rc, log = run([FFMPEG, "-y", "-v", "error", "-ss", "%.3f" % t, "-i", video,
                   "-frames:v", "1", "-vf", "scale=%d:-2" % COL_W, out])
    return rc == 0 and os.path.exists(out)


def hstack(files, out):
    args = [FFMPEG, "-y", "-v", "error"]
    for f in files:
        args += ["-i", f]
    args += ["-filter_complex", "hstack=%d" % len(files), out]
    rc, log = run(args)
    return rc == 0 and os.path.exists(out)


def vstack(files, out):
    args = [FFMPEG, "-y", "-v", "error"]
    for f in files:
        args += ["-i", f]
    args += ["-filter_complex", "vstack=%d" % len(files), out]
    rc, log = run(args)
    return rc == 0 and os.path.exists(out)


def prop_names(doc):
    out = []
    for p in (doc.get("props") or []):
        nm = (p.get("name") or "").strip()
        if nm:
            out.append(re.sub(r"^(the|a|an)\s+", "", nm, flags=re.I))
    return out


ENV_WORDS = ("classroom", "room", "scene", "street", "office", "house", "hall",
             "kitchen", "corridor", "bedroom", "living", "shop", "store", "park",
             "school", "hospital", "temple", "yard", "alley", "courtyard", "workshop")


def people(doc):
    """数人。场景常以 type=Subject + sid=Sx 混在里面，得排掉。"""
    n = 0
    for s in (doc.get("subjects") or []):
        if (s.get("type") or "Subject") != "Subject":
            continue
        if (s.get("role") or "").lower() == "environment":
            continue
        nm = (s.get("name") or "").lower()
        if any(w in nm for w in ENV_WORDS):
            continue
        n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--json", required=True, help="分镜 v3 稿（用来切段、取道具与人数）")
    ap.add_argument("--out", default="", help="输出目录，默认放成片旁边")
    a = ap.parse_args()

    if not os.path.exists(a.video):
        print("× 成片不存在：%s" % a.video)
        sys.exit(2)
    doc = json.load(open(a.json, encoding="utf-8"))
    shots = doc.get("shots") or []
    if not shots:
        print("× 分镜稿里没有 shots")
        sys.exit(2)

    out_dir = a.out or os.path.join(os.path.dirname(a.video), "_核对")
    os.makedirs(out_dir, exist_ok=True)
    for f in glob.glob(os.path.join(out_dir, "*.png")):
        os.remove(f)

    props = prop_names(doc)
    n_people = people(doc)

    rows = []
    checklist = []
    cursor = 0.0
    vdur = probe_duration(a.video) or 1e9
    for i, sh in enumerate(shots, 1):
        dur = legal_frames(sh.get("seconds") or 0) / FPS
        t0 = min(cursor + 0.35, vdur - 0.5)
        t1 = min(cursor + dur - 0.35, vdur - 0.1)
        tm = (t0 + t1) / 2.0
        frames = []
        for k, t in enumerate((t0, tm, t1)):
            fp = os.path.join(out_dir, "seg%02d_%d.png" % (i, k))
            if grab(a.video, t, fp):
                frames.append(fp)
        if len(frames) == 3:
            row = os.path.join(out_dir, "row%02d.png" % i)
            if hstack(frames, row):
                rows.append(row)
        appears = sh.get("appears") or []
        p_here = [re.sub(r"^(the|a|an)\s+", "", p.get("name") or "", flags=re.I)
                  for p in (doc.get("props") or []) if p.get("tag") in appears]
        if not doc.get("props"):
            p_txt = "（全片没有 props 卡：正文里的道具都没立卡，外形与整件出框无从核对）"
        else:
            p_txt = "、".join(p_here) if p_here else "无"
        checklist.append(
            "段%-2d  %6.2f–%6.2f 秒  |  ①道具：%s ｜ 在不在、整件有没有出框  "
            "②手：画面里有几只、每条手臂接不接在肩上  ③人数：应为 %d 人"
            % (i, cursor, cursor + dur, p_txt, n_people))
        cursor += dur

    sheet = os.path.join(out_dir, "semantic_sheet.jpg")
    if rows:
        tmp = os.path.join(out_dir, "_vstack.png")
        if vstack(rows, tmp):
            run([FFMPEG, "-y", "-v", "error", "-i", tmp, "-q:v", "3", sheet])
            os.remove(tmp)
        for r in rows:
            try:
                os.remove(r)
            except OSError:
                pass

    txt = os.path.join(out_dir, "semantic_checklist.txt")
    with open(txt, "w", encoding="utf-8") as f:
        f.write("语义核对表 —— 每段三问，逐段打勾\n")
        f.write("=" * 78 + "\n")
        for line in checklist:
            f.write(line + "\n   [ ] 过   [ ] 要重渲\n")
        f.write("=" * 78 + "\n")
        f.write("三问的来源：13 秒吉他只剩琴头（道具被裁）、47 秒凭空长出第三只手（肢体无归属）。\n")
        f.write("技术检 8 项全过也拦不住这两类错——它们只在画面里。\n")

    print("\n" + "=" * 78)
    print("  语义核对 · %s" % os.path.basename(a.video))
    print("  %d 段 × 3 帧（段首/段中/段尾）" % len(shots))
    print("=" * 78)
    for line in checklist:
        print("  " + line)
    print("\n  表：%s" % sheet)
    print("  单：%s" % txt)
    print("\n  × 这张表不看，就不许说成片过了。语义这一层没有自动判据。")


if __name__ == "__main__":
    main()
