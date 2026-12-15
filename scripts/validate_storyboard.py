# -*- coding: utf-8 -*-
"""
H3 分镜/提示词校验器 v2.0 —— 对应《H3分镜与提示词约束条例-v2.md》

用法：
    & "D:\\comfyui_V10.3_整合版（绘世）\\python\\python.exe" validate_storyboard.py 分镜.json

全绿（EXIT 0）才允许提交跑片。红了只能改分镜，不许改脚本。

v2.0 新增 F 系列（官方格式）机检：
    F-01 三段式字段   F-02 时间戳与切镜词   F-03 运镜三维   F-04 说话人 ID
    F-05 对白 <d>     F-06 声景具体化       F-07 配乐去情绪词  D-10 脸贴脸

分镜 JSON 格式：
{
  "project": "EP01-P2",
  "scene": "琴行教室",
  "fps": 24, "width": 736, "height": 416,
  "global": "全局提示词",
  "negative": "（可选，写了会报警告：本工作流不生效）",
  "shots": [
    {
      "id": 1,
      "seconds": 7.292,
      "text": "integrated_multimodal_description: [Shot 1] ... \\n\\noverall_soundscape: ... \\n\\nnon_diegetic_music: ...",
      "dialogue": [ {"who": "Lin Zeye (S1)", "line": "弦松了。", "at": 2.0} ]
    }
  ]
}
"""
import json
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

ERROR = "ERROR"
WARN = "WARN"

issues = []


def add(level, rule, where, detail, fix):
    issues.append(dict(level=level, rule=rule, where=where, detail=detail, fix=fix))


# ==========================================================================
# 一、物理硬约束
# ==========================================================================

def check_frames(shots, fps):
    for s in shots:
        sid = s.get("id")
        sec = s.get("seconds")
        if not isinstance(sec, (int, float)):
            add(ERROR, "H-02", "段%s" % sid, "缺少 seconds", "补上该段时长（秒）")
            continue
        frames = round(float(sec) * fps)
        if (frames - 5) % 17 != 0:
            near = round((frames - 5) / 17) * 17 + 5
            add(ERROR, "H-01", "段%s" % sid,
                "%.3f 秒 = %d 帧，不满足 17k+5" % (sec, frames),
                "改成 %.3f 秒（%d 帧）" % (near / fps, near))
        if frames < 124:
            add(ERROR, "H-02", "段%s" % sid,
                "%d 帧 < 124，低于模型可用区间" % frames, "至少 124 帧（5.167 秒）")
        if frames > 362:
            add(ERROR, "H-02", "段%s" % sid,
                "%d 帧 > 362，后段内容必被吞成定格" % frames, "拆成两段，每段 ≤362 帧")


def check_frame_level(doc):
    shots = doc.get("shots") or []
    if len(shots) > 16:
        add(ERROR, "H-03", "整份", "共 %d 段，超过 MAX_CHUNKS=16" % len(shots), "拆成两次提交")
    for k in ("width", "height"):
        v = doc.get(k)
        if isinstance(v, int) and v % 32 != 0:
            add(ERROR, "H-04", "整份", "%s=%d 不是 32 的倍数" % (k, v),
                "改成 32 的倍数，如 736×416 / 1280×704")
    fps = doc.get("fps", 24)
    if fps != 24:
        add(ERROR, "H-06", "整份", "fps=%s，本条工作流固定 24" % fps, "改回 24")


# ==========================================================================
# 二、global 禁项
# ==========================================================================

GLOBAL_BAN = [
    (r"exactly\s+(one|two|three|four)\s+(people|man|men|person|persons)", "W-01/D-05",
     "global 写人物数量锁", "删掉数量锁，人物只在本段正文里按需描述"),
    (r"nobody\s+else", "W-01/D-05", "global 写 nobody else", "删掉，改为正向描述本段在场的人"),
    (r"no\s+(third|second|other|extra)\s+(person|people|student|man)", "W-01/D-05",
     "global 写排除性人数约束", "删掉"),
    (r"every\s+frame\s+must\s+contain", "W-01/D-05",
     "global 写 every frame must contain（跨段强制）", "删掉"),
    (r"dialogue\s+is\s+spoken", "W-02/D-04", "global 写声音策略", "把声音策略下沉到每段正文"),
    (r"each\s+speaker\s+says", "W-02/D-04", "global 写 each speaker says", "删掉，下沉到段内"),
    (r"no\s+extra\s+words", "W-02/D-04", "global 写 no extra words（无效且反向诱导）", "删掉"),
    (r"no\s+improvisation", "W-02/D-04", "global 写 no improvisation（元指令无效）", "删掉"),
    (r"clearly\s+audible", "W-02", "global 写 clearly audible（音量指令无效）", "删掉，音量交给后期"),
    (r"exactly\s+five\s+fingers", "B-03", "global 写 exactly five fingers（元指令无效）", "删掉，靠改构图"),
    (r"anatomically\s+correct", "B-03", "global 写 anatomically correct（元指令无效）", "删掉"),
    (r"must\s+match\s+the\s+reference", "B-03", "global 写 must match the reference", "删掉"),
]


def check_global(doc):
    g = doc.get("global") or ""
    for pat, rule, detail, fix in GLOBAL_BAN:
        m = re.search(pat, g, re.I)
        if m:
            add(ERROR, rule, "global", "%s：…%s…" % (detail, m.group(0)[:60]), fix)
    # global 里写焦段/机位高度同样违规：它会被复制进每一段
    for pat, detail in LENS_BAN:
        m = re.search(pat, g, re.I)
        if m:
            add(ERROR, "F-03/D-09", "global",
                "global 里%s：…%s…（会被复制进每一段）" % (detail, m.group(0)),
                "改成运镜类型词 + 幅度 + 速度，如 Push In with small amplitude at slow speed")
    if len(g) > 1200:
        add(WARN, "W-01", "global",
            "global 长 %d 字符，偏长，会稀释段正文" % len(g),
            "压到 800 字符以内")


# ==========================================================================
# 三、段内行为
# ==========================================================================

SPEECH_WORDS = re.compile(
    r"\b(dialogue|speaks?|speaking|says?|saying|talk|talks|talking|"
    r"whispers?|mutter|mutters|answers?|replies|voice)\b", re.I)


def check_silent(shots):
    for s in shots:
        sid = s.get("id")
        dlg = s.get("dialogue") or []
        text = s.get("text") or ""
        has_d_tag = bool(re.search(r"<d>\s*\[", text))
        if len(dlg) == 0 and not has_d_tag:
            hits = sorted(set(w.lower() for w in SPEECH_WORDS.findall(text)))
            if hits:
                add(ERROR, "W-02/D-04", "段%s" % sid,
                    "安静段正文仍出现 %s" % "/".join(hits),
                    "整段删掉所有说话类词汇，只写正向声景")


def check_dialogue(shots, fps):
    for s in shots:
        sid = s.get("id")
        dlg = s.get("dialogue") or []
        if len(dlg) > 3:
            add(ERROR, "B-02", "段%s" % sid,
                "台词 %d 句，超过每段 3 句上限" % len(dlg), "把第 4 句挪到相邻段")
        sec = s.get("seconds") or 1
        if len(dlg) and len(dlg) / float(sec) > 0.28:
            add(WARN, "B-02", "段%s" % sid,
                "%.1f 秒塞 %d 句，语速偏挤" % (sec, len(dlg)), "拆段或减句")
        for i, d in enumerate(dlg, 1):
            line = (d.get("line") or "").strip()
            if not line:
                add(ERROR, "W-07", "段%s 第%d句" % (sid, i), "台词为空", "补上台词原文")
            if len(line) > 20:
                add(WARN, "W-07", "段%s 第%d句" % (sid, i),
                    "台词 %d 字，偏长（建议 ≤15 字）" % len(line), "拆成两句短句")
            if not d.get("who"):
                add(ERROR, "W-07", "段%s 第%d句" % (sid, i), "未标说话人", "补上 who")
            at = d.get("at")
            if at is not None and isinstance(sec, (int, float)) and at > sec:
                add(ERROR, "W-07", "段%s 第%d句" % (sid, i),
                    "台词时间点 %.2f 秒超出段长 %.2f 秒" % (at, sec), "改到段内")


RECURSION = [
    (r"\bagain\s+and\s+again\b", "W-04/D-03"), (r"\bover\s+and\s+over\b", "W-04/D-03"),
    (r"\brepeats?\s+(this|it|the\s+same)\b", "W-04/D-03"),
    (r"\bkeeps?\s+(?:on\s+)?(trying|doing)\b", "W-04/D-03"),
    (r"\b(?:tries?|trying)\s+again\b", "W-04/D-03"),
    (r"\bagain,\s*once\b", "W-04/D-03"), (r"\bonce,\s*twice\b", "W-04/D-03"),
    (r"\btwice,?\s+(?:a\s+third|three)\b", "W-04/D-03"),
    (r"\b(?:three|four|five|six)\s+(?:more\s+)?(?:times|attempts?|tries)\b", "W-04/D-03"),
    (r"\b(?:a|the)\s+(?:third|fourth|fifth|sixth)\s+(?:attempt|try|time)\b", "W-04/D-03"),
    (r"\bfor\s+the\s+(?:third|fourth|fifth)\s+time\b", "W-04/D-03"),
]


def check_recursion(shots):
    for s in shots:
        sid = s.get("id")
        text = s.get("text") or ""
        for pat, rule in RECURSION:
            m = re.search(pat, text, re.I)
            if m:
                add(ERROR, rule, "段%s" % sid,
                    "递归动作写法：…%s…" % m.group(0), "只写最终那一下的画面状态")


HAND_BAD = [
    (r"tight\s+on\s+(two\s+pairs|hands|the\s+hands)", "主动要求手部特写"),
    (r"close\s+(?:work\s+)?on\s+(?:the\s+)?hands", "主动要求手部特写"),
    (r"two\s+pairs\s+of\s+hands", "两只手同框"),
    (r"both\s+hands\s+(?:in|inside)\s+(?:frame|shot)", "两只手同框"),
    (r"(?:his|her|the)\s+(?:right|left)?\s*hands?\s+only", "只手独占画面"),
    (r"wrist[- ]to[- ]fingertip", "手部贴脸级特写"),
    (r"hands?\s+(?:fills?|fills?\s+up)\s+the\s+(?:frame|shot)", "手部占满画面"),
    (r"fingers?\s+(?:fills?|fills?\s+up)\s+the\s+(?:frame|shot)", "手指占满画面"),
]


def check_hands(shots):
    for s in shots:
        sid = s.get("id")
        text = s.get("text") or ""
        for pat, detail in HAND_BAD:
            m = re.search(pat, text, re.I)
            if m:
                add(ERROR, "W-05/D-02", "段%s" % sid,
                    "%s：…%s…" % (detail, m.group(0)),
                    "改成中景、只拍一只手的侧面，或直接不拍手")


NEG_PRESENCE = [
    r"does\s+not\s+appear", r"is\s+not\s+in\s+the\s+(frame|shot)",
    r"not\s+visible\s+in\s+this\s+shot", r"he\s+is\s+absent", r"nobody\s+speaks",
]


def check_negative_presence(shots):
    for s in shots:
        sid = s.get("id")
        text = s.get("text") or ""
        for pat in NEG_PRESENCE:
            m = re.search(pat, text, re.I)
            if m:
                add(ERROR, "W-08/B-04", "段%s" % sid,
                    "否定式指令压不住正向描述：…%s…" % m.group(0),
                    "删掉排除句，只正向写这一镜里有谁、做什么")


# ==========================================================================
# 三·五、跨段交接与朝向（V2.3.0 新增）
# ==========================================================================

ROOM_AXES = ["north", "east", "south", "west", "center"]
HANDOFF_KEYS = ["camera", "anchors", "positions", "hands"]
# W-09 比对用的噪词：这些词在正文里到处都是，命中不算"提到固定物"
ANCHOR_STOP = set(("the", "and", "with", "its", "wall", "walls", "room", "floor",
                   "one", "two", "beside", "behind", "under", "beneath", "near",
                   "holding", "side", "patch"))

# 罗盘角度与画面左右：前者模型不认，后者镜头一翻就反，两条都废掉
COMPASS_BAN = [
    (r"\b\d{1,3}\s*(?:degrees?|°)\b", "写了具体角度（罗盘度数模型不认，只会搅乱朝向）"),
    (r"\b(?:frame|screen)\s*(?:left|right)\b", "写了 frame left / right（镜头一翻就反）"),
    (r"\b(?:left|right)\s+of\s+(?:the\s+)?(?:frame|screen)\b", "写了 left / right of frame（镜头一翻就反）"),
    (r"画(?:面)?\s*(?:左|右)(?:侧|边|方|下|上|前|后)", "写了画面左右方位（镜头一翻就反）"),
    (r"(?:南|北|东|西)\s*偏\s*(?:东|南|西|北)?\s*\d", "写了罗盘偏角（模型不认）"),
]


def descs_of(sh):
    """一段的所有正文（主 desc + cuts）。"""
    return [sh.get("desc") or ""] + [c.get("desc") or "" for c in (sh.get("cuts") or [])]


def check_compass(shots):
    """禁罗盘角度与画面左右，只许绝对方位 + 固定物锚。

    出处：short-drama-director/references/blocking-direction.md §★ 四铁律。
    """
    for s in shots:
        sid = s.get("id")
        for body in descs_of(s):
            if not body:
                continue
            for pat, detail in COMPASS_BAN:
                m = re.search(pat, body, re.I)
                if m:
                    add(ERROR, "F-04", "段%s" % sid,
                        "%s：…%s…" % (detail, m.group(0)),
                        "改成绑定本场固定物：面向门口 / 背对窗 / 身体朝她转了半圈")
                    break


def check_handoff(doc, shots):
    """多段稿必须有房间基准，段 2 起必须有末态交接快照。

    出处：short-drama-director/references/cross-segment-spatial-handoff.md §五。
    段 2 起若靠回忆段 1 正文，极易把"谁站哪侧、手里拿什么"记串，
    H3 又是 latent 直切，串味会原样拍进成片。
    """
    if len(shots) < 2:
        return

    b = doc.get("blocking")
    if not isinstance(b, dict):
        add(ERROR, "H-07", "整份",
            "多段稿缺顶层 blocking（房间基准）",
            "加 blocking：north/east/south/west/center 五个方位各绑一个固定物，"
            "如 north=door frame, east=tall window")
    else:
        miss = [k for k in ROOM_AXES if not str(b.get(k) or "").strip()]
        if miss:
            add(ERROR, "H-07", "整份",
                "房间基准缺方位：%s" % miss,
                "五个方位都要绑固定物；缺一个，段 2 起的绝对方位就没有参照")

    for s in shots[1:]:
        sid = s.get("id")
        h = s.get("handoff")
        if not isinstance(h, dict):
            add(ERROR, "H-08", "段%s" % sid,
                "段 2 起缺 handoff 末态交接快照",
                "加 handoff：camera / anchors(≥2 个固定可见锚) / positions / hands；"
                "空手也要写空手")
            continue
        miss = [k for k in HANDOFF_KEYS if not h.get(k)]
        if miss:
            add(ERROR, "H-08", "段%s" % sid,
                "交接快照缺字段：%s" % miss,
                "四字段齐全才叫快照：camera（本段末机位侧）/anchors（固定可见锚）"
                "/positions（末态站位）/hands（左右手持物）")

    # W-09：段 2+ 正文一个本场固定物都没提到 → 空间锚可能断了
    if isinstance(b, dict):
        toks = set()
        for k in ROOM_AXES:
            v = str(b.get(k) or "")
            for w in re.findall(r"[a-z\u4e00-\u9fff]{3,}", v.lower()):
                if w not in ANCHOR_STOP:
                    toks.add(w)
        if toks:
            for s in shots[1:]:
                body = " ".join(descs_of(s)).lower()
                if not any(t in body for t in toks):
                    add(WARN, "W-09", "段%s" % (s.get("id")),
                        "本段正文没提到任何本场固定物（门框/窗/桌/凳这类锚）",
                        "把其中一个固定物写进第一镜，做绝对方位参照")


# ==========================================================================
# 四、F 系列：官方格式（v2.0 新增）
# ==========================================================================

# ---- F-01 三段式字段 ----
FIELD_DESC = "integrated_multimodal_description"
FIELD_SOUND = "overall_soundscape"
FIELD_MUSIC = "non_diegetic_music"


# ==========================================================================
# 三·六、道具与景别（V2.4.3 新增）
# ==========================================================================
#
# 病灶（P1 实测）：
#   13 秒 段 2 切镜后，吉他只剩琴颈琴头悬在老师手里，琴身整块消失，
#          学生两手搭在膝盖上还在"被调弦"——物理不成立。
#          因为吉他从来没立过卡：appears 里没有它、subjects 里没有它、没有参考图，
#          每段随机重造；cut 又只写「六颗弦钮 + 木纹」这种细节句，模型自动推成极近特写。
#   47 秒 段 7 手部特写写「His hand hangs there…」，那只手没接在谁身上，
#          模型凭空长出一只无躯干巨手 + 六指，背景里老师自己还有一双手——画面三只手。
#
# 所以这一组只做一件事：把「道具」和「肢体」从散文里拎出来，变成有卡、有归属、有景别的东西。

# 强道具词表：正文提到就必须立卡。只收物件级名词，避开 cup/box 这类顺手摆设。
PROP_LEX = [
    "guitar", "ukulele", "violin", "viola", "cello", "erhu", "pipa", "guzheng", "banjo",
    "saxophone", "flute", "trumpet", "harmonica", "metronome", "tuner", "capo", "plectrum",
    "knife", "cleaver", "blade", "scalpel", "dagger", "sword",
    "smartphone", "phone handset", "laptop", "tablet computer",
    "letter", "envelope", "diary", "ledger", "folder", "contract",
    "photograph", "old photo", "portrait frame", "talisman", "incense burner", "candle",
    "suitcase", "handbag", "briefcase", "cardboard box", "bottle", "flask", "teapot",
    "umbrella", "cane", "crutch", "wheelchair", "stretcher",
    "pistol", "rifle", "cigarette", "lighter", "bouquet",
]
# 这些组合是场景固定物，不是被拿动的道具，命中要跳过
PROP_FIXTURE = ("rack", "stand", "hanger", "hook", "shelf", "cabinet", "case holder")
# 这些前置词说明命中是解剖/固定说法，不是道具（shoulder blade 是肩胛骨）
PROP_PREFIX = ("shoulder ",)

# 极近细节词：写这些就是在要求「看清局部」，没配 insert/close 必然把整件东西推出框
DETAIL_WORDS = [
    "headstock", "tuning peg", "tuning pegs", "peg", "pegs", "fret", "frets", "fingerboard",
    "inlay", "bridge saddle", "nut", "soundhole", "sound hole", "rosin", "grain", "wood grain",
    "木纹", "琴头", "品丝", "弦钮", "指板",
]

# 肢体特写信号：镜头在拍这一块，必须同片段绑 <Subject n>
STRONG_LIMB = [
    "back of his hand", "back of her hand", "back of the hand", "hand hangs", "hand hanging",
    "his hand only", "her hand only", "fingers fill", "fingers fills", "wrist to fingertip",
]
# 常驻生理特征：人物卡自带的细节，同片段有主体就行，不强求 40 字符内
WEAK_LIMB = ["knuckle", "knuckles", "callus", "calluses", "wrist", "forearm",
             "fingertip", "fingertips"]

# V2.6.9 接触词：写了这些才算把「手怎么碰着东西」写清楚（W-19 用）
CONTACT_WORDS = [
    "press", "presses", "pressing", "pressure", "rest", "rests", "resting", "hold", "holds",
    "holding", "grip", "grips", "gripping", "grasp", "grasps", "grasping", "cup", "cups",
    "cupping", "touch", "touches", "touching", "contact", "contacts", "against", "closed around",
    "wrapped around", "flat across", "slides along", "braced", "leaning",
    "按", "按住", "按着", "托", "托着", "握", "握住", "握着", "捏", "抵", "搭在", "贴着", "压在",
]
# 肢体部位：出现即意味着「人在这件东西旁边」
HAND_PART = [
    "hand", "hands", "finger", "fingers", "fingertip", "fingertips", "palm", "thumb", "thumbs",
    "knuckle", "knuckles", "forearm", "wrist",
    "手", "手指", "指尖", "指节", "掌", "拇指", "前臂",
]

SENT_SPLIT = re.compile(r"(?<=[.!?;])\s+")


def sentences(text):
    return [x.strip() for x in SENT_SPLIT.split(text or "") if x.strip()]


def frags(text):
    """按句 + </d> 台词尾切片段。台词结束后换指代时，模型最容易跟丢。"""
    t = re.sub(r"</d>\s*", "</d>\u0001", text or "")
    out = []
    for part in t.split("\u0001"):
        out.extend(SENT_SPLIT.split(part))
    return [x.strip() for x in out if x.strip()]


def prop_cards(doc):
    """props 立卡表：{词: tag}。

    name 写「the acoustic guitar」时，正文里往往只说「the guitar」，
    所以全名和末位名词都登记，否则 P-01 会把同一件东西判成没立卡。
    """
    tbl = {}
    for p in (doc.get("props") or []):
        tag = p.get("tag")
        nm = (p.get("name") or "").strip().lower()
        nm = re.sub(r"^(the|a|an)\s+", "", nm)
        if nm:
            tbl[nm] = tag
            words = nm.split()
            if len(words) > 1 and len(words[-1]) >= 3:
                tbl.setdefault(words[-1], tag)
        for a in (p.get("aliases") or []):
            a = (a or "").strip().lower()
            if a:
                tbl[a] = tag
    return tbl


def find_prop_mentions(text, card_tbl):
    """返回 [(词, tag_or_None, 片段)]，跳过 guitar rack / guitar stand / shoulder blade 这类组合。"""
    out = []
    low = (text or "").lower()
    words = set(PROP_LEX) | set(card_tbl)
    for w in words:
        for m in re.finditer(r"\b" + re.escape(w) + r"\b", low):
            tail = low[m.end():m.end() + 20]
            if any(f in tail for f in PROP_FIXTURE):
                continue
            head = low[max(0, m.start() - 12):m.start()]
            if any(head.endswith(p) for p in PROP_PREFIX):
                continue
            out.append((w, card_tbl.get(w), low[max(0, m.start() - 30):m.end() + 30]))
    return out


def check_props(doc, shots):
    """P-01 道具未立卡 / P-02 缺持有句 / P-03 细节句没景别 / P-04 肢体无归属 / P-05 切镜缺景别。"""
    cards = prop_cards(doc)

    for s in shots:
        sid = s.get("id")
        appears = s.get("appears") or []
        bodies = [("主镜", s.get("desc") or "")]
        for c in (s.get("cuts") or []):
            bodies.append(("切镜%ss" % c.get("after"), c.get("desc") or ""))

        for where, body in bodies:
            if not body:
                continue
            # P-01：正文用到的道具必须立卡，且本段 appears 必须带上它
            for w, tag, frag in find_prop_mentions(body, cards):
                if tag is None:
                    add(ERROR, "P-01", "段%s %s" % (sid, where),
                        "用了道具「%s」但 props 里没立卡：…%s…" % (w, frag),
                        "props 里加一条 {tag, type:\"Prop\", name, pics:[槽号], desc（材质/颜色/尺寸写死）, "
                        "hold（谁持·用什么部位·在画面哪）}，并出一张不带手的道具卡挂进配置 refs")
                    break
                if tag not in appears:
                    add(ERROR, "P-01", "段%s %s" % (sid, where),
                        "本镜用到道具「%s」（tag %s），但本段 appears 没写它——这一段就不会挂道具参考图，外形照漂"
                        % (w, tag),
                        "把 tag %s 加进本段 appears，并在配置 refs 里给它一个槽位"
                        % tag)
                    break

            # P-04：肢体特写必须就近绑定 <Subject n>
            # 段 7 原文「<Subject 2> says, <d>…。</d> His hand hangs there…」——
            # 台词结束换了指代，模型接不住，直接长出一只不带躯干的巨手 + 六指。
            for fr in frags(body):
                low = fr.lower()
                if re.search(r"<\s*Subject\s*\d+\s*>", fr):
                    continue
                strong = [w for w in STRONG_LIMB if w in low]
                weak = [w for w in WEAK_LIMB if w in low]
                if strong:
                    add(ERROR, "P-04", "段%s %s" % (sid, where),
                        "肢体特写「%s」所在片段没有 <Subject n>，模型不知道这只手接在谁身上——"
                        "实测会长出无躯干巨手 + 六指：…%s…" % (strong[0], fr[:100]),
                        "把主体标签挪到手部动作前面（如 <Subject 2> (S2) keeps his right hand hanging "
                        "over the strings…），并给出看得见肩膀或躯干的角度")
                    break
                if weak:
                    add(WARN, "W-13", "段%s %s" % (sid, where),
                        "肢体细节（%s）所在片段只有代词，没有 <Subject n>：…%s…"
                        % ("/".join(weak[:2]), fr[:80]),
                        "补一次主体标签，免得模型把这只手挂到别人身上")
                    break

            # P-03：极近细节句必须配 insert/close，否则整件道具出框
            detail_hit = [w for w in DETAIL_WORDS if w in body.lower()]
            owns_prop = bool(find_prop_mentions(body, cards))
            if detail_hit and owns_prop:
                own_size = None
                if where != "主镜":
                    for c in (s.get("cuts") or []):
                        if (c.get("desc") or "") == body:
                            own_size = (c.get("size") or "").lower()
                else:
                    # V2.5.0：主镜的景别现在写在段级 size 上，不接进来就会永远报 P-03
                    own_size = (s.get("size") or "").strip().lower()
                if own_size not in ("insert", "close"):
                    add(WARN, "P-03", "段%s %s" % (sid, where),
                        "细节句（%s）没配 insert/close 景别，模型会自己推成极近特写，整件道具被裁出框"
                        % "/".join(detail_hit[:3]),
                        "要么给这一镜写 size:\"insert\"，要么把细节句改成「整件都在画面里」的整体描述")

        # P-02：立了卡的道具在本段出现，就必须有持有句
        for tag in sorted(set(t for t in cards.values() if t is not None)):
            if tag not in appears:
                continue
            nms = [k for k, v in cards.items() if v == tag]
            joined = " ".join(b for _w, b in bodies)
            hold_ok = False
            for sent in sentences(joined):
                low = sent.lower()
                if not any(re.search(r"\b" + re.escape(nm) + r"\b", low) for nm in nms):
                    continue
                if re.search(r"<\s*Subject\s*\d+\s*>", sent) or re.search(r"\b(his|her|their)\b", low):
                    hold_ok = True
                    break
            if not hold_ok:
                add(ERROR, "P-02", "段%s" % sid,
                    "立了卡的道具「%s」（tag %s）在本段出场，但正文没有一句写清谁持、怎么持、在画面哪"
                    % (nms[0], tag),
                    "补一句正向持有句：如「<Subject 4> rests flat across <Subject 2> (S2)'s thighs, "
                    "its body toward the window, <Subject 1> (S1)'s left hand closed around the neck」")

        # P-05：含道具或细节的切镜必须写景别
        for c in (s.get("cuts") or []):
            body = c.get("desc") or ""
            if not body:
                continue
            needs = bool(find_prop_mentions(body, cards)) or any(w in body.lower() for w in DETAIL_WORDS)
            if not needs:
                continue
            if not (c.get("size") or "").strip():
                add(ERROR, "P-05", "段%s 切镜%ss" % (sid, c.get("after")),
                    "这一镜涉及道具/细节，但没写 size，景别交给模型自己猜",
                    "加 size: wide|full|medium|mcu|close|insert（必要时再加 angle: eye|low|high|ots|window）")
            elif not (c.get("angle") or "").strip():
                add(WARN, "W-12", "段%s 切镜%ss" % (sid, c.get("after")),
                    "写了景别但没写机位方向",
                    "加 angle：eye|low|high|ots|window|behind；不写时段间机位靠模型猜，容易越轴")


# ==========================================================================
# 三·七、视觉三条（V2.5.0 新增）
# ==========================================================================
#
# 出处：OpenMontage skills/creative/prompting/seedance-prompting.md
#   ①「Repeat identity verbatim across every shot」——模型把每个 Shot 当冷启动，
#     代词和「the same character」它接不住；这是 47 秒凭空长手的第二个成因。
#   ②「What to avoid」三行：一镜四件以上并发动作 / 画面内可读文字 / 冲突光照。
#
# 为什么单开一组而不是并进 P 系列：
#   P 系列查的是「东西有没有卡、有没有归属」，这组查的是「这一镜本身说不说得清」。

PRONOUN_START = re.compile(r"^\s*(his|her|he|she|him|hers|they|their|them)\b", re.I)

LIGHT_BRIGHT = ["sunlight", "daylight", "bright", "sunny", "morning light",
                "afternoon light", "backlit by the window", "sun on the floor"]
LIGHT_DARK = ["neon", "at night", "midnight", "darkness", "in the dark",
              "dim light", "low light", "shadowy", "unlit"]

TEXT_IN_FRAME = [
    (r"\bsign\b[^.]{0,40}?\b(?:reads|says)\b", "画面要出现可读招牌"),
    (r"\b(?:banner|poster|label|card|notice)\b[^.]{0,40}?\b(?:reads|says)\b", "画面要出现可读文字"),
    (r"\btext\s+on\s+(?:the\s+)?(?:screen|wall|paper|board|poster)\b", "画面要出现可读文字"),
    (r"\breading\s+[\"“]", "画面要出现可读文字"),
    (r"写着|字样|贴着.{0,8}字", "画面要出现可读中文"),
]

AND_CHAIN = re.compile(r"\band\b", re.I)
# W-17（单句 and 链）实测误报率太高：正常叙述里 and 连并列名词/形容词，
# 一镜 4 句的稿子几乎每段都会中——这类密度问题已由 W_BEAT_DENSE 与 B-05 管，故不启用。
AND_CHAIN = None


def check_contact(doc, shots):
    """W-19 持物镜头没写接触：手和东西同句、却没有接触词。

    V2.6.9 依据《条例 v2.2》：模型只知道「该有手、该有琴」，会把两者各画完整再叠在一起
    ——EP01-P1 的左手消失、吉他穿胸口、手臂插琴身、指板末端断弦，全是这一条缺的。
    """
    cards = prop_cards(doc)
    for s in shots:
        sid = s.get("id")
        bodies = [("", s.get("desc") or "")]
        for c in (s.get("cuts") or []):
            bodies.append((" 切镜%ss" % c.get("after"), c.get("desc") or ""))
        for where, body in bodies:
            if not body:
                continue
            for sent in re.split(r"[.!?。！？\n]+", body):
                low = sent.lower()
                if not any(re.search(r"\b" + re.escape(w) + r"\b", low) for w in HAND_PART):
                    continue
                if not find_prop_mentions(sent, cards):
                    continue
                if any(w in low for w in CONTACT_WORDS):
                    continue
                add(WARN, "W-19", "段%s%s" % (sid, where),
                    "手和道具出现在同一句，却没有接触词：%s…" % sent.strip()[:60],
                    "补接触句六要素——部位（指节/掌根）＋承物面（构件）＋方向＋力＋相对位置（谁挡谁、最小间距）＋可见后果（如 press down on the fretboard, the neck passing in front of <Subject 2> (S2)'s chest at least a hand's width clear of it）")


def check_v3_visual(doc, shots):
    """P-06 切镜裸代词 / P-07 段级 size 缺失 / B-05 段内切镜过量 / W-15 冲突光照 / W-16 可读文字 / W-17 单句动作堆叠。"""
    for s in shots:
        sid = s.get("id")
        sec = float(s.get("seconds") or 0)
        cuts = s.get("cuts") or []
        bodies = [("主镜", s.get("desc") or "")]
        bodies += [("切镜%ss" % c.get("after"), c.get("desc") or "") for c in cuts]

        # P-06：切镜第一句以人称代词开头，前面没有 <Subject n>
        for c in cuts:
            d = (c.get("desc") or "").strip()
            if not d:
                continue
            parts = sentences(d)
            first = parts[0] if parts else d
            if not PRONOUN_START.match(first):
                continue
            if re.search(r"<\s*Subject\s*\d+\s*>", first):
                continue
            if any(w in first.lower() for w in STRONG_LIMB):
                continue  # 肢体句 P-04 已经报过，不重复
            add(ERROR, "P-06", "段%s 切镜%ss" % (sid, c.get("after")),
                "切镜第一句以人称代词开头，前面没有 <Subject n>：…%s…" % first[:90],
                "重挂身份锚，如「<Subject 2> (S2) keeps his right hand hanging over the strings…」；"
                "模型把每个 Shot 当冷启动，His / the same man 这类指代它接不住")

        # P-07：切镜都写了 size，段级却没写 —— 首镜景别缺，变化链路算不出来
        if cuts and not (s.get("size") or "").strip():
            if all((c.get("size") or "").strip() for c in cuts):
                add(WARN, "P-07", "段%s" % sid,
                    "切镜都写了景别，但段级没写 size：首镜是什么景别不知道，段内从哪收到哪算不出来",
                    "给本段加 size（wide|full|medium|mcu|close|insert）；"
                    "mk_prompt 会把「The frame starts on … and tightens to …」整句补进提示词")

        # B-05：段内切镜过量（v3 稿原来没有这条，老格式的 B-01 只看 text 字段）
        n_shot = 1 + len(cuts)
        if n_shot > max(2, int(sec / 4)):
            add(WARN, "B-05", "段%s" % sid,
                "%.1f 秒内塞了 %d 个镜头" % (sec, n_shot),
                "一段只留一个主要动作；密到这一步，动作一致性会崩，删一个动作或挪到下一段")

        # W-15 / W-16 / W-17：逐镜正文
        for where, body in bodies:
            if not body:
                continue
            low = body.lower()

            hit_b = [w for w in LIGHT_BRIGHT if w in low]
            hit_d = [w for w in LIGHT_DARK if w in low]
            if hit_b and hit_d:
                add(WARN, "W-15", "段%s %s" % (sid, where),
                    "同一镜里光照冲突（%s vs %s）：模型只会取一个，另一个等于白写" % (hit_b[0], hit_d[0]),
                    "锁死一个光源：要么全窗光，要么全是暗部，别在一镜里两头押")

            for pat, what in TEXT_IN_FRAME:
                m = re.search(pat, body, re.I)
                if m:
                    add(WARN, "W-16", "段%s %s" % (sid, where),
                        "%s（…%s…）：横版模型烧不准可读字，会糊成色块或乱码" % (what, m.group(0)[:40]),
                        "文字交给后期字幕/贴图；画面里只写形状和位置，别要求它认得出来")
                    break


# ══ 人物层（V2.5.3 新增）═══════════════════════════════════════════
# 来源：v4 稿实跑暴露的三处硬伤——段 3 起学生整段消失、肩上手印落到老师胸口、
#      段 8 末帧一根巨指伸进画面。三条都不是「字写错了」，而是「字写给了错的人，
#      或者写在了物理上装不下那个人的景别里」。
# 前面的 P 系列管「东西有没有卡、有没有归属」，这一组专管「人和景别配不配」。

SIZE_TIGHT = ("close", "insert")
GARMENT_WORDS = ("shirt", "t-shirt", "tee", "trousers", "jacket", "sleeve",
                 "collar", "fabric", "checked", "plaid", "blazer", "uniform")
BODY_MARK_WORDS = ("mark", "smudge", "stain", "scar", "handprint", "bruise")
# v4 稿把场景也挂在 subjects 里（tag 3 = the guitar classroom），若不排掉，
# 单人的段落会被算成「3 人同场」，P-08 就成了噪音。按名字里的场景词剔除。
SCENE_NOUNS = ("room", "classroom", "hall", "corridor", "street", "office", "park",
               "studio", "shop", "store", "cafe", "kitchen", "bedroom", "house",
               "yard", "alley", "stage", "church", "temple", "forest", "beach",
               "platform", "station", "school", "hospital", "library", "market")
SUBJ_TAG_RE = re.compile(r"<\s*Subject\s*\d+\s*>")
POSSESSIVE_RE = re.compile(r"\b(his|her|their|its)\b", re.I)


def _hit_word(low, words):
    """整词命中，返回第一个命中的词；tee 不会误吃 teen。"""
    for w in words:
        if re.search(r"\b%s\b" % re.escape(w), low):
            return w
    return ""


def check_ensemble(doc, shots):
    """P-08 特写装不下在场的人 / P-09 衣物与身体印记无主体归属 / W-18 只有代词没身份锚。"""
    people = set()
    prop_tags = set()
    for p in (doc.get("props") or []):
        try:
            prop_tags.add(int(p.get("tag")))
        except (TypeError, ValueError):
            continue
    for s in (doc.get("subjects") or []):
        try:
            t = int(s.get("tag"))
        except (TypeError, ValueError):
            continue
        name = (s.get("name") or "").lower()
        if t in prop_tags:
            continue
        if any(re.search(r"\b%s\b" % w, name) for w in SCENE_NOUNS):
            continue
        people.add(t)

    for s in shots:
        sid = s.get("id")
        appear = []
        for t in (s.get("appears") or []):
            try:
                t = int(t)
            except (TypeError, ValueError):
                continue
            if t in people:
                appear.append(t)

        mirrors = [((s.get("size") or "").strip().lower(), s.get("desc") or "", "主镜")]
        for c in (s.get("cuts") or []):
            mirrors.append((((c.get("size") or "").strip().lower()),
                            c.get("desc") or "",
                            "切镜%ss" % c.get("after")))

        # P-08：close / insert 切到锁骨或物体，只装得下一个人
        sizes = [m[0] for m in mirrors if m[0]]
        tight = [x for x in sizes if x in SIZE_TIGHT]
        if len(appear) >= 2 and sizes and len(tight) * 2 >= len(sizes):
            add(ERROR, "P-08", "段%s" % sid,
                "本段 %d/%d 个镜是 close/insert，却声明 %d 人同场（%s）"
                % (len(tight), len(sizes), len(appear), "/".join(tight)),
                "特写切到锁骨或物体，物理上只装得下一个人，模型会把第二个人直接删掉——"
                "v4 段 3 起学生就是这么没的。两人同场的段把 size 抬到 medium 以上；"
                "真要贴脸就用 mcu + ots，并写明前景是谁的肩")

        # P-09 / W-18：衣物与身体印记必须挂到人
        for size_w, body, where in mirrors:
            if not body:
                continue
            for sent in sentences(body):
                low = sent.lower()
                g = _hit_word(low, GARMENT_WORDS)
                b = _hit_word(low, BODY_MARK_WORDS)
                if not (g or b):
                    continue
                if SUBJ_TAG_RE.search(sent):
                    continue
                tag = "%s×%s" % (g, b) if (g and b) else (g or b)
                if POSSESSIVE_RE.search(sent):
                    add(WARN, "W-18", "段%s %s" % (sid, where),
                        "衣物/印记句只有 his/her，没挂 <Subject n>（%s）：…%s…"
                        % (tag, sent[:80]),
                        "两人同场时 his 会被挂到最近的浅色衣服上；把主语写全，"
                        "如「On the right shoulder of <Subject 2> (S2) sits …」")
                else:
                    add(ERROR, "P-09", "段%s %s" % (sid, where),
                        "衣物/印记句既没 <Subject n> 也没所有格（%s）：…%s…"
                        % (tag, sent[:80]),
                        "把主语写死到具体的人：谁的肩、谁的衬衫。"
                        "这种裸句模型只能按「最近的浅灰色衣服」挂——"
                        "v4 就是把学生肩上的手印贴到了老师胸口")


def check_official_fields(shots, doc=None):
    """F-01：按模式分流。挂参考图 = Ref2VA 六段式；纯文生 = T2VA 三字段。"""
    d = doc or {}
    mode = str(d.get("mode") or "").upper()
    if not mode:
        mode = "REF2VA" if (d.get("subjects") or d.get("reference_images")) else "T2VA"
    if mode == "REF2VA":
        required = ["subject_definitions", "summary", "retention_analysis",
                    "detailed_description", "overall_soundscape", "non_diegetic_music"]
        main_field = "detailed_description"
        hint = "Ref2VA 六段式（挂了参考图就必须用这套，三字段会被当成纯文生）"
    else:
        required = ["integrated_multimodal_description",
                    "overall_soundscape", "non_diegetic_music"]
        main_field = "integrated_multimodal_description"
        hint = "T2VA 三字段"
    for s in shots:
        sid = s.get("id")
        t = s.get("text") or ""
        if not re.search(r"\[Shot\s*1\]", t):
            add(ERROR, "F-01", "段%s" % sid,
                "正文没有 [Shot 1]（%s 结构缺失）" % hint,
                "第一句写 [Shot 1] <初始构图与动作>")
        for f in required:
            if not re.search(f + r"\s*:", t, re.I):
                add(ERROR, "F-01", "段%s" % sid,
                    "缺少官方字段 %s:（当前模式判为 %s）" % (f, mode),
                    "补齐六段式，缺一不可" if mode == "REF2VA" else "补齐三字段")
        # F-09：Ref2VA 必须用 <Subject N> 标签，且每个 Subject 要绑到 <Picture k>
        if mode == "REF2VA":
            if not re.search(r"<Subject\s+\d+>", t):
                add(ERROR, "F-09", "段%s" % sid,
                    "Ref2VA 正文没有 <Subject N> 标签",
                    "人物/场景一律写成 <Subject 1> / <Subject 2>，并在 subject_definitions 绑 <Picture k>")
            if re.search(r"<Subject\s+\d+>", t) and not re.search(r"<Picture\s+\d+>", t):
                add(WARN, "F-09", "段%s" % sid,
                    "有 <Subject N> 但本段没出现 <Picture k> 绑定",
                    "subject_definitions 里写 <Subject N> ... in <Picture k>")


def check_ref_length(shots, doc, fps=24):
    """F-12：Ref2VA 的 detailed_description 官方密度建议 每 5 秒 100–350 词（dur/10×200–700）。"""
    d = doc or {}
    mode = str(d.get("mode") or "").upper() or (
        "REF2VA" if (d.get("subjects") or d.get("reference_images")) else "T2VA")
    if mode != "REF2VA":
        return
    for s in shots:
        sid = s.get("id")
        t = s.get("text") or ""
        m = re.search(r"detailed_description\s*:\s*(.*)$", t, re.S | re.I)
        if not m:
            continue
        body = m.group(1)
        en = len(re.findall(r"[A-Za-z']+", body))
        cjk = len(re.findall(r"[\u4e00-\u9fff]", body))
        words = en + int(cjk * 0.6)
        sec = float(s.get("seconds") or 5)
        lo, hi = int(200 * sec / 10.0), int(700 * sec / 10.0)
        if words < lo:
            add(WARN, "F-12", "段%s" % sid,
                "detailed_description 约 %d 词，官方建议 %d–%d 词（%.2fs 段）——过短模型会自己填"
                % (words, lo, hi, sec),
                "补可见细节：光从哪来、谁在哪、手在哪、什么在动")
        elif words > hi:
            add(WARN, "F-12", "段%s" % sid,
                "detailed_description 约 %d 词，超过 %d 词上限，必被 rush" % (words, hi),
                "删修饰句，只留动作链")


def check_body_length(doc, shots):
    """F-13：只量正文（desc + cuts[].desc）。

    F-12 量的是拼好的 detailed_description，模板自带房间锚、道具锚、变化句、
    肢体归属句，加起来一两百词——正文再薄也顶得住阈值。而 v3 稿根本没有
    text 字段，F-12 连跑都跑不起来。结果就是 v10 段 3 正文只有 48 词照样全绿，
    成片里模型自己把学生的脸转正、自己给衬衫添了只手。所以这里单独量正文。
    """
    for s in shots:
        if "desc" not in s:
            continue
        sid = s.get("id")
        parts = [s.get("desc") or ""] + [c.get("desc") or "" for c in (s.get("cuts") or [])]
        body = re.sub(r"<[^>]+>", " ", " ".join(parts))
        en = len(re.findall(r"[A-Za-z']+", body))
        cjk = len(re.findall(r"[\u4e00-\u9fff]", body))
        words = en + int(cjk * 0.6)
        sec = float(s.get("seconds") or 5)
        lo = int(200 * sec / 10.0)
        if words < lo:
            add(WARN, "F-13", "段%s" % sid,
                "正文（主镜+切镜）约 %d 词，低于 %.2fs 段下限 %d 词——模板词数不算，过短模型会自己补空：转脸、添手、加人"
                % (words, sec, lo),
                "补可见细节：光从哪来、谁在哪、手在哪、身上有什么、镜头与主体相对什么")
        hi = int(round(450.0 * sec / 7.292))
        if words > hi:
            add(ERROR, "F-14", "段%s" % sid,
                "正文约 %d 词，超过 %.2fs 段硬上限 %d 词（450 词/7.292 秒折算）——超了模型必 rush，动作被抹平"
                % (words, sec, hi),
                "删修饰与同义堆叠，压到上限以内；宁可少写一句闲笔，不要多写半句形容")


# ---- F-02 时间戳与切镜词 ----
TS_OK = re.compile(r"\bAt\s+\d{1,2}:\d{2}\.\d{3}\b")
TS_BAD = [
    (r"\bAt\s+about\s+\d", "用了 At about N（官方只认 At MM:SS.mmm）"),
    (r"\bAt\s+\d+(?:\.\d+)?\s*(?:s|sec|secs|second|seconds)\b", "用了 At N second（应为 At MM:SS.mmm）"),
    (r"\bAt\s+\d{1,2}:\d{2}(?!\.\d{3})\b", "时间戳缺毫秒三位（应为 MM:SS.mmm）"),
]
CUT_WORDS = [
    "the camera cuts to", "the shot cuts to", "the shot transitions to",
    "the shot changes to", "the shot switches to",
]


def check_timeline(shots):
    for s in shots:
        sid = s.get("id")
        t = s.get("text") or ""
        for pat, detail in TS_BAD:
            m = re.search(pat, t, re.I)
            if m:
                add(ERROR, "F-02", "段%s" % sid, "%s：…%s…" % (detail, m.group(0)),
                    "统一改成 At 00:SS.mmm")
        # 第一镜不许带时间戳
        m1 = re.search(r"\[Shot\s*1\]\s*At\s+\d", t, re.I)
        if m1:
            add(ERROR, "F-02", "段%s" % sid,
                "[Shot 1] 后面直接跟了时间戳（第一个镜头不许加时间）", "删掉 [Shot 1] 的时间戳")
        # 有 [Shot 2+] 但没写切镜词
        shots_n = re.findall(r"\[Shot\s*(\d+)\]", t)
        extra = [n for n in shots_n if n != "1"]
        if extra:
            low = t.lower()
            if not any(w in low for w in CUT_WORDS):
                add(ERROR, "F-02", "段%s" % sid,
                    "出现 [Shot %s] 但没有使用官方切镜词" % "/".join(extra),
                    "用 the camera cuts to / the shot cuts to 等词表内写法")


# ---- F-03 运镜三维词表 ----
CAMERA_TYPES = [
    "zoom in", "zoom out", "push in", "pull out", "pan left", "pan right",
    "truck left", "truck right", "tilt up", "tilt down", "pedestal up",
    "pedestal down", "arc shot", "tracking shot", "static shot",
    "shake slightly", "shake strongly", "pov",
    "roll clockwise", "roll counterclockwise",
]
LENS_BAN = [
    (r"\b\d{2,3}\s*mm\b", "写了焦段（50mm 这类），官方词表不认"),
    (r"\bchest[-\s]height\b", "写了机位高度 chest height，官方词表不认"),
    (r"\beye[-\s]level\b", "写了 eye level，官方词表不认"),
    (r"\bwaist[-\s]level\b", "写了 waist level，官方词表不认"),
    (r"\bshallow\s+depth\s+of\s+field\b", "写了景深描述，官方词表不认"),
    (r"\bhandheld\s+(drift|camera)\b", "写了 handheld drift，官方词表不认"),
]


def check_camera(shots):
    for s in shots:
        sid = s.get("id")
        t = s.get("text") or ""
        low = t.lower()
        for pat, detail in LENS_BAN:
            m = re.search(pat, low)
            if m:
                add(ERROR, "F-03/D-09", "段%s" % sid,
                    "%s：…%s…" % (detail, m.group(0)),
                    "改写成：The camera pushes in with small amplitude at slow speed toward …")
        if "camera" in low and not any(c in low for c in CAMERA_TYPES):
            add(WARN, "F-03", "段%s" % sid,
                "提到 camera 但没用词表内的运镜类型词",
                "从 13 类里选一个：Push In / Pan Left / Static Shot / Arc Shot …")


# ---- F-04 说话人 ID ----
def check_speaker_id(shots):
    seen = {}
    for s in shots:
        sid = s.get("id")
        t = s.get("text") or ""
        dlg = s.get("dialogue") or []
        ids = re.findall(r"\((S\d+(?:\s*,\s*S\d+)*)\)", t)
        has_line = bool(dlg) or bool(re.search(r"<d>\s*\[", t))
        if has_line and not ids:
            add(ERROR, "F-04", "段%s" % sid,
                "有台词但正文没有 (S1)/(S2) 稳定 ID",
                "写成：Lin Zeye (S1) says: <d>[Chinese] …</d>")
        # 跨段 ID 一致性：同一个 who 必须对应同一个 ID
        for d in dlg:
            who = (d.get("who") or "").strip()
            if not who:
                continue
            m = re.search(r"\((S\d+)\)", who)
            if m:
                seen.setdefault(who.split("(")[0].strip(), set()).add(m.group(1))
    for name, id_set in seen.items():
        if len(id_set) > 1:
            add(ERROR, "F-04", "整份",
                "角色 %s 在不同段用了不同 ID：%s" % (name, "/".join(sorted(id_set))),
                "同一角色跨镜头必须固定同一个 (S 编号)")


# ---- F-05 对白 <d> 包裹 ----
def check_d_tag(shots):
    for s in shots:
        sid = s.get("id")
        t = s.get("text") or ""
        dlg = s.get("dialogue") or []
        if dlg and not re.search(r"<d>\s*\[", t):
            add(ERROR, "F-05", "段%s" % sid,
                "台词没有用 <d>[Chinese] …</d> 包裹",
                "改成：says: <d>[Chinese] 弦松了。</d>（原文逐字不改）")
        # <d> 里要有语言标签
        for m in re.finditer(r"<d>(.*?)</d>", t, re.S):
            if not re.match(r"\s*\[[A-Za-z]+\]", m.group(1)):
                add(ERROR, "F-05", "段%s" % sid,
                    "<d> 里缺语言标签：…%s…" % m.group(1)[:30],
                    "写成 <d>[Chinese] …</d>")
        # 旁白必须跟唇形闭合句
        if re.search(r"off-screen\s+voiceover", t, re.I) and "lips remain completely closed" not in t.lower():
            add(ERROR, "F-05", "段%s" % sid,
                "写了画外旁白但没跟 lips remain completely closed",
                "旁白后紧跟：while his lips remain completely closed.")


# ---- F-06 声景具体化 ----
SOUND_VAGUE = [
    (r"^\s*room\s+tone\.?\s*$", "只写了 Room tone"),
    (r"^\s*(ambient|ambience|natural)\s+sound\.?\s*$", "只写了 ambient sound"),
    (r"^\s*n/?a\.?\s*$", "声景写成了 N/A（只有全片静音才可用）"),
]


def check_soundscape(shots):
    for s in shots:
        sid = s.get("id")
        t = s.get("text") or ""
        m = re.search(FIELD_SOUND + r"\s*:\s*(.*?)(?=\n\s*" + FIELD_MUSIC + r"\s*:|\Z)", t, re.S)
        if not m:
            continue
        body = m.group(1).strip()
        if not body:
            add(ERROR, "F-06", "段%s" % sid, "overall_soundscape 为空",
                "写 1–4 句具体声源（环境音+动作音+非语人声）")
            continue
        for pat, detail in SOUND_VAGUE:
            if re.match(pat, body, re.I):
                add(ERROR, "F-06", "段%s" % sid,
                    "overall_soundscape %s，不合格" % detail,
                    "换成具体声源，如：The window latch ticks once; a chair leg scrapes the tile.")
                break
        if len(body) < 40:
            add(WARN, "F-06", "段%s" % sid,
                "overall_soundscape 只有 %d 字符，太薄" % len(body),
                "补到 1–4 句，写清有哪几种声音")


# ---- F-07 配乐去情绪词 ----
MOOD_WORDS = [
    "tense", "sad", "emotional", "dramatic", "melanchol", "somber", "sombre",
    "uplifting", "suspenseful", "haunting", "poignant", "triumphant",
    "紧张", "悲伤", "激动", "压抑", "煽情", "感人",
]


def check_music(shots):
    for s in shots:
        sid = s.get("id")
        t = s.get("text") or ""
        m = re.search(FIELD_MUSIC + r"\s*:\s*(.*)$", t, re.S | re.M)
        if not m:
            continue
        body = m.group(1).strip()
        if not body:
            add(ERROR, "F-07", "段%s" % sid, "non_diegetic_music 为空",
                "没有配乐就写 N/A，有就写配器+速度+力度")
            continue
        low = body.lower()
        for w in MOOD_WORDS:
            if w in low:
                add(ERROR, "F-07", "段%s" % sid,
                    "non_diegetic_music 出现情绪词「%s」" % w,
                    "删掉情绪词，只写配器、速度、节奏、力度变化")
                break


# ---- D-10 脸贴脸 ----
CLOSE_FACE = [
    (r"foreheads?\s+(?:touching|together|pressed|nearly)", "额头相抵"),
    (r"nose\s+to\s+nose", "鼻尖对鼻尖"),
    (r"faces?\s+(?:pressed|close|touching)\s+together", "两张脸贴在一起"),
    (r"cheeks?\s+touching", "脸颊相贴"),
    (r"head\s+to\s+head", "头挨头"),
]


def check_close_face(shots):
    for s in shots:
        sid = s.get("id")
        t = s.get("text") or ""
        for pat, detail in CLOSE_FACE:
            m = re.search(pat, t, re.I)
            if m:
                add(ERROR, "D-10", "段%s" % sid,
                    "两人脸贴脸写法（%s）：…%s…" % (detail, m.group(0)),
                    "改成两人保持一臂以上距离，各自朝向不同方向")


# ---- 主体数（B-01 机检） ----
def check_one_action(shots):
    for s in shots:
        sid = s.get("id")
        t = s.get("text") or ""
        n_shot = len(re.findall(r"\[Shot\s*\d+\]", t))
        sec = s.get("seconds") or 1
        if n_shot > 0 and n_shot > max(2, int(sec / 4)):
            add(WARN, "B-01", "段%s" % sid,
                "%.1f 秒内塞了 %d 个 [Shot]" % (sec, n_shot),
                "一段只留一个人的一个主要动作，砍掉多余切点")


# ---- M-02 negative ----
def check_negative(doc):
    neg = (doc.get("negative") or "").strip()
    if neg:
        add(WARN, "M-02", "整份",
            "填了 %d 字 negative，但本工作流无 negative 入口，完全不生效" % len(neg),
            "整段删掉，改成正向画面描述或改构图")
        if re.search(r"silent\s+audio", neg, re.I) or re.search(r"no\s+dialogue", neg, re.I):
            add(ERROR, "D-04", "整份", "negative 写 silent audio / no dialogue，语义反转", "删掉")


def check_refs(doc):
    refs = doc.get("reference_images") or []
    if len(refs) > 9:
        add(ERROR, "H-05", "整份", "参考图 %d 张，上限 9" % len(refs), "减到 9 张以内")


# ==========================================================================
# 五、v3 稿的官方六段式代跑（V2.4.1 新增）
# ==========================================================================

def check_v3_official(doc, shots):
    """v3 结构化稿也要把官方 8 项跑掉，别让单跑本脚本变成假绿灯。

    历史病灶：v3 分支原来只打印一句「官方检查请跑 mk_prompt.py」，然后照着
    errs 为空就输出「可以提交」。结果是字数下限、<d> 标签、声景、配乐这些
    一项没查，门却报绿。这里直接委托 mk_prompt 逐段组装 + 官方校验。

    返回 True 表示官方 8 项确实跑过了；False 表示没跑起来（已记 WARN，不再报绿）。
    """
    try:
        import mk_prompt as MK
    except Exception as e:
        add(WARN, "OFF-00", "整份", "官方六段式检查没跑起来：%s" % e,
            "本脚本与 mk_prompt.py 同目录时才能代跑；否则必须另跑 mk_prompt.py <json> --check")
        return False

    if not getattr(MK, "OFFICIAL", None):
        add(WARN, "OFF-00", "整份",
            "官方校验器 prompts.py 未载入（%s）" % getattr(MK, "_import_err", "未知原因"),
            "确认 SequenceForge 插件在位；此时官方 8 项等于没查")
        return False

    ran = 0
    for sh in shots:
        text, _fields = MK.assemble_one(doc, sh)
        fr = MK.legal_frames(sh.get("seconds") or 0)
        r = MK.OFFICIAL.validate_text(text, "Ref2VA", fr / MK.FPS, frames=fr)
        for x in (r.get("errors") or []):
            add(ERROR, x.get("code") or "OFF", "段%s" % sh.get("id"),
                x.get("message") or "", "按官方提示改这一段正文（字数/标签/声景/配乐）")
        for x in (r.get("warnings") or []):
            add(WARN, x.get("code") or "OFF", "段%s" % sh.get("id"),
                x.get("message") or "", "核对无误可放行")
        ran += 1
    print("\n（已代跑官方六段式校验：%d 段）" % ran)
    return True


# ==========================================================================
# 主流程
# ==========================================================================

def main():
    if len(sys.argv) < 2:
        print("用法: python validate_storyboard.py 分镜.json")
        sys.exit(2)
    path = sys.argv[1]
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)

    shots = doc.get("shots") or []
    if not shots:
        print("分镜里没有 shots")
        sys.exit(2)

    fps = doc.get("fps", 24)

    # 物理与管道
    check_frame_level(doc)
    check_frames(shots, fps)
    check_global(doc)
    check_refs(doc)
    check_negative(doc)

    # 内容与行为
    check_silent(shots)
    check_dialogue(shots, fps)
    check_recursion(shots)
    check_hands(shots)
    check_negative_presence(shots)
    check_close_face(shots)
    check_one_action(shots)
    check_compass(shots)
    check_handoff(doc, shots)
    if any("desc" in s for s in shots):
        check_props(doc, shots)
        check_contact(doc, shots)
        check_v3_visual(doc, shots)
        check_ensemble(doc, shots)
        check_body_length(doc, shots)

    # 分镜 v3（结构化：subjects + shots[].desc）—— 官方 8 项在脚本内代跑，不再甩锅
    is_v3 = bool(doc.get("subjects")) and any("desc" in s for s in shots)
    official_ran = False
    if is_v3:
        official_ran = check_v3_official(doc, shots)
    else:
        check_official_fields(shots, doc)
        check_ref_length(shots, doc, fps)
        check_timeline(shots)
        check_camera(shots)
        check_speaker_id(shots)
        check_d_tag(shots)
        check_soundscape(shots)
        check_music(shots)

    errs = [i for i in issues if i["level"] == ERROR]
    warns = [i for i in issues if i["level"] == WARN]

    print("=" * 70)
    print("  H3 分镜校验 v2.0 —— %s / %s" % (doc.get("project", "?"), doc.get("scene", "?")))
    print("  %d 段，合计 %.2f 秒（%d 帧）"
          % (len(shots), sum(s.get("seconds") or 0 for s in shots),
             sum(round((s.get("seconds") or 0) * fps) for s in shots)))
    print("=" * 70)

    for lv, tag in ((ERROR, "× 违规"), (WARN, "! 提示")):
        group = [i for i in issues if i["level"] == lv]
        if not group:
            continue
        print("\n%s  %d 条" % (tag, len(group)))
        for i in group:
            print("  [%s] %s  %s" % (i["rule"], i["where"], i["detail"]))
            print("        → %s" % i["fix"])

    # 按规则统计（便于验收）
    if errs:
        print("\n按规则统计：")
        stat = {}
        for i in errs:
            k = i["rule"].split("/")[0]
            stat[k] = stat.get(k, 0) + 1
        for k in sorted(stat):
            print("  %-10s %d 条" % (k, stat[k]))

    if not errs:
        if is_v3 and official_ran:
            print("\n全绿：%d 条违规，%d 条提示。物理 + 内容 + 官方六段式 8 项都过，可以进 P4。" % (len(errs), len(warns)))
            sys.exit(0)
        if is_v3:
            print("\n物理与内容检查通过，但官方六段式 8 项没跑起来——这不是全绿。")
            print("  先跑：python mk_prompt.py 本文件 --check")
            sys.exit(3)
        print("\n全绿：%d 条违规，%d 条提示。可以提交。" % (len(errs), len(warns)))
        sys.exit(0)
    print("\n不通过：%d 条违规必须先改。" % len(errs))
    sys.exit(1)


if __name__ == "__main__":
    main()
