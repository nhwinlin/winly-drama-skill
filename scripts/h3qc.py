# -*- coding: utf-8 -*-
"""
H3 成片质检 + 台账  h3qc.py

用法：
    python h3qc.py 成片.mp4
    python h3qc.py 成片.mp4 --seams 8.0,16.0,24.0   # 指定接缝时间点，算帧差
    python h3qc.py 成片.mp4 --json 台账.json

技术检 8 项（过 / 不过 / 待看）：
    T1 帧数合规（链式 17kn+5：首段 17k+5，其余每段 17k）
    T2 分辨率 32 倍数
    T3 音轨存在
    T4 整体响度 −14±1 LUFS
    T5 真峰 ≤ −1 dBTP
    T6 无黑帧
    T7 无 1.5 秒以上定格（模型吞动作 / 卡死）
    T8 接缝帧差（给 --seams 才算；好缝 0.02–0.03，坏缝 0.08+）

技术检全过 ≠ 整体过。视觉检（景别、人物数、手、脸漂移）必须人眼或抽帧另做。
"""
import subprocess
import sys
import json
import os
import argparse
import re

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


# 解析顺序：环境变量 → PATH → 绘世自带（Windows 老环境）→ 报错说清楚
# V2.6.2：算力机跑 Linux，原先写死 D:\...\ffprobe.exe 一调就是 FileNotFoundError
FFDIR = r"D:\comfyui_V10.3_整合版（绘世）\.ext\Library\bin"
FFMPEG = (os.environ.get("WINLY_FFMPEG") or _which("ffmpeg")
          or os.path.join(FFDIR, "ffmpeg.exe"))
FFPROBE = (os.environ.get("WINLY_FFPROBE") or _which("ffprobe")
           or os.path.join(FFDIR, "ffprobe.exe"))

if not os.path.exists(FFPROBE):
    alt = os.environ.get("WINLY_FFMPEG") or r"D:\comfyui_V10.3_整合版（绘世）\python\ffmpeg.exe"
    if os.path.exists(alt):
        FFMPEG = alt
        FFPROBE = os.path.join(os.path.dirname(alt),
                               "ffprobe" + (".exe" if os.name == "nt" else ""))
if not os.path.exists(FFPROBE):
    sys.exit("× 找不到 ffprobe：设 WINLY_FFPROBE 指向它，或装 ffmpeg（Linux: sudo apt install ffmpeg）")


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.stdout + p.stderr


def probe(path):
    out = run([FFPROBE, "-v", "error", "-print_format", "json",
               "-show_format", "-show_streams", path])
    try:
        d = json.loads(out[out.index("{"):])
    except Exception:
        return None
    info = {"duration": 0.0, "width": 0, "height": 0, "fps": 0.0,
            "frames": 0, "has_audio": False, "vcodec": "", "acodec": ""}
    fmt = d.get("format") or {}
    info["duration"] = float(fmt.get("duration") or 0)
    for s in d.get("streams") or []:
        if s.get("codec_type") == "video" and not info["vcodec"]:
            info["vcodec"] = s.get("codec_name", "")
            info["width"] = int(s.get("width") or 0)
            info["height"] = int(s.get("height") or 0)
            fr = s.get("r_frame_rate") or "0/1"
            try:
                a, b = fr.split("/")
                info["fps"] = float(a) / float(b) if float(b) else 0.0
            except Exception:
                info["fps"] = 0.0
            info["frames"] = int(s.get("nb_frames") or 0)
            if not info["frames"] and info["fps"]:
                info["frames"] = round(info["duration"] * info["fps"])
        elif s.get("codec_type") == "audio":
            info["has_audio"] = True
            info["acodec"] = s.get("codec_name", "")
    return info


def loudness(path):
    out = run([FFMPEG, "-hide_banner", "-nostats", "-i", path,
               "-af", "loudnorm=I=-14:TP=-1:LRA=11:print_format=json", "-f", "null", "-"])
    i = out.rfind("{")
    j = out.rfind("}")
    if i < 0 or j < 0:
        return None
    try:
        d = json.loads(out[i:j + 1])
    except Exception:
        return None
    def f(k):
        try:
            return float(d.get(k))
        except Exception:
            return None
    return {"I": f("input_i"), "TP": f("input_tp"), "LRA": f("input_lra"),
            "thresh": f("input_thresh"), "offset": f("target_offset")}


def blackdetect(path):
    out = run([FFMPEG, "-hide_banner", "-nostats", "-i", path,
               "-vf", "blackdetect=d=0.1:pix_th=0.06", "-an", "-f", "null", "-"])
    segs = []
    for m in re.finditer(r"black_start:([\d.]+)\s+black_end:([\d.]+)\s+black_duration:([\d.]+)", out):
        segs.append(tuple(round(float(x), 2) for x in m.groups()))
    return segs


def freezedetect(path, noise=0.002, dur=1.5):
    out = run([FFMPEG, "-hide_banner", "-nostats", "-i", path,
               "-vf", "freezedetect=n=%s:d=%s" % (noise, dur), "-an", "-f", "null", "-"])
    segs = []
    cur = None
    for line in out.splitlines():
        m = re.search(r"freeze_start:\s*([\d.]+)", line)
        if m:
            cur = float(m.group(1))
        m = re.search(r"freeze_end:\s*([\d.]+)", line)
        if m and cur is not None:
            segs.append((round(cur, 2), round(float(m.group(1)), 2)))
            cur = None
    if cur is not None:
        segs.append((round(cur, 2), None))
    return segs


def frame_stats(path, t, fps=24.0):
    """取 t 时刻单帧：返回 (平均像素, 拉普拉斯方差=清晰度)。用于判接缝帧是否被糊。"""
    import numpy as np
    tmp = os.path.join(os.environ.get("TEMP", "."), "_h3qc_f%s" % abs(hash(t)))
    os.makedirs(tmp, exist_ok=True)
    raw = os.path.join(tmp, "f.raw")
    try:
        run([FFMPEG, "-y", "-hide_banner", "-nostats", "-ss", "%.4f" % max(0, t),
             "-i", path, "-frames:v", "1", "-pix_fmt", "gray",
             "-f", "rawvideo", raw])
        sz = os.path.getsize(raw)
        if sz == 0:
            return None
        h = None
        for cand in (416, 352, 704, 1088, 384, 480, 544, 720, 1080):
            if sz % cand == 0:
                h = cand
                break
        if not h:
            return None
        w = sz // h
        a = np.frombuffer(open(raw, "rb").read(w * h), dtype=np.uint8).astype(np.float32)
        # 4 邻域拉普拉斯
        lap = (a.reshape(h, w)[1:-1, 1:-1] * 4
               - a.reshape(h, w)[:-2, 1:-1] - a.reshape(h, w)[2:, 1:-1]
               - a.reshape(h, w)[1:-1, :-2] - a.reshape(h, w)[1:-1, 2:])
        return {"mean": float(a.mean()), "sharp": float(lap.var())}
    except Exception:
        return None
    finally:
        try:
            os.remove(raw)
        except Exception:
            pass
        try:
            os.rmdir(tmp)
        except Exception:
            pass


def seam_report(path, t, fps=24.0):
    """接缝三针：前 0.5s / 接缝 / 后 0.5s。帧差只报数；清晰度骤降才是 morph 叠影的指纹。"""
    prev = frame_stats(path, t - 0.5, fps)
    cur = frame_stats(path, t, fps)
    nxt = frame_stats(path, t + 0.5, fps)
    diff = frame_diff_at(path, t, fps)
    r = {"t": t, "diff": None if diff is None else round(diff, 4)}
    if cur and prev and nxt:
        base = (prev["sharp"] + nxt["sharp"]) / 2.0
        ratio = round(cur["sharp"] / base, 3) if base > 1e-6 else None
        r["sharp_ratio"] = ratio
        big_jump = (diff or 0) > 0.15
        if big_jump:
            r["verdict"] = "硬切/跳切（帧差 %.2f，裁切干净）" % (diff or 0)
        elif ratio is not None and ratio < 0.65:
            r["verdict"] = "疑似叠影（清晰度仅邻帧 %.0f%%）" % (ratio * 100)
        else:
            r["verdict"] = "平滑"
    else:
        r["sharp_ratio"] = None
        r["verdict"] = "测不到"
    return r


def frame_diff_at(path, t, fps=24.0):
    """取 t 前 2 帧算平均像素差（0–1）。用 ffmpeg 抽两帧到内存 BMP，再 numpy 算。"""
    import numpy as np
    tmp = os.path.join(os.environ.get("TEMP", "."), "_h3qc_%s" % abs(hash(t)))
    os.makedirs(tmp, exist_ok=True)
    a = os.path.join(tmp, "a.raw")
    b = os.path.join(tmp, "b.raw")
    w = h = 0
    for dst, t0 in ((a, t - 2.0 / fps), (b, t)):
        run([FFMPEG, "-y", "-hide_banner", "-nostats", "-ss", "%.4f" % max(0, t0),
             "-i", path, "-frames:v", "1", "-pix_fmt", "gray",
             "-f", "rawvideo", dst])
    try:
        sz = os.path.getsize(a)
        if sz == 0 or not os.path.exists(b):
            return None
        h = 416 if sz % 416 == 0 else None
        # 判断尺寸：用宽度=像素数/高
        for cand_h in (416, 352, 704, 1088, 384, 480, 544, 480):
            if sz % cand_h == 0:
                w = sz // cand_h
                h = cand_h
                break
        if not w or not h:
            return None
        x = np.frombuffer(open(a, "rb").read(w * h), dtype=np.uint8).astype(np.float32) / 255.0
        y = np.frombuffer(open(b, "rb").read(w * h), dtype=np.uint8).astype(np.float32) / 255.0
        return float(np.abs(x - y).mean())
    except Exception:
        return None
    finally:
        for f in (a, b):
            try:
                os.remove(f)
            except Exception:
                pass
        try:
            os.rmdir(tmp)
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--seams", default="", help="逗号分隔的接缝时间点（秒）")
    ap.add_argument("--json", default="", help="台账输出 JSON 路径")
    ap.add_argument("--segments", type=int, default=0, help="成片由几段拼接而成（用于判每段帧数）")
    ap.add_argument("--note", default="", help="本次备注（版本号/改动）")
    a = ap.parse_args()

    if not os.path.exists(a.video):
        print("找不到文件: " + a.video)
        sys.exit(2)

    info = probe(a.video)
    if not info:
        print("ffprobe 读不出来")
        sys.exit(2)

    checks = []
    def add(code, name, ok, detail):
        checks.append({"code": code, "name": name,
                       "result": "PASS" if ok is True else ("FAIL" if ok is False else "INFO"),
                       "detail": detail})

    fr = info["frames"]
    if a.segments:
        n = a.segments
        # 链式续拍实测口径（2026-12-20 复核 ea33_*/ep01_p1_*/jzs30 等多批运行）：
        # 提交给模型的每段都是 17k+5，但只有首段真出 17k+5；第 2 段起每段少 5 帧，
        # 实出 17k。所以整片帧数 = 17kn+5，不是 n×(17k+5)。
        # 124 帧/段 × 3 段 = 372 是错的账；真实是 124+119+119 = 362。
        base = fr - 5
        k_int = base % 17 == 0 and base > 0 and (base // 17) % n == 0
        k = (base // 17 // n) if k_int else 0
        ok_frames = bool(k_int) and 17 * k + 5 >= 124
        if k_int:
            detail = "%d 帧 / %d 段 = 首段 %d + %d×%d 帧（k=%d，链式第 2 段起掉 5 帧）" % (
                fr, n, 17 * k + 5, n - 1, 17 * k, k)
        else:
            detail = "%d 帧 / %d 段，除不尽 17kn+5 网格（应为首段 17k+5 + 其余 17k）" % (fr, n)
        add("T1", "总帧数 17kn+5（链式）", ok_frames, detail)
    else:
        add("T1", "总帧数（仅供参考）", None,
            "%d 帧 @%.0ffps = %.3f 秒（17k+5 只约束单段，整片拼接后必然不满足）"
            % (fr, info["fps"], info["duration"]))

    ok_res = (info["width"] % 32 == 0 and info["height"] % 32 == 0)
    add("T2", "分辨率 32 倍数", ok_res, "%d×%d" % (info["width"], info["height"]))

    add("T3", "音轨存在", True if info["has_audio"] else False,
        info["acodec"] or "无音轨")

    ld = loudness(a.video) if info["has_audio"] else None
    if ld and ld["I"] is not None:
        ok_i = abs(ld["I"] + 14) <= 1.0
        add("T4", "响度 −14±1 LUFS", ok_i, "%.2f LUFS（LRA %.1f）" % (ld["I"], ld["LRA"] or 0))
        ok_tp = ld["TP"] is not None and ld["TP"] <= -1.0
        add("T5", "真峰 ≤ −1 dBTP", ok_tp, "%.2f dBTP" % (ld["TP"] or 0))
    else:
        add("T4", "响度 −14±1 LUFS", None, "测不到")
        add("T5", "真峰 ≤ −1 dBTP", None, "测不到")

    bl = blackdetect(a.video)
    add("T6", "无黑帧", len(bl) == 0,
        "0 段" if not bl else "%d 段：%s" % (len(bl), bl[:4]))

    fz = freezedetect(a.video)
    add("T7", "无 1.5s+ 定格", len(fz) == 0,
        "0 段" if not fz else "%d 段：%s" % (len(fz), fz[:6]))

    seams = []
    if a.seams.strip():
        for s in a.seams.split(","):
            s = s.strip()
            if not s:
                continue
            seams.append(seam_report(a.video, float(s), info["fps"] or 24.0))
        if seams:
            ghosts = [x for x in seams if "叠影" in (x.get("verdict") or "")]
            add("T8", "接缝无叠影", len(ghosts) == 0,
                " | ".join("%.2fs 帧差%.3f 清晰%.2f %s"
                           % (x["t"], x["diff"] or 0,
                              x["sharp_ratio"] if x["sharp_ratio"] is not None else -1,
                              x["verdict"]) for x in seams))

    fails = [c for c in checks if c["result"] == "FAIL"]
    ledger = {
        "file": os.path.abspath(a.video),
        "size_mb": round(os.path.getsize(a.video) / 1048576, 2),
        "note": a.note,
        "probe": info,
        "loudness": ld,
        "black": bl,
        "freeze": fz,
        "seams": seams,
        "tech_checks": checks,
        "tech_pass": len(fails) == 0,
        "verdict": "技术检通过（视觉检另做）" if not fails else "技术检不通过 %d 项" % len(fails),
    }

    print("=" * 72)
    print("  H3 质检  %s" % os.path.basename(a.video))
    print("  %s" % (a.note or ""))
    print("=" * 72)
    print("  %d×%d  %d 帧  %.3f 秒  %s" % (info["width"], info["height"], fr,
                                           info["duration"], "有声" if info["has_audio"] else "无声"))
    print("-" * 72)
    for c in checks:
        mark = {"PASS": "过  ", "FAIL": "不过", "INFO": "待看"}[c["result"]]
        print("  [%s] %s %-18s %s" % (c["code"], mark, c["name"], c["detail"]))
    print("-" * 72)
    print("  %s" % ledger["verdict"])
    print("=" * 72)

    out = a.json or os.path.splitext(a.video)[0] + ".qc.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(ledger, f, ensure_ascii=False, indent=2)
    print("台账: " + out)
    sys.exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
