#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_md.py —— 把 storyboard-v3.json 渲染成人读分镜稿 (markdown)

v3 JSON 是唯一真相；这份 md 只是渲染产物，改稿请改 JSON 再重渲染。
支持段内切镜（shots[].cuts）：一段会被渲染成「镜 1 / 镜 2 …」，各带切点与句数。

用法:
    python render_md.py <storyboard.json> [--out <输出.md>] [--no-style]

输出:
    默认写到同目录同名 .md
"""
import argparse
import json
import re
import sys
from pathlib import Path

DIALOG_RE = re.compile(r"<d>\s*\[Chinese\]\s*(.*?)\s*</d>", re.S)
SENT_RE = re.compile(r"[.!?。！？]+")


def load(p: Path):
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


def frames_of(seconds: float, fps: int) -> int:
    return int(round(float(seconds) * fps))


def legal_frames(seconds: float, fps: int = 24) -> int:
    """把秒数吸附到 17k+5 帧网格（与 mk_prompt.legal_frames 同规则）。"""
    n = int(round(float(seconds) * fps))
    if n <= 5:
        return 5
    k = int(round((n - 5) / 17.0))
    return 17 * k + 5


def mmss(sec: float) -> str:
    m = int(sec // 60)
    s = sec - m * 60
    return "%02d:%06.3f" % (m, s)


def grid_ok(frames: int) -> bool:
    """17k+5 网格: frames = 17*k + 5"""
    return frames >= 22 and (frames - 5) % 17 == 0


def word_count(text: str) -> int:
    """英文词数（六段式正文按词算）+ 中文字符数的一半，
    只作量级参考，精确判据以 validate_storyboard.py 为准。"""
    en = len(re.findall(r"[A-Za-z0-9']+", text))
    zh = len(re.findall(r"[\u4e00-\u9fff]", text))
    return en + zh // 2


def sent_count(text: str) -> int:
    """官方 W_BEAT_DENSE 口径：按 [.!?。！？] 切句，台词标点也计入。"""
    return len([p for p in SENT_RE.split(text or "") if p.strip()])


def shot_units(sh: dict, fps: int):
    """把一段展开成 [(镜号, 起始秒, 正文), ...]；无 cuts 时只有镜 1。"""
    desc = sh.get("desc", "") or ""
    units = [(1, 0.0, desc)]
    cursor = 0.0
    for j, c in enumerate(sh.get("cuts") or [], 2):
        cursor += legal_frames(c.get("after") or 0, fps) / float(fps)
        units.append((j, cursor, c.get("desc", "") or ""))
    return units


def render(data: dict, show_style: bool = True) -> str:
    fps = int(data.get("fps", 24) or 24)
    shots = data.get("shots", []) or []
    subjects = data.get("subjects", []) or []

    total_sec = sum(float(s.get("seconds", 0) or 0) for s in shots)
    total_frames = sum(frames_of(s.get("seconds", 0), fps) for s in shots)
    total_units = sum(len(shot_units(s, fps)) for s in shots)

    L = []
    proj = data.get("project", "(未命名)")
    scene = data.get("scene", "")
    L.append(f"# {proj} · {scene}".rstrip(" ·"))
    L.append("")
    L.append("> 本文件由 `render_md.py` 从 v3 JSON 渲染，**请勿手改**。要改就改 JSON 再重渲染。")
    L.append("")

    # ---------- 概览 ----------
    L.append("## 概览")
    L.append("")
    L.append("| 项 | 值 |")
    L.append("|---|---|")
    L.append(f"| 段数 | {len(shots)} |")
    L.append(f"| 镜数（段内切镜已展开） | {total_units} |")
    L.append(f"| 总时长 | {total_sec:.3f} 秒 |")
    L.append(f"| 总帧数 | {total_frames} 帧 @ {fps}fps |")
    L.append(f"| 主体数 | {len(subjects)} |")
    L.append("")

    # ---------- 主体 ----------
    if subjects:
        L.append("## 主体与参考图槽")
        L.append("")
        L.append("| tag | sid | 名称 | 图槽 | 描述 | 保真项 |")
        L.append("|---|---|---|---|---|---|")
        for s in subjects:
            pics = ",".join(str(x) for x in (s.get("pics") or []))
            L.append(
                "| {tag} | {sid} | {name} | {pics} | {desc} | {ret} |".format(
                    tag=s.get("tag", ""),
                    sid=s.get("sid", ""),
                    name=s.get("name", ""),
                    pics=pics or "-",
                    desc=(s.get("desc") or "").replace("|", "/"),
                    ret=(s.get("retention") or "").replace("|", "/"),
                )
            )
        L.append("")

    # ---------- 声景 ----------
    if data.get("soundscape") or data.get("music"):
        L.append("## 声景与配乐")
        L.append("")
        if data.get("soundscape"):
            L.append(f"- **环境声**：{data['soundscape']}")
        mu = data.get("music")
        if mu:
            L.append(f"- **配乐**：{mu}")
        L.append("")

    if show_style and data.get("style"):
        L.append("## 风格锚")
        L.append("")
        L.append(f"> {data['style']}")
        L.append("")

    if data.get("summary"):
        L.append("## 段落摘要")
        L.append("")
        L.append(f"> {data['summary']}")
        L.append("")

    if isinstance(data.get("blocking"), dict):
        L.append("## 房间基准（绝对方位）")
        L.append("")
        L.append("> 五方位各绑一个固定物。段内一切朝向、机位都对着这些锚写，不用画面左右。")
        L.append("")
        for k, label in (("north", "北"), ("east", "东"), ("south", "南"),
                         ("west", "西"), ("center", "中心")):
            v = data["blocking"].get(k)
            if v:
                L.append(f"- **{label}**：{v}")
        L.append("")

    # ---------- 逐段 ----------
    L.append("## 分镜")
    L.append("")
    all_dialog = []

    for i, sh in enumerate(shots, 1):
        sid = sh.get("id", i)
        sec = float(sh.get("seconds", 0) or 0)
        fr = frames_of(sec, fps)
        appears = sh.get("appears") or []
        units = shot_units(sh, fps)
        whole = " ".join(u[2] for u in units)
        wc = word_count(whole)
        nshot = len(units)

        flag = "" if grid_ok(fr) else "  ⚠️ 不在 17k+5 网格"
        tail = f" · {nshot} 镜" if nshot > 1 else ""
        L.append(f"### 第 {sid} 段 · {sec:.3f} 秒 · {fr} 帧 · 出场 {appears}{tail}{flag}")
        L.append("")
        L.append(f"整段约 {wc} 词（7.29 秒段参考区间 146–510）")
        L.append("")

        for k, (no, start, body) in enumerate(units):
            cnt = sent_count(body)
            warn = "　⚠️ 超 4 句，会报 W_BEAT_DENSE" if cnt > 4 else ""
            if nshot > 1:
                at = f" · 切点 {mmss(start)}" if k > 0 else " · 起 00:00.000"
                L.append(f"**镜 {no}**{at} · {cnt} 句{warn}")
            else:
                L.append(f"{cnt} 句{warn}")
            L.append("")
            L.append("```text")
            L.append(body.strip())
            L.append("```")
            L.append("")

            dlg = DIALOG_RE.findall(body)
            if dlg:
                for d in dlg:
                    L.append(f"- 「{d.strip()}」")
                    all_dialog.append((sid, no, d.strip()))
                L.append("")

        h = sh.get("handoff")
        if isinstance(h, dict):
            L.append("**末态交接快照（下一段 00:00 逐字段照抄）**")
            L.append("")
            L.append("| 项 | 值 |")
            L.append("|---|---|")
            for k, label in (("camera", "本段末机位侧"), ("anchors", "固定可见锚"),
                             ("positions", "末态站位"), ("hands", "左右手持物")):
                v = h.get(k)
                if isinstance(v, (list, tuple)):
                    v = "、".join(str(x) for x in v)
                L.append(f"| {label} | {str(v or '—').replace('|', '/')} |")
            L.append("")

    # ---------- 台词总表 ----------
    L.append("## 台词总表")
    L.append("")
    if all_dialog:
        L.append(f"共 {len(all_dialog)} 句。")
        L.append("")
        L.append("| 段 | 镜 | 台词 |")
        L.append("|---|---|---|")
        for sid, no, d in all_dialog:
            L.append(f"| {sid} | {no} | {d} |")
    else:
        L.append("本场无台词。")
    L.append("")

    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="v3 分镜 JSON → 人读分镜稿")
    ap.add_argument("storyboard", help="storyboard-v3.json 路径")
    ap.add_argument("--out", help="输出 md 路径（默认同目录同名 .md）")
    ap.add_argument("--no-style", action="store_true", help="不输出风格锚一节")
    args = ap.parse_args()

    src = Path(args.storyboard)
    if not src.is_file():
        print(f"[FAIL] 文件不存在: {src}")
        return 1

    try:
        data = load(src)
    except json.JSONDecodeError as e:
        print(f"[FAIL] JSON 解析失败: {e}")
        return 1

    if not data.get("shots"):
        print("[FAIL] 没有 shots 字段，或为空")
        return 1

    md = render(data, show_style=not args.no_style)
    out = Path(args.out) if args.out else src.with_suffix(".md")
    out.write_text(md, encoding="utf-8")

    shots = data.get("shots", [])
    fps = int(data.get("fps", 24) or 24)
    total = sum(float(s.get("seconds", 0) or 0) for s in shots)
    units = sum(len(shot_units(s, fps)) for s in shots)
    bad = [s.get("id", i) for i, s in enumerate(shots, 1)
           if not grid_ok(frames_of(s.get("seconds", 0), fps))]
    dense = []
    for s in shots:
        for no, _st, body in shot_units(s, fps):
            if sent_count(body) > 4:
                dense.append("段%s镜%d" % (s.get("id"), no))

    print(f"[OK] {out}")
    print(f"     {len(shots)} 段 / {units} 镜 / {total:.3f} 秒 / {fps}fps")
    if bad:
        print(f"     ⚠️ 不在 17k+5 网格的段: {bad}")
    if dense:
        print(f"     ⚠️ 超 4 句的镜: {dense}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
