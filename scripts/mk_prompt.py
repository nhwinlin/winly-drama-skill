# -*- coding: utf-8 -*-
"""
官方提示词组装器  mk_prompt.py

把「分镜 v3」组装成 H3 官方 Ref2VA 六段式，并调用 SequenceForge 的官方校验器自检。

用法：
    python mk_prompt.py 分镜-v3.json              # 出 .prompt.txt + 自检
    python mk_prompt.py 分镜-v3.json --check      # 只自检不出文件
    python mk_prompt.py 分镜-v3.json --out x.txt

为什么是六段式不是三字段：
    只要挂了参考图（本项目必挂人物/场景卡），官方走 Ref2VA，
    字段是 subject_definitions / summary / retention_analysis /
    detailed_description / overall_soundscape / non_diegetic_music。
    三字段（integrated_multimodal_description）只用于纯文生视频 T2VA。

分镜 v3 格式见文件末尾 SCHEMA 注释。
"""
import json
import os
import sys
import argparse

SF = r"D:\comfyui_V10.3_整合版（绘世）\ComfyUI\custom_nodes\ComfyUI-minimaxH3-SequenceForge"
if os.path.isdir(SF) and SF not in sys.path:
    sys.path.insert(0, SF)

try:
    import prompts as OFFICIAL
except Exception as e:  # pragma: no cover
    OFFICIAL = None
    _import_err = e

FPS = 24.0


def legal_frames(seconds):
    """吸附到 17k+5 网格，返回帧数。"""
    f = round(float(seconds) * FPS)
    return round((f - 5) / 17.0) * 17 + 5


def mmss(frames):
    """帧数 -> 官方 At MM:SS.mmm 用的时间串（不含 At）。"""
    t = frames / FPS
    m = int(t // 60)
    s = t - m * 60
    return "%02d:%06.3f" % (m, s)


def build_subject_defs(subjects):
    out = [("subject_definitions", "")]
    lines = []
    for s in subjects:
        typ = s.get("type", "Subject")
        tag = s.get("tag")
        pics = s.get("pics") or []
        refs = ", ".join("<Picture %d>" % p for p in pics) if pics else ""
        sid = (" (%s)" % s["sid"]) if s.get("sid") else ""
        name = s.get("name", "")
        desc = (s.get("desc") or "").strip()
        if typ == "Audio":
            lines.append("<Audio %s> is %s" % (tag, desc))
        else:
            head = "<Subject %s> is %s%s" % (tag, name, sid)
            if refs:
                head += " in %s" % refs
            lines.append(head + (", " + desc if desc else "."))
    return "\n".join(lines)


def build_retention(shots, subjects):
    appear = {}
    for sh in shots:
        for t in sh.get("appears") or []:
            appear.setdefault(t, []).append(sh["id"])
    lines = []
    for s in subjects:
        if s.get("type") == "Audio":
            lines.append("<Audio %s>: reference - %s" % (s.get("tag"), s.get("retention") or "its timbre guides the target speaker."))
            continue
        tag = s.get("tag")
        if tag in appear:
            ls = ", ".join("[Shot %d]" % i for i in appear[tag])
            lines.append("<Subject %s> (appears in %s): fully_preserved - %s"
                         % (tag, ls, s.get("retention") or "identity, hairstyle and clothing are retained."))
        else:
            lines.append("<Subject %s>: not referenced in this segment chain." % tag)
    return "\n".join(lines)


def build_room_anchor(doc):
    """把顶层 blocking 五方位编译成一句固定的房间锚（V2.4.2）。

    为什么要有：blocking 原来只喂给 validate_storyboard（H-07），提示词里一个字都没有。
    模型拿到「a small teaching room + tall window」这种模糊描述，就按「临街琴行门面」的先验
    自己搭出一个卷帘门 + 红招牌——参考图只顶到人物和光位，墙体没被锁住。
    这里把五个方位按序拼成一句正向描述，接在 style 后面，每段都带。
    """
    bl = doc.get("blocking") or {}
    if not isinstance(bl, dict):
        return ""
    vals = []
    for k in ("north", "east", "south", "west", "center"):
        v = (bl.get(k) or "").strip()
        if v:
            vals.append(v)
    if len(vals) < 2:
        return ""
    return ("The room itself stays fixed across the shots: " + "; ".join(vals) +
            ". Every fixture keeps its place, the walls run unbroken from corner to corner, "
            "and the tiled floor stays bare and swept.")


def build_detailed(doc, shots, single=None):
    """single=None 时把多段顺次拼成一条长描述（仅供通读）；
    single=某段时只出该段，段内 [Shot] 从 1 起编号 —— 这才是提交给 H3 的形态。
    """
    style = (doc.get("style") or "").strip()
    room = build_room_anchor(doc)
    parts = []
    if style:
        parts.append(style)
    if room:
        parts.append(room)
    if single is not None:
        body = (single.get("desc") or "").strip()
        cuts = single.get("cuts") or []
        if cuts:
            parts.append("[Shot 1] " + body)
            cursor = 0
            for j, c in enumerate(cuts, 2):
                cursor += legal_frames(c.get("after") or 0)
                parts.append("[Shot %d] At %s, the shot cuts to %s"
                             % (j, mmss(cursor), (c.get("desc") or "").strip()))
        else:
            parts.append("[Shot 1] " + body)
        return "\n".join(parts)

    cursor = 0
    for i, sh in enumerate(shots, 1):
        body = (sh.get("desc") or "").strip()
        if i == 1:
            parts.append("[Shot 1] " + body)
        else:
            parts.append("[Shot %d] At %s, the shot cuts to %s"
                         % (i, mmss(cursor), body))
        cursor += legal_frames(sh.get("seconds") or 0)
    return "\n".join(parts)


def assemble_one(doc, shot):
    """单段完整六段式：提交给 H3 的最小单位。"""
    subjects = doc.get("subjects") or []
    fields = {
        "subject_definitions": build_subject_defs(subjects),
        "summary": (doc.get("summary") or "").strip(),
        "retention_analysis": build_retention([shot], subjects),
        "detailed_description": build_detailed(doc, [shot], single=shot),
        "overall_soundscape": (shot.get("soundscape") or doc.get("soundscape") or "").strip(),
        "non_diegetic_music": (shot.get("music") or doc.get("music") or "N/A").strip() or "N/A",
    }
    order = ["subject_definitions", "summary", "retention_analysis",
             "detailed_description", "overall_soundscape", "non_diegetic_music"]
    if OFFICIAL:
        text = OFFICIAL.serialize_fields(fields, order)
    else:
        text = "\n".join("%s: %s" % (k, fields[k]) for k in order if fields[k])
    return text, fields


def assemble(doc):
    shots = doc.get("shots") or []
    subjects = doc.get("subjects") or []
    fields = {
        "subject_definitions": build_subject_defs(subjects),
        "summary": (doc.get("summary") or "").strip(),
        "retention_analysis": build_retention(shots, subjects),
        "detailed_description": build_detailed(doc, shots),
        "overall_soundscape": (doc.get("soundscape") or "").strip(),
        "non_diegetic_music": (doc.get("music") or "N/A").strip() or "N/A",
    }
    order = ["subject_definitions", "summary", "retention_analysis",
             "detailed_description", "overall_soundscape", "non_diegetic_music"]
    if OFFICIAL:
        text = OFFICIAL.serialize_fields(fields, order)
    else:
        text = "\n".join("%s: %s" % (k, fields[k]) for k in order if fields[k])
    return text, fields


def check(text, doc, shots):
    """逐段跑官方校验（按段长切片单独校），再整体校一次。"""
    rows = []
    if not OFFICIAL:
        return rows, "跳过（prompts.py 没导入成功：%s）" % _import_err
    total = 0.0
    for sh in shots:
        sec = OFFICIAL.frames_to_seconds(legal_frames(sh.get("seconds") or 0))
        r = OFFICIAL.validate_text(text, "Ref2VA", sec, frames=legal_frames(sh.get("seconds") or 0))
        rows.append((sh["id"], sec, r))
        total += sec
    whole = OFFICIAL.validate_text(text, "Ref2VA", total)
    return rows, whole


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("storyboard")
    ap.add_argument("--out", default="")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()

    doc = json.load(open(a.storyboard, encoding="utf-8"))
    shots = doc.get("shots") or []
    if not shots:
        print("没有 shots")
        sys.exit(2)

    frames_total = sum(legal_frames(s.get("seconds") or 0) for s in shots)
    print("=" * 74)
    print("  %s / %s   Ref2VA 六段式（每段一份）" % (doc.get("project", "?"), doc.get("scene", "")))
    print("  %d 段，合计 %d 帧 = %.3f 秒" % (len(shots), frames_total, frames_total / FPS))
    print("=" * 74)

    segments = []
    errs_total = 0
    for sh in shots:
        seg_text, seg_fields = assemble_one(doc, sh)
        fr = legal_frames(sh.get("seconds") or 0)
        sec = fr / FPS
        row = {"id": sh["id"], "seconds": round(sec, 3), "frames": fr,
               "prompt": seg_text, "chars": len(seg_text)}
        segments.append(row)

        line = "  段%-2d %6.3fs %4d帧 %5d字符  " % (sh["id"], sec, fr, len(seg_text))
        if OFFICIAL:
            r = OFFICIAL.validate_text(seg_text, "Ref2VA", sec, frames=fr)
            e, w = len(r["errors"]), len(r["warnings"])
            errs_total += e
            line += ("全绿" if e == 0 else "错%d" % e) + ("  警%d" % w if w else "")
            print(line)
            for x in r["errors"]:
                print("        × [%s] %s" % (x["code"], x["message"]))
            for x in r["warnings"]:
                print("        ! [%s] %s" % (x["code"], x["message"]))
        else:
            print(line)

    if a.check:
        if not OFFICIAL:
            # 官方校验器没载入时 errs_total 恒为 0，绝不能报"全部通过"（V2.4.1）
            print("\n× 官方校验器没载入（%s），本次没有校验任何东西——这不是通过" % _import_err)
            print("  查 SequenceForge 插件路径：%s" % SF)
            sys.exit(2)
        print("\n%s" % ("全部段落通过" if errs_total == 0 else "共 %d 条错误" % errs_total))
        sys.exit(0 if errs_total == 0 else 1)

    out = a.out or os.path.splitext(a.storyboard)[0] + ".segments.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"project": doc.get("project"), "mode": "Ref2VA",
                   "fps": FPS, "total_frames": frames_total,
                   "segments": segments}, f, ensure_ascii=False, indent=2)
    print("\n已写出: " + out)

    # 另存整份通读版
    full, _f = assemble(doc)
    p2 = os.path.splitext(out)[0] + ".full.txt"
    with open(p2, "w", encoding="utf-8") as f:
        f.write(full)
    print("通读版: " + p2)
    print("错误合计: %d" % errs_total)
    sys.exit(0 if errs_total == 0 else 1)


SCHEMA = """
分镜 v3（供 mk_prompt.py 用）：

{
  "project": "EP01-P1",
  "scene": "琴行教室",
  "fps": 24,
  "style": "The target video uses a realistic Chinese drama style with soft daylight from a side window.",
  "subjects": [
    {"tag": 1, "type": "Subject", "name": "Lin Zeye", "sid": "S1",
     "pics": [1], "desc": "a man in his early forties with short black hair and a dark grey jacket.",
     "retention": "his face, short black hair and the dark grey jacket are retained."},
    {"tag": 2, "type": "Subject", "name": "Wang Rong", "sid": "S2",
     "pics": [2], "desc": "a woman in her late thirties with shoulder-length hair."},
    {"tag": 4, "type": "Subject", "name": "the guitar classroom", "pics": [3],
     "desc": "a warm practice room with a wooden guitar rack, a music stand and a large window.",
     "retention": "the wooden guitar rack, the music stand and the window are retained."}
  ],
  "summary": "[reference generation] The target video shows ...",
  "soundscape": "A low room hum and the tick of a wall clock continue throughout.",
  "music": "N/A",
  "shots": [
    {"id": 1, "seconds": 7.292, "appears": [1, 2, 4],
     "desc": "<Subject 1> (S1) sits on a wooden stool facing <Subject 2> (S2) across a music stand. <Subject 1> (S1) says ..., <d>[Chinese] 弦松了。</d>"}
  ]
}
"""

if __name__ == "__main__":
    main()
