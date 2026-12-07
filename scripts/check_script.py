# -*- coding: utf-8 -*-
"""
check_script.py —— 剧本层自动检查（V2.5.3 新增）

分镜校验（validate_storyboard.py）查的是「这一镜说不说得清」；
本脚本查的是「剧本本身有没有自相矛盾」——因为每轮返工都是从剧本开始漂的，
剧本不过门，分镜怎么改都会把同一处错抄下去。

五条规则：

  S-01  画面左右 / 方位词       ERROR   画面左右会随机位反打翻转，写进剧本必漂
  S-02  台词段归属不一致        ERROR   正文里的台词与「台词总表」的段号对不上
  S-03  标称句数 ≠ 实际句数     ERROR   段落标题写「2 句」，正文却排了 3 行
  S-04  单句台词超 7 字          WARN    8 字以上 H3 容易吞字、粘句
  S-05  剧本段数 ≠ 分镜段数      WARN    需要 --storyboard 指到分镜 json

用法：

    python check_script.py 剧本.md
    python check_script.py 剧本.md --storyboard EP01-P1-琴行-v8.json
    python check_script.py --project <作品根> --script EP01-P1-剧本-v5-原著版.md

退出码：有 ERROR = 1；只有 WARN 或全绿 = 0；读不到剧本 = 2。
"""
import argparse
import json
import os
import re
import sys

ERROR = "ERROR"
WARN = "WARN"
issues = []

SEG_HEAD = re.compile(r"^#{2,4}\s*段\s*(\d+)")
DIALOG = re.compile(r"^>\s*([^：:「」|]{1,24}?)\s*[：:]\s*「(.+?)」")
CLAIM = re.compile(r"(\d+)\s*句")
NO_DIALOG = re.compile(r"无台词")
TABLE_ROW = re.compile(r"^\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(\d+)\s*\|\s*$")

# 画面左右：写出画面坐标就一定会被反打翻掉，只能写固定物锚。
LEFT_RIGHT = [
    (re.compile(r"画面\s*[左右]"), "画面左右"),
    (re.compile(r"画\s*[左右]"), "画左/画右"),
    (re.compile(r"[左右]\s*半\s*[间边侧]?"), "左半/右半"),
    (re.compile(r"[左右]\s*侧"), "左侧/右侧"),
    (re.compile(r"[左右]\s*端"), "左端/右端"),
    (re.compile(r"左[边角]|右[边角]"), "左边/右边"),
]

PUNCT = "，。？！、；：…—·「」『』（）()\"'“”‘’ "


def add(level, rule, where, detail, fix):
    issues.append({"level": level, "rule": rule, "where": where,
                   "detail": detail, "fix": fix})


def count_chars(text):
    return sum(1 for c in text if c not in PUNCT)


def parse_script(path):
    lines = open(path, encoding="utf-8").read().splitlines()
    segs, order, cur = {}, [], None
    for i, ln in enumerate(lines, 1):
        m = SEG_HEAD.match(ln)
        if m:
            cur = int(m.group(1))
            segs[cur] = {"title": ln.strip(), "at": i, "lines": []}
            order.append(cur)
            continue
        if ln.startswith("## ") or (ln.startswith("### ") and not SEG_HEAD.match(ln)):
            cur = None
            continue
        if cur is not None:
            lm = DIALOG.match(ln)
            if lm:
                segs[cur]["lines"].append((i, lm.group(1).strip(), lm.group(2).strip()))
    return segs, order, lines


def check_compass(lines):
    """S-01：画面左右/方位词。"""
    for i, ln in enumerate(lines, 1):
        for pat, what in LEFT_RIGHT:
            m = pat.search(ln)
            if m:
                add(ERROR, "S-01", "第%d行" % i,
                    "%s（…%s…）：反打一翻就左右互换，分镜照抄必漂" % (what, m.group(0)),
                    "换成固定物锚：站谱架那一侧、坐窗下那把木凳；物件挂房间，不挂画面")
                break


def check_dialogue_rows(segs, order, rows):
    """S-02：总表登记的段号必须在正文里找得到这句，且位置一致。"""
    tbl = {}
    for no, seg, who, text, chars in rows:
        tbl[(int(seg), text)] = (int(no), who.strip(), int(chars))

    for (seg, text), (no, who, chars) in tbl.items():
        body = [t for (_, _, t) in segs[seg]["lines"]] if seg in segs else []
        if text in body:
            continue
        actual = [n for n in order if text in [t for (_, _, t) in segs[n]["lines"]]]
        if actual:
            add(ERROR, "S-02", "台词总表 #%d" % no,
                "总表把「%s」登记在段 %d，可段 %d 正文没有这句，它实际排在段 %s"
                % (text, seg, seg, "/".join(str(x) for x in actual)),
                "总表与正文二选一改齐；段号是分镜切段的唯一依据，错一格整段台词就串位")
        else:
            add(ERROR, "S-02", "台词总表 #%d" % no,
                "总表登记了「%s」（段 %d），但正文里根本找不到这句" % (text, seg),
                "把总表这行删掉，或把台词补回段 %d 正文" % seg)

    for seg in order:
        for ln, who, text in segs[seg]["lines"]:
            if any(k[1] == text for k in tbl):
                continue
            add(ERROR, "S-02", "段%d 第%d行" % (seg, ln),
                "正文有「%s」，台词总表里没有这一句" % text,
                "补进总表并核对段号与字数；漏登记会在出片时被模型自己编一句顶上")


def check_claim(segs, order):
    """S-03：段落标题标称的句数与实际台词行数不符。"""
    for seg in order:
        title = segs[seg]["title"]
        claim = 0
        if NO_DIALOG.search(title):
            claim = 0
        else:
            m = CLAIM.search(title)
            if not m:
                continue
            claim = int(m.group(1))
        real = len(segs[seg]["lines"])
        if claim != real:
            add(ERROR, "S-03", "段%d 标题" % seg,
                "标题标称 %d 句，正文实际排了 %d 句" % (claim, real),
                "以正文为准改标题，或把多出来的台词挪到该去的那一段；"
                "标题是给人看的分镜索引，对不上说明改稿时只改了半边")


def check_line_len(segs, order):
    """S-04：单句超 7 字。"""
    for seg in order:
        for ln, who, text in segs[seg]["lines"]:
            n = count_chars(text)
            if n > 7:
                add(WARN, "S-04", "段%d 第%d行" % (seg, ln),
                    "「%s」%d 字（%s）：超过 7 字，H3 易吞字或与下一句粘成一串" % (text, n, who),
                    "压到 7 字以内，保实词、删虚词；称谓语（老师/师父）最容易被念飞")


DLG_TAG = re.compile(r"<d>\s*(.*?)\s*</d>", re.S)
LANG_TAG = re.compile(r"\[(?:Chinese|English|Mandarin|Cantonese)\]\s*", re.I)
CLEAN = re.compile(r"[，。？！、；：…—·「」\s]")


def _sb_lines(s):
    """分镜里数台词：老格式数 dialogue[]；v3 稿的台词嵌在主镜与各切镜 desc 的 <d>…</d> 里，
    必须把 cuts 一起扫，否则段内的台词全在 cut 上时会被数成 0（v8 段 4 就踩过）。"""
    dlg = s.get("dialogue") or []
    if dlg:
        return [str(d.get("line") or "") for d in dlg]
    bodies = [s.get("desc") or ""]
    bodies += [c.get("desc") or "" for c in (s.get("cuts") or [])]
    out = []
    for b in bodies:
        out += [LANG_TAG.sub("", x) for x in DLG_TAG.findall(b)]
    return out


def check_seg_dialogue(segs, order, storyboard):
    """S-06：逐段比剧本台词数与分镜台词数——两边脱节最常从这里开始。"""
    if not storyboard:
        return
    try:
        doc = json.load(open(storyboard, encoding="utf-8"))
    except Exception:
        return
    shots = doc.get("shots") or []
    for idx, s in enumerate(shots, 1):
        try:
            seg = int(s.get("id"))
        except (TypeError, ValueError):
            seg = idx
        if seg not in segs:
            continue
        sb_lines = _sb_lines(s)
        script_lines = [t for (_, _, t) in segs[seg]["lines"]]
        if len(sb_lines) != len(script_lines):
            add(WARN, "S-06", "段%d 剧本↔分镜" % seg,
                "剧本排了 %d 句，分镜这段只有 %d 句" % (len(script_lines), len(sb_lines)),
                "剧本改了台词而分镜没跟（或反过来）；对不齐就会一边多念一边没声")
            continue
        for k, (sc_txt, sb_txt) in enumerate(zip(script_lines, sb_lines), 1):
            if CLEAN.sub("", sc_txt) != CLEAN.sub("", sb_txt):
                add(WARN, "S-06", "段%d 第%d句" % (seg, k),
                    "剧本「%s」→ 分镜「%s」" % (sc_txt, sb_txt.strip()),
                    "两句并成一句改齐；念白与字幕对不上，观众听得出来")


def check_seg_count(segs, order, storyboard):
    """S-05：剧本段数与分镜段数不一致。"""
    if not storyboard:
        return
    try:
        doc = json.load(open(storyboard, encoding="utf-8"))
    except Exception as e:
        add(WARN, "S-05", "分镜", "读不到分镜稿：%s" % e, "确认 --storyboard 路径")
        return
    n_sb = len(doc.get("shots") or [])
    n_sc = len(order)
    if n_sb != n_sc:
        add(WARN, "S-05", "整份",
            "剧本分了 %d 段，分镜稿只有 %d 段" % (n_sc, n_sb),
            "两边对齐再出片；段数不一致说明有一边改了段落拆分而另一边没跟")


def resolve_script(root, arg):
    if os.path.isabs(arg) and os.path.exists(arg):
        return arg
    for base in ("剧本\\原著版", "剧本/原著版", "剧本", "."):
        p = os.path.join(root, base, arg)
        if os.path.exists(p):
            return p
    p = os.path.join(root, arg)
    return p if os.path.exists(p) else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("script", nargs="?", help="剧本 md")
    ap.add_argument("--project", default="", help="作品根目录（剧本路径可只给文件名）")
    ap.add_argument("--script", dest="script_opt", default="", help="剧本 md（与位置参数等价）")
    ap.add_argument("--storyboard", default="", help="分镜 json，用来比对段数")
    a = ap.parse_args()

    arg = a.script_opt or a.script or ""
    if not arg:
        print("用法: python check_script.py 剧本.md [--storyboard 分镜.json]")
        return 2
    path = resolve_script(os.path.abspath(a.project), arg) if a.project else arg
    if not os.path.exists(path):
        print("× 找不到剧本：%s" % arg)
        return 2

    segs, order, lines = parse_script(path)

    rows = []
    for ln in lines:
        m = TABLE_ROW.match(ln)
        if m:
            rows.append([m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)])

    check_compass(lines)
    if order:
        check_dialogue_rows(segs, order, rows)
        check_claim(segs, order)
        check_line_len(segs, order)
    else:
        add(WARN, "S-00", "整份", "没解析到任何「### 段 N」分场块",
            "剧本要按「### 段 1 · 标题（时间 · N 句）」分段，否则段号对不上分镜")
    check_seg_count(segs, order, a.storyboard)
    check_seg_dialogue(segs, order, a.storyboard)

    errs = [i for i in issues if i["level"] == ERROR]
    warns = [i for i in issues if i["level"] == WARN]

    print("=" * 70)
    print("  剧本层校验 —— %s" % os.path.basename(path))
    print("=" * 70)
    if order:
        print("  %d 段，台词 %d 句，总表 %d 行"
              % (len(order), sum(len(segs[s]["lines"]) for s in order), len(rows)))

    for lv, tag in ((ERROR, "× 违规"), (WARN, "! 提示")):
        group = [i for i in issues if i["level"] == lv]
        if not group:
            continue
        print("\n%s  %d 条" % (tag, len(group)))
        for i in group:
            print("  [%s] %s  %s" % (i["rule"], i["where"], i["detail"]))
            print("        → %s" % i["fix"])

    if errs:
        print("\n不通过：%d 条违规必须先改剧本，再动分镜。" % len(errs))
        return 1
    print("\n剧本层全绿：%d 条违规，%d 条提示。" % (len(errs), len(warns)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
