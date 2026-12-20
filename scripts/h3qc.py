# -*- coding: utf-8 -*-
"""
H3 成片质检 + 台账  h3qc.py

用法：
    python h3qc.py 成片.mp4
    python h3qc.py 成片.mp4 --seams 8.0,16.0,24.0   # 指定接缝时间点，算帧差
    python h3qc.py 成片.mp4 --json 台账.json

技术检 11 项（过 / 不过 / 待看）：
    T1 帧数合规（链式 17kn+5：首段 17k+5，其余每段 17k）
    T2 分辨率 32 倍数
    T3 音轨存在
    T4 整体响度 −14±1 LUFS
    T5 真峰 ≤ −1 dBTP
    T6 无黑帧
    T7 无 1.5 秒以上定格（模型吞动作 / 卡死）
    T7b 片尾模型静止（仅 --fl2va，提示项）
    T8 接缝帧差（给 --seams 才算；好缝 0.02–0.03，坏缝 0.08+）
    T9 段界无台阶（亮/边/色电平台阶，给 --seams 才判）
    T10 无段界外硬断点（提示项：镜内跳场 / 跳镜）
    T11 无色度累积漂移（提示项，不判失败）

V2.10.6 起 T9/T10/T11 默认开扫；--no-scan 关掉。--fl2va 时 T7 容忍片尾模型静止。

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


# ---------------- 基线台阶扫描（V2.10.6） ----------------
# 来源：lcz.me/topic/3732 的 128 秒 / 10 段 latent 续接实测。
# 坏缝的帧差常常低于全片均值（53.4s 处亮度一帧掉 6.09、边缘能量掉一半，
# 但该帧帧间差只有 3.70 < 均值 3.87），所以「只看帧差尖峰」必然漏检。
# 正解是看台阶相对邻域的水平：
#   台阶 = |值[i] − 值[i−1]|
#   邻域 = 前后各 36 帧（不含自己）台阶的中位数
# 三条量分开算：亮度 YAVG、边缘能量（sobel 后的 YAVG）、色度（ΔU/ΔV 合成）。
# 另：latent 链式会让上一段的色偏被下一段继承（同帖 54s–1:44 的粉调），
# 重跑单段修不掉，只能靠色度基准漂移提示 + 定期色校准。

SCAN_WIN = 36      # 邻域半径（帧），算局部噪声用
SCAN_HALF = 18     # 电平前后各取多少帧算中位（0.75 秒 @24fps）
SEAM_RATIO = 3.0   # 段界处：单轴台阶 ÷ 邻域中位 的倍数阈值
JUMP_RATIO = 6.0   # 段界外：需 ≥2 轴同时超这个倍数才算硬断点
SCAN_Y_MIN = 3.0   # 亮度台阶下限（0–255 码值，2 以下看不出来）
SCAN_E_MIN = 2.5   # 边缘能量台阶下限（1.8 这种在静画面里也能量出 5 倍，属噪声）
SCAN_C_MIN = 1.5   # 色度台阶下限（ΔU/ΔV 合成，码值）


def _median(xs):
    xs = sorted(xs)
    n = len(xs)
    if not n:
        return 0.0
    m = n // 2
    return xs[m] if n % 2 else (xs[m - 1] + xs[m]) / 2.0


def _steps(v):
    return [abs(v[i] - v[i - 1]) for i in range(1, len(v))]


def stats_series(path, vf):
    """跑一遍 ffmpeg（滤镜 + signalstats + metadata 打印），取逐帧统计。

    signalstats 给 YAVG / UAVG / VAVG / YDIF；vf 里先挂 sobel 得到的就是边缘能量。
    """
    out = run([FFMPEG, "-hide_banner", "-nostats", "-i", path, "-an",
               "-vf", vf + ",signalstats,metadata=print:file=-",
               "-f", "null", "-"])
    frames = []
    cur = None
    for line in out.splitlines():
        s = line.strip()
        if s.startswith("frame:"):
            if cur:
                frames.append(cur)
            cur = {"t": None}
            m = re.search(r"pts_time:([-\d.]+)", s)
            if m:
                cur["t"] = float(m.group(1))
        elif cur is not None and "=" in s and "signalstats" in s:
            k, v = s.split("=", 1)
            k = k.split(".")[-1]
            try:
                cur[k] = float(v)
            except ValueError:
                pass
    if cur:
        frames.append(cur)
    return frames


def baseline_scan(path, fps=24.0, seam_ts=None):
    """扫亮度/边缘/色度三类台阶。

    返回 {frames, seams:[...], jumps:[...]}：
      seams = 已知段界处的台阶判定（给 --seams 才有）
      jumps = 段界外的硬断点候选（≥2 轴同时跳，且都是局部噪声的 6 倍以上）
    """
    y = stats_series(path, "signalstats")
    e = stats_series(path, "sobel,signalstats")
    n = min(len(y), len(e))
    if n < 2 * SCAN_WIN + 8:
        return {"frames": n, "seams": [], "jumps": [], "too_short": True}
    yv = [fr.get("YAVG") for fr in y[:n]]
    uv = [fr.get("UAVG") for fr in y[:n]]
    vv = [fr.get("VAVG") for fr in y[:n]]
    ev = [fr.get("YAVG") for fr in e[:n]]
    if None in yv or None in uv or None in vv or None in ev:
        return None
    fps = fps or 24.0
    ts = [fr.get("t") for fr in y[:n]]
    ts = [t if t is not None else i / fps for i, t in enumerate(ts)]

    dY = _steps(yv)
    dE = _steps(ev)
    dC = [((uv[i] - uv[i - 1]) ** 2 + (vv[i] - vv[i - 1]) ** 2) ** 0.5
          for i in range(1, n)]

    def ratio(arr, k):
        """台阶 ÷ 邻域（前后 36 帧、跳过自己±2）台阶中位。"""
        lo, hi = max(0, k - SCAN_WIN), min(len(arr), k + SCAN_WIN + 1)
        med = _median([arr[j] for j in range(lo, hi) if abs(j - k) > 2])
        if med < 0.05:
            med = 0.05
        return arr[k] / med, arr[k]

    def axis_hits(k):
        rY, sY = ratio(dY, k)
        rE, sE = ratio(dE, k)
        rC, sC = ratio(dC, k)
        return {"rY": rY, "sY": sY, "rE": rE, "sE": sE, "rC": rC, "sC": sC}

    seams = []
    for st in (seam_ts or []):
        i = int(round(st * fps))
        best = None
        for k in (i - 3, i - 2, i - 1, i, i + 1, i + 2):   # 段界可能偏几帧，取最重
            if k < SCAN_WIN or k >= len(dY) - SCAN_WIN:
                continue
            m = axis_hits(k)
            score = max(m["rY"], m["rE"], m["rC"])
            if best is None or score > best["score"]:
                best = dict(m, score=score, k=k, t=round(ts[k + 1], 3))
        if best is None:
            continue
        flag = ((best["rY"] >= SEAM_RATIO and best["sY"] >= SCAN_Y_MIN)
                or (best["rE"] >= SEAM_RATIO and best["sE"] >= SCAN_E_MIN)
                or (best["rC"] >= SEAM_RATIO and best["sC"] >= SCAN_C_MIN))
        # 段界后的电平偏移：色偏从这里开始累积的指纹
        preY = _median(yv[max(0, i - SCAN_HALF):i])
        postY = _median(yv[i:i + SCAN_HALF])
        pu = _median(uv[max(0, i - SCAN_HALF):i])
        pv = _median(vv[max(0, i - SCAN_HALF):i])
        qu = _median(uv[i:i + SCAN_HALF])
        qv = _median(vv[i:i + SCAN_HALF])
        seams.append({
            "asked": round(st, 2), "t": best["t"], "flag": bool(flag),
            "rY": round(best["rY"], 1), "sY": round(best["sY"], 2),
            "rE": round(best["rE"], 1), "sE": round(best["sE"], 2),
            "rC": round(best["rC"], 1), "sC": round(best["sC"], 2),
            "lvlY": round(postY - preY, 2),
            "lvlC": round(((qu - pu) ** 2 + (qv - pv) ** 2) ** 0.5, 2),
        })

    jumps = []
    seam_idx = [int(round(st * fps)) for st in (seam_ts or [])]
    for k in range(SCAN_WIN, len(dY) - SCAN_WIN):
        if any(abs(k + 1 - si) <= int(round(0.5 * fps)) for si in seam_idx):
            continue                        # 段界（含恢复边）归 T9，不在 T10 重复报
        m = axis_hits(k)
        strong = []
        if m["rY"] >= JUMP_RATIO and m["sY"] >= SCAN_Y_MIN * 2:
            strong.append("Y")
        if m["rE"] >= JUMP_RATIO and m["sE"] >= SCAN_E_MIN * 2:
            strong.append("E")
        if m["rC"] >= JUMP_RATIO and m["sC"] >= SCAN_C_MIN * 2:
            strong.append("C")
        if len(strong) < 2:                 # 单轴多半是运动，不算断点
            continue
        jumps.append({
            "t": round(ts[k + 1], 3), "kinds": "".join(strong),
            "r": round(max(m["rY"], m["rE"], m["rC"]), 1),
            "ydif": None if y[k + 1].get("YDIF") is None else round(y[k + 1]["YDIF"], 2),
        })

    merged = []
    for h in sorted(jumps, key=lambda x: x["t"]):
        if merged and h["t"] - merged[-1]["t"] <= 0.3:
            if h["r"] > merged[-1]["r"]:
                merged[-1] = h
        else:
            merged.append(h)
    merged.sort(key=lambda x: -x["r"])
    return {"frames": n, "seams": seams, "jumps": merged[:8],
            "jump_count": len(merged)}


def chroma_drift(path, fps=24.0, sec=1.0, run_min=8, dev_min=2.0):
    """按秒聚合 U/V 均值，找「同方向连续偏离全片中位」的段。

    只作提示：场景本身换色（火光、黄昏）也会触发，不能判失败。
    """
    frames = stats_series(path, "signalstats")
    if len(frames) < 8:
        return None
    buckets = {}
    for fr in frames:
        t, u, v = fr.get("t"), fr.get("UAVG"), fr.get("VAVG")
        if t is None or u is None or v is None:
            continue
        buckets.setdefault(int(t // sec), []).append((u, v))
    keys = sorted(buckets)
    if len(keys) < run_min:
        return None
    U = [_median([x[0] for x in buckets[k]]) for k in keys]
    V = [_median([x[1] for x in buckets[k]]) for k in keys]
    gu, gv = _median(U), _median(V)
    runs = []
    for name, arr, g in (("U", U, gu), ("V", V, gv)):
        cur = None
        for idx, k in enumerate(keys):
            d = arr[idx] - g
            if abs(d) < dev_min:
                cur = None
                continue
            sign = 1 if d > 0 else -1
            if cur and cur["sign"] == sign:
                cur["end"] = k
                cur["peak"] = d if abs(d) > abs(cur["peak"]) else cur["peak"]
            else:
                cur = {"axis": name, "sign": sign, "start": k, "end": k, "peak": d}
                runs.append(cur)
    out = []
    for r in runs:
        if r["end"] - r["start"] + 1 >= run_min:
            out.append({"axis": r["axis"], "from": r["start"] * sec,
                        "to": (r["end"] + 1) * sec,
                        "peak_dev": round(r["peak"], 2),
                        "secs": r["end"] - r["start"] + 1})
    return out or None


_DIMS = {}


def probe_dims(path):
    """按 ffprobe 取真实宽高（V2.10.8）：以前靠「字节数 ÷ 候选高度列表」猜，
    512×928 这类新档位一个都匹配不上，T8 就全线「测不到」。"""
    if path in _DIMS:
        return _DIMS[path]
    out = run([FFPROBE, "-v", "error", "-select_streams", "v:0",
               "-show_entries", "stream=width,height", "-of", "csv=p=0", path])
    w = h = None
    if isinstance(out, str) and "," in out:
        try:
            w, h = [int(x) for x in out.strip().split(",")[:2]]
        except Exception:
            w = h = None
    _DIMS[path] = (w, h) if (w and h) else None
    return _DIMS[path]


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
        dm = probe_dims(path)
        if dm:
            w, h = dm
            if sz != w * h:      # 抽样帧与流宽高不一致（极少见），退回猜
                dm = None
        if not dm:
            h = None
            for cand in (416, 352, 704, 1088, 384, 480, 544, 720, 928, 1080, 736):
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
        dm = probe_dims(path)
        if dm and sz == dm[0] * dm[1]:
            w, h = dm
        else:
            w = h = 0
            for cand_h in (416, 352, 704, 1088, 384, 480, 544, 720, 928, 736):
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
    ap.add_argument("--no-scan", action="store_true", help="跳过 T9/T10/T11 台阶与色度漂移扫描")
    ap.add_argument("--fl2va", action="store_true",
                    help="首尾帧片：容忍片尾约 1 秒模型静止（FL2VA 到 last_frame 必静）")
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
    tail_fz = []
    if a.fl2va and fz:
        # FL2VA 到 last_frame 后末尾约 1 秒是模型必静（论坛 /3917 实测），
        # 不是吞动作、也不是卡死。片尾 1.6 秒内收尾的定格单独记账，不算失败。
        tail_line = info["duration"] - 1.6
        keep = []
        for st, en in fz:
            if (en is None or en >= tail_line) and (en or info["duration"]) - st <= 1.8:
                tail_fz.append((st, en))
            else:
                keep.append((st, en))
        fz = keep
    add("T7", "无 1.5s+ 定格", len(fz) == 0,
        "0 段" if not fz else "%d 段：%s" % (len(fz), fz[:6]))
    if tail_fz:
        add("T7b", "片尾模型静止（FL2VA 行为）", None,
            "%d 段：%s（已容忍，必要时抽帧找动作落点截断）" % (len(tail_fz), tail_fz[:3]))

    seam_ts = []
    for s in a.seams.split(","):
        s = s.strip()
        if not s:
            continue
        try:
            seam_ts.append(float(s))
        except ValueError:
            pass

    seams = []
    for st in seam_ts:
        seams.append(seam_report(a.video, st, info["fps"] or 24.0))
    if seams:
        ghosts = [x for x in seams if "叠影" in (x.get("verdict") or "")]
        add("T8", "接缝无叠影", len(ghosts) == 0,
            " | ".join("%.2fs 帧差%.3f 清晰%.2f %s"
                       % (x["t"], x["diff"] or 0,
                          x["sharp_ratio"] if x["sharp_ratio"] is not None else -1,
                          x["verdict"]) for x in seams))

    scan = None
    drift = None
    if not a.no_scan:
        scan = baseline_scan(a.video, info["fps"] or 24.0, seam_ts)
        drift = chroma_drift(a.video, info["fps"] or 24.0)

    def fmt_seam(s):
        return "%.2fs Y×%.1f(%.2f) E×%.1f(%.2f) C×%.1f(%.2f) 电平ΔY%+.1f ΔC%.1f" % (
            s["asked"], s["rY"], s["sY"], s["rE"], s["sE"],
            s["rC"], s["sC"], s["lvlY"], s["lvlC"])

    if scan is None:
        add("T9", "段界无台阶（亮/边/色）", None, "跳过（--no-scan / 滤镜缺失）")
        add("T10", "无段界外硬断点", None, "跳过")
    elif scan.get("too_short"):
        add("T9", "段界无台阶（亮/边/色）", None,
            "%d 帧，不足 %d 帧算邻域中位" % (scan["frames"], 2 * SCAN_WIN + 8))
        add("T10", "无段界外硬断点", None, "帧数不足")
    else:
        ss = scan["seams"]
        if not seam_ts:
            add("T9", "段界无台阶（亮/边/色）", None,
                "未给 --seams；全片扫到 %d 处断点，见 T10" % scan.get("jump_count", 0))
        elif not ss:
            add("T9", "段界无台阶（亮/边/色）", None, "段界太靠边，取不到邻域")
        else:
            bad = [s for s in ss if s["flag"]]
            add("T9", "段界无台阶（亮/边/色）", len(bad) == 0,
                " | ".join(fmt_seam(s) for s in (bad or ss)[:4]))
        js = scan["jumps"]
        add("T10", "无段界外硬断点", None,
            "0 处（%d 帧全扫）" % scan["frames"] if not js else
            "%d 处（疑镜内跳场/跳镜，需人眼确认）：%s" % (
                scan.get("jump_count", len(js)),
                " | ".join("%.2fs[%s] ×%.1f" % (h["t"], h["kinds"], h["r"]) for h in js[:4])))

    if drift:
        add("T11", "无色度累积漂移", None,
            " | ".join("%s %.0f–%.0fs 偏移%+.1f（%d 秒）"
                       % (d["axis"], d["from"], d["to"], d["peak_dev"], d["secs"])
                       for d in drift[:3]))
    else:
        add("T11", "无色度累积漂移", None,
            "未检出" if not a.no_scan else "跳过")

    fails = [c for c in checks if c["result"] == "FAIL"]
    ledger = {
        "file": os.path.abspath(a.video),
        "size_mb": round(os.path.getsize(a.video) / 1048576, 2),
        "note": a.note,
        "probe": info,
        "loudness": ld,
        "black": bl,
        "freeze": fz,
        "freeze_tail_model": tail_fz,
        "seams": seams,
        "baseline_scan": scan,
        "chroma_drift": drift,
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
