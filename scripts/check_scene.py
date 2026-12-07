# -*- coding: utf-8 -*-
"""
check_scene.py —— 资产卡校验（P2 门 / P3 前置门）

守的是「这张卡，是不是这场戏的那个地方、那件东西」。现有的校验只看帧数、槽号、
主体编号、字数，没有一条管资产对不对，所以出过「琴房里跑出卷闸门」这种事。

三层 + 道具/反打两支：
  L1 清单完整性   scene 必须声明 place / view / must_have / must_not_have
                  prop 必须声明 file / prompt / state（初始→中间→最终）
                  声明 reverse 的场景必须有反打卡 prompt
  L2 提示词自洽   正向提示词里不许出现 must_not_have 的词（写了就等于明说要画）
                  不许有招牌/文字类的正向描述（AI 写中文必乱码）
                  场景必须有空镜声明；道具必须纯静物（不许有人、手、手持）
                  同一 key / file 不许重复（单实例锁，一物一卡）
  L3 分镜串景     storyboard 的 desc / cuts 里不许出现 must_not_have 的词
  L4 槽位一致     分镜 <Picture k> 必须对得上配置 refs 的槽号，且参考图得在盘上
                  （V2.4.1 新增：以前要到 run_ep.prep_refs 才查，那时图已经出完了）

用法：
    python check_scene.py --project <作品根> [--spec assets.json] [--json storyboard.json]
    python check_scene.py --project <作品根> --json <分镜.json> --config <出片配置.json>

不带 --json 时只跑 L1 / L2（P2 阶段用）；带 --json 时连 L3 一起跑（P3 之后用）；
再带 --config 才跑 L4（P4 提交前必跑）。
"""
import argparse
import glob
import io
import json
import math
import os
import re
import sys

# 场景卡「不许有文字」：AI 生图的中文必然镜像或乱码，招牌一律不许写
TEXT_WORDS = ("signboard", "shop sign", "lettering", "billboard", "neon sign",
              "lettered", "writing on", "chalkboard menu", "price tag", "logo")
EMPTY_WORDS = ("empty scene", "no people", "no person", "empty room", "walls only")

# 道具卡「不许有人手」：来源 sd-asset-engine/references/prop-template.md §一
# 道具图是纯静物，出人、出手、出手持展示，模型就会在片里长第二只手
PROP_HUMAN_WORDS = ("person", "people", "man", "woman", "human", "silhouette",
                    "hand", "hands", "fingers", "arm", "arms", "palm", "wrist",
                    "holding", "held up", "gripping", "wearing")
# 道具必须有状态轨迹（无变化也要显式写"无状态变化"）
STATE_NO_CHANGE = ("no state change", "no change", "无状态变化", "状态无变化")


def load(p):
    with io.open(p, encoding="utf-8") as f:
        return json.load(f)


def norm(s):
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


def hits(text, words, allow_negated=False):
    """返回词表里真正命中的词。

    allow_negated=True 时，把 "no X" / "without X" / "free of X" 这种否定式先摘掉，
    用于招牌文字这类「只反禁止」的词——写 "no lettering" 是合规的。
    禁物（must_not_have）不摘：这类词出现在正向里，即使写成 "no shutter"，
    按 H3 的裸否定禁令也会反向生成，所以一律算错。
    """
    t = norm(text)
    out = []
    for w in words:
        wl = norm(w)
        if not wl:
            continue
        parts = [re.escape(p) for p in wl.split()]
        # 多词短语允许中间插 0–2 个词（"shop's faded metal sign" 也能命中 "shop sign"）
        sep = r"[\s\-']+(?:[a-z]+[\s\-']+){0,2}"
        core = sep.join(parts)
        if allow_negated:
            t2 = re.sub(r"(?:no|without|free of|zero)\s+(?:[a-z]+\s+){0,2}" + core, " ", t)
        else:
            t2 = t
        pat = r"(?<![a-z])" + core + r"(?:s|es)?(?![a-z])"
        if re.search(pat, t2):
            out.append(w)
    return out


def collect_descs(doc):
    """把 storyboard 里所有人写正文收成 [(定位, 文本)]，含段内 cuts。"""
    rows = []
    for i, sh in enumerate(doc.get("shots") or [], 1):
        sid = sh.get("id", i)
        rows.append(("段%s镜1" % sid, sh.get("desc") or ""))
        for j, c in enumerate(sh.get("cuts") or [], 2):
            rows.append(("段%s镜%d" % (sid, j), c.get("desc") or ""))
    return rows


def check_slots(cfg_path, root, doc, assets, errs, warns):
    """L4 槽位一致（V2.4.1）：分镜挂的 <Picture k> 必须对得上配置 refs，且图得在盘上。

    以前这条要到 run_ep.prep_refs 才查——那时图已经按 20 秒一张出完了，
    才发现「分镜挂了 4 张、配置只有 3 条」或者「槽 2 指向一个不存在的文件」。
    """
    try:
        cfg = load(cfg_path)
    except Exception as e:
        errs.append("配置读不了：%s（%s）" % (cfg_path, e))
        return

    refs_dir = os.path.join(root, cfg.get("refs_dir") or r"资产卡\_refs")
    slots = {}
    for r in cfg.get("refs") or []:
        s = r.get("slot")
        if not isinstance(s, int) or not (1 <= s <= 5):
            errs.append("配置 refs 槽号非法：%r（只许 1–5）" % (s,))
            continue
        if s in slots:
            errs.append("配置 refs 槽号 %d 重复（两条参考图抢同一槽）" % s)
            continue
        slots[s] = r

    print("\n--- L4 槽位一致 · %s ---" % os.path.basename(cfg_path))
    if not slots:
        errs.append("配置里没有 refs（一个参考图都没挂，Ref2VA 六段式无从对齐）")
        return

    used = set()
    # V2.5.0：props 也是挂参考图的主体（V2.4.3 升格时漏了这里，
    # 道具占了第 4 槽、配置只有 3 条，L4 照样报绿，到 prep_refs 才炸）
    for s in list(doc.get("subjects") or []) + list(doc.get("props") or []):
        for p in (s.get("pics") or []):
            used.add(p)

    miss_slot = sorted(p for p in used if p not in slots)
    for p in miss_slot:
        errs.append("分镜引用 <Picture %s>，但配置里没有槽 %s 的参考图" % (p, p))
        print("  × <Picture %s> 无对应参考图" % p)

    miss_file = []
    for s, r in sorted(slots.items()):
        fn = r.get("file") or ""
        if not fn:
            errs.append("配置槽 %d 没写 file" % s)
            miss_file.append(s)
            continue
        fp = os.path.join(refs_dir, fn)
        if not os.path.exists(fp):
            # 与 run_ep.prep_refs 同口径：_refs 里没有就回落到 资产卡-doubao\定稿\
            alt = os.path.join(root, r"资产卡-doubao\定稿", fn)
            if not os.path.exists(alt):
                errs.append("配置槽 %d 的参考图不存在：%s（等出片才报就白出一批图）" % (s, fn))
                print("  × 槽 %d 缺图 %s（_refs 与 定稿 都没有）" % (s, fn))
                miss_file.append(s)

    if not miss_slot and not miss_file:
        print("  OK 分镜用到的 %d 个槽都有图（配置共 %d 槽）" % (len(used), len(slots)))

    # W：assets.json 里建了卡，却没挂进本集 refs —— 这一集用不上就忽略，要用就是漏挂
    names = " ".join(("%s %s %s" % (r.get("file") or "", r.get("as") or "",
                                    r.get("label") or "")).lower() for r in slots.values())
    for k in [x.get("key") for x in assets if x.get("key")]:
        if str(k).lower() not in names:
            warns.append("资产卡 %s 没挂进本集 refs（该集不用它可忽略；要用就是漏挂）" % k)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--spec", default="")
    ap.add_argument("--json", default="", help="storyboard json，给了才跑 L3")
    ap.add_argument("--storyboard-dir", default="")
    ap.add_argument("--config", default="", help="出片配置 json，给了才跑 L4 槽位一致")
    a = ap.parse_args()

    root = os.path.abspath(a.project)
    spec_file = a.spec or os.path.join(root, "剧本", "assets.json")
    if not os.path.exists(spec_file):
        print("× 清单不存在：%s" % spec_file)
        return 2

    spec = load(spec_file)
    scenes = [x for x in (spec.get("assets") or []) if (x.get("kind") or "") == "scene"]
    props = [x for x in (spec.get("assets") or []) if (x.get("kind") or "") == "prop"]

    errs, warns = [], []
    print("=" * 74)
    print("  资产卡校验 · %d 张场景 · %d 张道具" % (len(scenes), len(props)))
    print("  清单 %s" % os.path.basename(spec_file))
    print("=" * 74)

    if not scenes and not props:
        print("\n× 清单里没有 kind=scene 也没有 kind=prop 的资产")
        return 1

    refs = os.path.join(root, spec.get("out_dir") or r"资产卡\_refs")

    bad_keys = []
    for x in scenes:
        key = x.get("key") or "?"
        print("\n--- %s · %s ---" % (key, x.get("file") or "(无文件名)"))
        p = x.get("prompt") or ""

        # L1 清单完整性
        miss = [k for k in ("place", "view", "must_have", "must_not_have")
                if not x.get(k)]
        if miss:
            errs.append("%s 清单缺字段：%s —— 没有 must_not_have 就等于不设防" % (key, miss))
            bad_keys.append(key)
        must_have = x.get("must_have") or []
        must_not = x.get("must_not_have") or []
        print("  place    %s" % (x.get("place") or "(未填)"))
        print("  view     %s" % (x.get("view") or "(未填)"))
        print("  该有     %d 项 %s" % (len(must_have), must_have))
        print("  不许有   %d 项 %s" % (len(must_not), must_not))

        # L2-1 正向提示词里出现了 must_not_have → 等于明说要画
        bad = hits(p, must_not)
        if bad:
            errs.append("%s 正向提示词写了不该有的东西：%s（写了就等于点菜）" % (key, bad))
            bad_keys.append(key)
            print("  × 正向含禁物 %s" % bad)
        else:
            print("  OK 正向未含禁物")

        # L2-2 招牌 / 文字类正向描述（否定式放行）
        badt = hits(p, TEXT_WORDS, allow_negated=True)
        if badt:
            errs.append("%s 正向提示词带文字元素：%s（AI 写中文必镜像或乱码）" % (key, badt))
            bad_keys.append(key)
            print("  × 正向含文字元素 %s" % badt)
        else:
            print("  OK 正向无文字元素")

        # L2-3 must_have 覆盖率：至少写进一半，否则提示词没把场景交代全
        if must_have:
            got = [w for w in must_have if hits(p, [w])]
            need = int(math.ceil(len(must_have) / 2.0))
            if len(got) < need:
                warns.append("%s 提示词只写进 %d/%d 项必有点（门槛 %d）：漏了 %s"
                             % (key, len(got), len(must_have), need,
                                [w for w in must_have if w not in got]))
                print("  ! 写进 %d/%d 项必有点，漏 %s" % (len(got), len(must_have), need))
            else:
                print("  OK 写进 %d/%d 项必有点" % (len(got), len(must_have)))

        # L2-4 空镜声明
        if not hits(p, EMPTY_WORDS):
            warns.append("%s 缺空镜声明（Empty scene plate, no people）" % key)
            print("  ! 缺空镜声明")
        else:
            print("  OK 有空镜声明")

        # 出图是否已落盘（只提示，不算错——先校验后出图是合法的顺序）
        fp = os.path.join(refs, x.get("file") or "")
        if x.get("file") and os.path.exists(fp):
            print("  图已落盘 %s" % x["file"])
        else:
            print("  图未落盘（先校验、后出图属正常）")

        # L1b 反打盲区母版：单张场景卡拍不到的那面墙，必须补一张
        rev = x.get("reverse")
        if rev:
            if not isinstance(rev, dict):
                errs.append("%s 的 reverse 必须是对象（file + prompt）" % key)
                bad_keys.append(key)
            else:
                if not rev.get("prompt"):
                    errs.append("%s 声明了反打卡却没写 prompt（补不了那面墙）" % key)
                    bad_keys.append(key)
                rfp = os.path.join(refs, rev.get("file") or "")
                if rev.get("file") and os.path.exists(rfp):
                    print("  反打卡已落盘 %s" % rev["file"])
                else:
                    warns.append("%s 反打卡还没出：%s（180° 反打会拍到母版盲区墙）"
                                 % (key, rev.get("file") or "(未命名)"))
                    print("  ! 反打卡未落盘 %s" % (rev.get("file") or ""))
        else:
            print("  无反打卡声明（不需要 180° 反打可免）")

    # ---------- 道具卡 ----------
    for x in props:
        key = x.get("key") or "?"
        print("\n--- %s · %s ---" % (key, x.get("file") or "(无文件名)"))
        p = x.get("prompt") or ""

        # L1b-1 必填：file / prompt / state
        miss = [k for k in ("file", "prompt", "state") if not x.get(k)]
        if miss:
            errs.append("%s 道具卡缺字段：%s（state 写 初始→中间→最终，无变化写 no state change）"
                        % (key, miss))
            bad_keys.append(key)

        # L1b-2 单实例锁：同一件道具只许一张卡，key 与 file 不得重复
        print("  状态     %s" % (x.get("state") or "(未填)"))

        # L2p-1 道具图禁人、禁手、禁手持
        badp = hits(p, PROP_HUMAN_WORDS, allow_negated=True)
        if badp:
            errs.append("%s 道具有人物/手部元素：%s（道具图必须纯静物，出人就长第二只手）"
                        % (key, badp))
            bad_keys.append(key)
            print("  × 含人物或手 %s" % badp)
        else:
            print("  OK 纯静物无人物无手")

        # L2p-2 道具不许写招牌文字
        badt = hits(p, TEXT_WORDS, allow_negated=True)
        if badt:
            errs.append("%s 道具提示词带文字元素：%s（AI 写中文必镜像或乱码）" % (key, badt))
            bad_keys.append(key)

        fp = os.path.join(refs, x.get("file") or "")
        if x.get("file") and os.path.exists(fp):
            print("  图已落盘 %s" % x["file"])
        else:
            print("  图未落盘（先校验、后出图属正常）")

    # 单实例锁：key / file 重复 = 同一件道具会被生成两个实例
    seen_key, seen_file = {}, {}
    for x in scenes + props:
        k = x.get("key")
        f = x.get("file")
        if k:
            seen_key[k] = seen_key.get(k, 0) + 1
        if f:
            seen_file[f] = seen_file.get(f, 0) + 1
    for k, n in seen_key.items():
        if n > 1:
            errs.append("key %s 重复出现 %d 次（单实例锁：一物一卡）" % (k, n))
    for f, n in seen_file.items():
        if n > 1:
            errs.append("file %s 被 %d 张卡共用（一物一卡，不许一张图当两件东西）" % (f, n))

    # 分镜文档：L3 / L4 共用同一份
    doc = None
    if a.json:
        sj = a.json
        if not os.path.isabs(sj):
            sj = os.path.join(root, a.storyboard_dir or r"剧本\原著版", sj)
        if not os.path.exists(sj):
            cand = glob.glob(os.path.join(root, "**", a.json), recursive=True)
            sj = cand[0] if cand else sj
        if not os.path.exists(sj):
            errs.append("找不到分镜 %s" % a.json)
        else:
            doc = load(sj)

    # L3 分镜串景
    if doc is not None:
            all_not = []
            for x in scenes:
                all_not += x.get("must_not_have") or []
            print("\n--- L3 分镜串景 · %s ---" % os.path.basename(sj))
            rows = collect_descs(doc)
            nbad = 0
            for loc, txt in rows:
                b = hits(txt, all_not)
                if b:
                    nbad += 1
                    errs.append("%s 描述里出现场景禁物：%s" % (loc, b))
                    print("  × %s 含 %s" % (loc, b))
            if not nbad:
                print("  OK %d 段正文（含 cuts）无场景禁物" % len(rows))

    # L4 槽位一致：分镜 <Picture k> ↔ 配置 refs ↔ 图是否在盘上
    if a.config and doc is not None:
        check_slots(a.config, root, doc, spec.get("assets") or [], errs, warns)
    elif a.config:
        warns.append("给了 --config 但没给 --json，L4 槽位一致没跑")

    print("\n" + "-" * 74)
    for e in errs:
        print("  E  %s" % e)
    for w in warns:
        print("  W  %s" % w)
    if not errs and not warns:
        print("  全绿：场景四查、道具单实例锁、分镜串景%s一致"
              % ("、槽位" if a.config else " 三层"))
    print("  错误 %d　提示 %d" % (len(errs), len(warns)))
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main())
