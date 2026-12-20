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
import re
import sys
import argparse

SF_DIRNAME = "ComfyUI-minimaxH3-SequenceForge"


def _find_sf():
    """SequenceForge 插件目录：环境变量 → WINLY_COMFYUI 同目录 → 本文件相对位置
    → 绘世老路径 → 常见挂载点扫描。找不到返回 None。

    V2.10.1：原先写死 D:\\comfyui_V10.3...\\SequenceForge，算力机（Linux）上
    import prompts 必失败 → validate_storyboard 报 OFF-00 → run_ep 门禁 fail-closed
    直接停跑。门禁拦对了，但拦在路径上，不是拦在稿子上。
    """
    cands = []
    env_sf = os.environ.get("WINLY_SEQFORGE")
    if env_sf:
        cands.append(env_sf)
    comfy = os.environ.get("WINLY_COMFYUI")
    if comfy:
        cands.append(os.path.join(comfy, "custom_nodes", SF_DIRNAME))
    here = os.path.dirname(os.path.abspath(__file__))
    cands.append(os.path.join(here, "..", "ComfyUI", "custom_nodes", SF_DIRNAME))
    cands.append(r"D:\comfyui_V10.3_整合版（绘世）\ComfyUI\custom_nodes" + os.sep + SF_DIRNAME)
    for c in cands:
        if c and os.path.isdir(c):
            return os.path.abspath(c)
    # 兜底：常见挂载点浅扫（算力机是 /media/<盘>/ComfyUI/custom_nodes/...）
    roots = ["/media", "/mnt", os.path.expanduser("~"), "/opt"]
    for root in roots:
        if not os.path.isdir(root):
            continue
        base_depth = root.rstrip(os.sep).count(os.sep)
        for dirpath, dirnames, _files in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            # 先认、后剪枝：/media/<盘>/ComfyUI/custom_nodes 正好在第 4 层，
            # 先剪枝会把这一层剪掉，永远扫不到（V2.10.2 修）
            if SF_DIRNAME in dirnames:
                return os.path.join(dirpath, SF_DIRNAME)
            if dirpath.count(os.sep) - base_depth >= 4:
                dirnames[:] = []
    return None


SF = _find_sf()
if SF and SF not in sys.path:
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
            if (s.get("type") or "") == "Prop":
                dflt = "its shape, size, colour and proportions are retained, full length in frame."
            else:
                dflt = "identity, hairstyle and clothing are retained."
            lines.append("<Subject %s> (appears in %s): fully_preserved - %s"
                         % (tag, ls, s.get("retention") or dflt))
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


# ---- 景别与机位词表（V2.4.3）----
# 为什么要有：cut 原来只写「At 00:03.750, the shot cuts to <一句细节>」。
# 模型看到「弦钮三颗、木纹」这种细节句就自动推成极近特写，全尺寸道具必然出框——
# 实测段 2 切镜后琴身整块消失，只剩琴颈琴头悬在手里。
SHOT_SIZE = {
    "wide": "a wide shot with the whole room in frame",
    "full": "a full shot cutting below the feet",
    "medium": "a medium shot cutting at waist height",
    "mcu": "a medium close-up cutting at chest height",
    "close": "a close-up cutting at collarbone height",
    "insert": "a tight insert shot on the object being handled",
}
SHOT_ANGLE = {
    "eye": "at eye level",
    "low": "from a low angle",
    "high": "from a high angle",
    "ots": "over the shoulder",
    "window": "from the window side",
    "behind": "from behind",
}


def build_shot_prefix(cut):
    """把 size/angle 编译成切镜句的中段：`a medium shot from the window side: `。
    没写就返回空串——老稿子照旧，新稿子由 validate_storyboard 的 W-12 催。"""
    size = (cut.get("size") or "").strip().lower()
    angle = (cut.get("angle") or "").strip().lower()
    bits = []
    if size in SHOT_SIZE:
        bits.append(SHOT_SIZE[size])
    if angle in SHOT_ANGLE:
        bits.append(SHOT_ANGLE[angle])
    if not bits:
        return ""
    return " ".join(bits) + ": "


# ---- 段内景别链路 → 变化向量（V2.5.0）----
# 出处：OpenMontage cinematic/scene-director 的 5-aspect 骨架，Spatial 槽原文是
#   "shot size + position-in-frame + depth (FG/MG/BG) + camera-height-relative;
#    and how those CHANGE across the beat"
# 病灶：我们每段只描述一个静态画面，段内从全身收到近景这件事一个字都没写，
#       模型自己决定裁到哪——实测 13 秒那一段把整把吉他裁得只剩琴头。
SIZE_ORDER = ["wide", "full", "medium", "mcu", "close", "insert"]


def size_rank(v):
    v = (v or "").strip().lower()
    return SIZE_ORDER.index(v) if v in SIZE_ORDER else None


def build_framing_change(shot):
    """把本段 size 链路（段级 size + 各 cut 的 size）编译成一句变化句。

    只在确实出现两档以上景别时生成；链路算不出来（没写 size）就返回空串。
    """
    seq = []
    r0 = size_rank(shot.get("size"))
    if r0 is not None:
        seq.append(r0)
    for c in (shot.get("cuts") or []):
        r = size_rank(c.get("size"))
        if r is not None:
            seq.append(r)
    if len(seq) < 2 or max(seq) == min(seq):
        return ""
    a, b = seq[0], seq[-1]
    head, tail = SHOT_SIZE[SIZE_ORDER[a]], SHOT_SIZE[SIZE_ORDER[b]]
    if b > a:
        verb = "tightens"
        move = ("the camera pushes in with small amplitude at slow speed"
                if b - a >= 2 else "the frame closes in slightly")
        return ("The frame starts on %s and %s to %s over the segment: %s, and whatever is being "
                "handled stays whole inside the frame while it happens." % (head, verb, tail, move))
    if b < a:
        return ("The frame starts on %s and opens out to %s over the segment: the camera pulls back "
                "with small amplitude at slow speed, and whatever is being handled stays whole "
                "inside the frame while it happens." % (head, tail))
    top = max(seq)
    return ("The frame moves in to %s in the middle of the segment and comes back to %s by the end: "
            "whatever is being handled stays whole inside the frame the whole time."
            % (SHOT_SIZE[SIZE_ORDER[top]], head))


def build_prop_anchor(doc):
    """把道具持有关系编译成一句固定锚（V2.4.3）。

    为什么要有：吉他不是 character，稿子里只作为散文出现在正文，
    appears 里没有它、subjects 里没有它、就没有参考图，每段随机重造。
    段 2 只写琴头镜，琴身就被整体裁掉；学生手里空着还在被调弦。
    这里要求稿子给 props 立卡 + 段级 props_hold 写明「谁持、怎么持、在画面哪」，
    编成一句正向句接在房间锚后面，逐段下发。
    """
    props = doc.get("props") or []
    if not props:
        return ""
    name_of = {}
    for p in props:
        tag = p.get("tag")
        if tag is not None:
            name_of[tag] = (p.get("name") or "the prop").strip()
    lines = []
    for p in props:
        hold = (p.get("hold") or "").strip()
        nm = re.sub(r"^(the|a|an)\s+", "", (p.get("name") or "prop").strip(), flags=re.I)
        if hold:
            lines.append("The %s stays fully inside the frame from the first frame to the last: %s. "
                         "It is shown at its full size, from one end to the other, and keeps the same "
                         "colour, shape and proportions in every shot." % (nm, hold.rstrip(".")))
    if not lines:
        return ""
    return " ".join(lines)


def build_summary(doc):
    """summary 末尾补一句肢体归属（V2.4.3）。

    病灶：段 7 的手部特写写「His hand hangs there...」，但那只手没接在谁身上，
    模型凭空长出一只无躯干巨手 + 六指，背景里老师自己还有一双手——画面三只手。
    summary 原来只锁「房里只有两个男人」，模型很听话地只放两个人，
    然后额外加一只手，因为在它的理解里「手」不算「人」。
    """
    base = (doc.get("summary") or "").strip()
    guard = (doc.get("cast_guard") or "").strip()
    if not guard:
        people = [s for s in (doc.get("subjects") or [])
                  if (s.get("type") or "Subject") == "Subject" and (s.get("sid") or "").startswith("S")]
        if not people or not doc.get("props"):
            return base
        guard = ("Every hand, arm and limb visible in the frame belongs to one of the people "
                 "named above, attached to a shoulder and a body that is also in the frame.")
    if not base:
        return guard
    return base.rstrip() + " " + guard


def build_detailed(doc, shots, single=None):
    """single=None 时把多段顺次拼成一条长描述（仅供通读）；
    single=某段时只出该段，段内 [Shot] 从 1 起编号 —— 这才是提交给 H3 的形态。
    """
    style = (doc.get("style") or "").strip()
    room = build_room_anchor(doc)
    prop = build_prop_anchor(doc)
    parts = []
    if style:
        parts.append(style)
    if room:
        parts.append(room)
    if prop:
        parts.append(prop)

    def emit(body, cuts, start, idx, change=""):
        """把一段（主 desc + cuts）拍成 [Shot n] 序列，返回下一个 Shot 序号。"""
        if change:
            parts.append(change)
        body = (body or "").strip()
        if body:
            parts.append("[Shot %d] %s" % (idx, body))
            idx += 1
        cursor = start
        for c in (cuts or []):
            cursor += legal_frames(c.get("after") or 0)
            parts.append("[Shot %d] At %s, the shot cuts to %s%s"
                         % (idx, mmss(cursor), build_shot_prefix(c),
                            (c.get("desc") or "").strip()))
            idx += 1
        return idx

    if single is not None:
        emit(single.get("desc"), single.get("cuts"), 0, 1, build_framing_change(single))
        return "\n".join(parts)

    idx = 1
    cursor = 0
    for sh in shots:
        ch = build_framing_change(sh)
        if sh.get("cuts"):
            idx = emit(sh.get("desc"), sh.get("cuts"), cursor, idx, ch)
        else:
            if ch:
                parts.append(ch)
            body = (sh.get("desc") or "").strip()
            if idx == 1:
                parts.append("[Shot 1] " + body)
            else:
                parts.append("[Shot %d] At %s, the shot cuts to %s"
                             % (idx, mmss(cursor), body))
            idx += 1
        cursor += legal_frames(sh.get("seconds") or 0)
    return "\n".join(parts)


def _used_subjects(subjects, shots):
    """只保留本段 / 本批真正出场的主体（Audio 恒留）。

    V2.8.0：subject_definitions 原先无脑全列。链式里不出现的 Subject 仍被逐字描述，
    模型就照描述把人画进来——EP01 镜 4/5（李时珍单人镜）连出两轮"两个主角"就是这个原因。
    retention 早就按 appears 过滤了，definitions 没跟上，等于半拉子。
    """
    tags = set()
    for sh in shots:
        tags |= set(sh.get("appears") or [])
    keep = []
    for s in subjects:
        if (s.get("type") or "") == "Audio" or s.get("tag") in tags:
            keep.append(s)
    return keep


def assemble_one(doc, shot):
    """单段完整六段式：提交给 H3 的最小单位。"""
    subjects = _used_subjects(list(doc.get("subjects") or []) + list(doc.get("props") or []), [shot])
    fields = {
        "subject_definitions": build_subject_defs(subjects),
        "summary": build_summary(doc),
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
    subjects = _used_subjects(list(doc.get("subjects") or []) + list(doc.get("props") or []), shots)
    fields = {
        "subject_definitions": build_subject_defs(subjects),
        "summary": build_summary(doc),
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
            print("  查到的 SequenceForge 目录：%s" % (SF or "一个都没找到"))
            print("  定位顺序：WINLY_SEQFORGE → WINLY_COMFYUI/custom_nodes → 本脚本同级 → 绘世老路径 → /media /mnt ~ /opt 浅扫")
            print("  修法：export WINLY_SEQFORGE=/路径/ComfyUI/custom_nodes/ComfyUI-minimaxH3-SequenceForge")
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
  "cast_guard": "（可选）Every hand and arm in frame belongs to one of these two men.",
  "soundscape": "A low room hum and the tick of a wall clock continue throughout.",
  "music": "N/A",
  "props": [
    {"tag": 4, "type": "Prop", "name": "the acoustic guitar", "sid": "P1", "pics": [4],
     "desc": "a full-size acoustic guitar with a light amber spruce top, a dark rosewood fingerboard, six steel strings and a slotted headstock carrying three metal pegs on each side, with a small white dot inlay at the fifth fret.",
     "hold": "it rests flat across the student's thighs with its body toward the window, and the teacher's left hand closes around the neck just below the headstock",
     "retention": "its full body, amber top and slotted six-peg headstock are retained at full size."}
  ],
  "shots": [
    {"id": 1, "seconds": 7.292, "appears": [1, 2, 3, 4],
     "desc": "<Subject 1> (S1) sits on a wooden stool facing <Subject 2> (S2) across a music stand. <Subject 1> (S1) says ..., <d>[Chinese] 弦松了。</d>",
     "cuts": [
       {"after": 3.5, "size": "mcu", "angle": "window",
        "desc": "<Subject 2> (S2) keeps both hands loose on his knees ..."}
     ]}
  ]
}

props（V2.4.3）：
    凡剧情里被拿、被看、被修、被递的东西，都必须在 props 里立卡并给参考图。
    只写在正文里 = 每段随机重造：外形漂、颜色漂、还会被切镜裁掉。
    hold 写清「谁持 / 用什么部位 / 在画面哪个位置」，会被编成逐段下发的固定锚。

cuts[].size / angle（V2.4.3）：
    size  wide | full | medium | mcu | close | insert
    angle eye | low | high | ots | window | behind
    不写 = 交给模型自己推景别，细节句会被推成极近特写，全尺寸道具必然出框。

shots[].size（V2.5.0）：
    本段首镜的景别（同一套六档）。写了它，mk_prompt 才能把「首镜什么景别 → 末镜什么景别」
    编译成一句变化句插进正文；不写就只能从第一个 cut 算，首镜景别缺失，变化链路算不出来。
    变化句长这样：
      The frame starts on a medium shot cutting at waist height and tightens to a medium
      close-up cutting at chest height over the segment: the camera pushes in with small
      amplitude at slow speed, and whatever is being handled stays whole inside the frame
      while it happens.
"""

if __name__ == "__main__":
    main()
