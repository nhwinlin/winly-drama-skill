# -*- coding: utf-8 -*-
"""
run_ep.py —— 锁定工作流的出片执行器

三道锁（全部在脚本里，skill 不参与判断）：
    锁一  工作流 MD5 指纹      —— 防换图 / 用错图
    锁二  节点 ID 契约表        —— 防改图后参数填错格子
    锁三  class_type 注册检查   —— 防插件顶替同名实现

用法：
    python run_ep.py                              # 按配置跑，指纹不符即中止
    python run_ep.py --unlock-once                # 本次豁免指纹（不改配置），跑完失效
    python run_ep.py --accept-fingerprint         # 接受当前工作流为新基线（永久写回配置）
    python run_ep.py --dry-run                    # 只做锁+组装+校验，不提交
    python run_ep.py --config 其它配置.json

退出码：0 成功 / 1 锁或校验不通过 / 2 配置或环境错误
"""
import argparse
import copy
import glob
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime

sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
HOST = "http://127.0.0.1:8188"
CF = os.environ.get("WINLY_COMFYUI") or r"D:\comfyui_V10.3_整合版（绘世）\ComfyUI"
INPUT = os.path.join(CF, "input")


def _which(name):
    """按 PATH 找可执行（Windows 补 .exe）。找不到返回 None。"""
    exe = name + (".exe" if os.name == "nt" else "")
    for d in (os.environ.get("PATH") or "").split(os.pathsep):
        if d and os.path.isfile(os.path.join(d, exe)):
            return os.path.join(d, exe)
    return None


# V2.6.3：算力机跑 Linux，ffmpeg 从 PATH 取；Windows 老环境退回绘世自带
FFMPEG = (os.environ.get("WINLY_FFMPEG") or _which("ffmpeg")
          or os.path.join(CF, r".ext\Library\bin\ffmpeg.exe"))
REFDIR = os.path.join(SRC, r"资产卡-doubao\_refs")
SCRIPTS = os.path.join(SRC, r"剧本\原著版")
LEDGER = os.path.join(SRC, "_台账", "runs")


def set_project(root, cfg=None):
    """把「作品根」从脚本位置解耦：工具可以装在 skill 里，作品目录随便放。

    优先级：--project > 配置 project_root > 环境变量 WINLY_PROJECT > 脚本的上一级。
    作品目录结构可以在配置里覆盖（refs_dir / storyboard_dir / ledger_dir）。
    """
    global SRC, REFDIR, SCRIPTS, LEDGER, CF, INPUT
    cfg = cfg or {}
    if root:
        SRC = os.path.abspath(root)
    REFDIR = os.path.join(SRC, cfg.get("refs_dir") or r"资产卡\_refs")
    SCRIPTS = os.path.join(SRC, cfg.get("storyboard_dir") or r"剧本")
    LEDGER = os.path.join(SRC, cfg.get("ledger_dir") or r"_台账\runs")
    c = cfg.get("comfyui_root") or os.environ.get("WINLY_COMFYUI")
    if c:
        CF = c
        INPUT = os.path.join(CF, "input")


# ============================================================
#  锁
# ============================================================

def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def lock_workflow(cfg, unlock_once, accept):
    """锁一。返回 (wf_dict, 实际md5, 是否豁免)。不符且未授权则 SystemExit。"""
    path = cfg["workflow"]["path"]
    if not os.path.exists(path):
        print("× 工作流不存在：%s" % path)
        sys.exit(2)
    actual = md5(path)
    expect = cfg["workflow"].get("md5", "")

    print("锁一 工作流指纹")
    print("     文件 %s" % os.path.basename(path))
    print("     期望 %s" % (expect or "（未设置）"))
    print("     实际 %s" % actual)

    if actual == expect:
        print("     → 一致")
        return json.load(io.open(path, encoding="utf-8")), actual, False

    # 差异诊断
    try:
        cur = json.load(io.open(path, encoding="utf-8"))
        cur_ids = sorted(n["id"] for n in cur.get("nodes", []))
        print("     当前节点 %d 个" % len(cur_ids))
        contract = cfg["workflow"].get("node_contract") or []
        missing = [i for i in contract if i not in cur_ids]
        if missing:
            print("     ★ 契约节点缺失：%s" % missing)
    except Exception as e:
        print("     ！工作流 JSON 解析失败：%s" % e)
        sys.exit(2)

    if accept:
        cfg["workflow"]["md5"] = actual
        cfg["workflow"]["accepted_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        save_cfg(cfg)
        print("     → 已把当前工作流接受为新基线（配置已更新）")
        return json.load(io.open(path, encoding="utf-8")), actual, False

    if unlock_once:
        print("     → --unlock-once：本次豁免，配置不变，下次仍会拦")
        return json.load(io.open(path, encoding="utf-8")), actual, True

    print()
    print("× 工作流与锁定版本不一致，拒绝提交。")
    print("  1) 是我改的、要永久接受  →  python run_ep.py --accept-fingerprint")
    print("  2) 只想这次试试、不动锁  →  python run_ep.py --unlock-once")
    print("  3) 不是我改的、要恢复    →  把工作流换回备份再跑")
    sys.exit(1)


def lock_nodes(wf, cfg):
    """锁二。契约节点必须都在，且 widgets_values 非空。"""
    print("\n锁二 节点契约")
    ids = {n["id"]: n for n in wf["nodes"]}
    contract = cfg["workflow"].get("node_contract") or []
    bad = []
    for i in contract:
        n = ids.get(i)
        if n is None:
            bad.append("%s 缺失" % i)
        elif "widgets_values" not in n:
            bad.append("%s 无 widgets_values" % i)
    if bad:
        print("     × " + "；".join(bad))
        sys.exit(1)
    print("     → %d 个契约节点齐备" % len(contract))

    # 关键位校验：A 引擎依赖 312 的 31 位键序；B 引擎不碰 312
    engine = str(cfg.get("engine") or "A").upper()
    n400 = ids[400]["widgets_values"] if 400 in ids else []
    if engine == "A":
        if 312 not in ids:
            print("     × A 引擎需要 312 采样器节点，当前图里没有")
            sys.exit(1)
        n312 = ids[312]["widgets_values"]
        if len(n312) != 31:
            print("     × 312 采样器 widget 数 %d，契约是 31 —— 插件版本变了，build_api 键序会错位" % len(n312))
            sys.exit(1)
        if len(n400) < 12:
            print("     × 400 导演台 widget 数 %d < 12" % len(n400))
            sys.exit(1)
        print("     → 312=31 位、400=%d 位，键序未漂移" % len(n400))
    else:
        need_b = cfg["workflow"].get("node_contract") or []
        miss = [i for i in need_b if i not in ids]
        if miss:
            print("     × B 引擎依赖节点缺失：%s" % miss)
            sys.exit(1)
        print("     → B 引擎依赖 %d 个节点齐备（模型/VAE/CLIP 仍取自同一份图）" % len(need_b))


def lock_classes(cfg):
    """锁三。class_type 必须在 object_info 里注册。"""
    print("\n锁三 class_type 注册")
    try:
        oi = json.load(urllib.request.urlopen(HOST + "/object_info", timeout=30))
    except Exception as e:
        print("     × 取不到 object_info（ComfyUI 没起来？）：%s" % e)
        sys.exit(2)
    need = cfg["workflow"].get("class_types") or []
    miss = [c for c in need if c not in oi]
    if miss:
        print("     × 未注册：%s" % miss)
        if "H3SeamlessChainSampler" in miss:
            print("       SequenceForge 已装在 custom_nodes，但当前进程没加载它。")
            print("       需要重启 ComfyUI 才有这个节点 —— 本次不提交。")
        if any(c.startswith("H3Continuum") or c.startswith("MiniMaxH3") for c in miss):
            print("       现有 Continuum 链的节点缺失，检查 Director/Continuum 插件是否被禁用。")
        sys.exit(1)
    h3n = len([k for k in oi if "H3" in k or "HyperFlow" in k])
    print("     → %d 个 class 全在（当前 H3 系节点共 %d 个）" % (len(need), h3n))


# ============================================================
#  组装与校验
# ============================================================

def build_segments(cfg):
    """读分镜 v3，用 mk_prompt 组装成官方六段式，返回 (doc, [段文本])。"""
    sbfile = os.path.join(SRC, cfg["storyboard"])
    if not os.path.exists(sbfile):
        print("× 分镜不存在：%s" % sbfile)
        sys.exit(2)
    doc = json.load(io.open(sbfile, encoding="utf-8"))
    if not doc.get("shots"):
        print("× 分镜没有 shots")
        sys.exit(2)

    sys.path.insert(0, HERE)
    import mk_prompt as MK
    texts = []
    for s in doc["shots"]:
        if "desc" not in s:
            print("× 段%s 没有 desc 字段 —— 这是旧格式分镜，请先转成分镜 v3" % s.get("id"))
            sys.exit(2)
        t, _f = MK.assemble_one(doc, s)
        texts.append(t)
    return doc, texts


def validate_all(sbfile, doc, texts):
    """两道校验：物理/内容禁令 + 官方六段式。任一红线即退出。"""
    print("\n校验 A 物理与内容禁令")
    # 必须用本 skill 的脚本（HERE），不能用作品目录里的 SCRIPTS——那底下可能躺着一份
    # 旧版 validate_storyboard.py，跑的是上一代规则还照样报绿（V2.4.1 修）。
    rc = subprocess.run([sys.executable, os.path.join(HERE, "validate_storyboard.py"), sbfile],
                        capture_output=True, text=True, encoding="utf-8")
    tail = [l for l in (rc.stdout or "").splitlines() if l.strip().startswith(("×", "不通过", "全绿"))]
    for l in tail[:6]:
        print("     " + l.strip())
    if rc.returncode != 0:
        print("     × 不通过，停止")
        print(rc.stdout)
        sys.exit(1)
    print("     → 通过")

    print("\n校验 B 官方六段式（详细）")
    sys.path.insert(0, HERE)
    import mk_prompt as MK
    errs = 0
    for s, t in zip(doc["shots"], texts):
        fr = MK.legal_frames(s.get("seconds") or 0)
        r = MK.OFFICIAL.validate_text(t, "Ref2VA", fr / 24.0, frames=fr)
        for x in r["errors"]:
            print("     段%s × [%s] %s" % (s.get("id"), x["code"], x["message"]))
            errs += 1
        for x in r["warnings"]:
            print("     段%s ! [%s] %s" % (s.get("id"), x["code"], x["message"]))
    if errs:
        print("     × %d 条 E_* 必须清零，停止" % errs)
        sys.exit(1)
    print("     → E_* 清零")


# ============================================================
#  提交（build_api 沿用验证过的接线，不重新搭图）
# ============================================================

REF_NODES = [316, 314, 313, 351, 350]

KEYS312 = ["prompt_mode", "chunks", "chunk_seconds", "aspect", "preset", "custom_mp",
           "continuity", "base_seed", None,
           "audio_continuity", "diagnostics", "reroll_from_chunk", "reroll_nonce",
           "strict_compatibility", "debug", "show_preview", "run_storage", "run_name",
           "reference_size", "project_id", "video_reference_size", "continuation_backend",
           "generation_mode", "review_action", "take_group", "take_revision_id",
           "take_action", "size_source", "width", "height", "video_reference_mode"]


def L(src, slot):
    return [str(src), slot]


# ============================================================
#  V2.6.0 出片后端：同一张 A/B 图，两种模型头
# ============================================================
# hyperflow（原口径）：402 HyperFlowLoader → 403 HyperFlowSigmas → 312
# buqi（2026-12-10 深夜实测口径）：
#   402 MiniMaxH3SPUNETLoader(world_size=2，双 3090 Ulysses SP)
#   → 405 LoraLoaderModelOnly(3 步蒸馏 LoRA)
#   → 406 BasicScheduler(beta / 139=euler / 3 步) → 312.sigmas
# 实测：736×416、3 步、344 cache_mode=Off、启动带 --fp16-vae，
#       20 s 片 2×10 s = 80.24 s（4.01 秒/秒视频）。分段口径定死 10 秒一段。
BUQI_UNET = "minimax_h3_ref2va_pruned_int8_convrot.safetensors"
BUQI_LORA = "minimax_h3_ref2v_turbo_4step_v0.1_comfyui_resized_avg_rank_21_bf16.safetensors"


def backend_name(cfg):
    return str(cfg.get("backend") or "hyperflow").lower()


def model_head(cfg, N):
    """按 backend 产出（节点字典, 模型连线, sigmas 连线），下游一律用连线不写死 402。"""
    if backend_name(cfg) in ("buqi", "sp", "buqi-sp"):
        nodes = {
            "402": {"class_type": "MiniMaxH3SPUNETLoader", "inputs": {
                "unet_name": cfg.get("unet") or BUQI_UNET,
                "weight_dtype": cfg.get("weight_dtype") or "default",
                "world_size": int(cfg.get("world_size") or 2),
                "devices": cfg.get("devices") or "auto"}},
            "405": {"class_type": "LoraLoaderModelOnly", "inputs": {
                "model": L(402, 0),
                "lora_name": cfg.get("lora") or BUQI_LORA,
                "strength_model": float(cfg.get("lora_strength") or 1.0)}},
            "406": {"class_type": "BasicScheduler", "inputs": {
                "model": L(405, 0),
                "scheduler": cfg.get("scheduler") or "beta",
                "steps": int(cfg.get("steps") or 3),
                "denoise": 1.0}},
        }
        return nodes, L(405, 0), L(406, 0)
    nodes = {
        "402": {"class_type": "HyperFlowLoader", "inputs": {
            "unet_name": N[402]["widgets_values"][0],
            "weights_in": N[402]["widgets_values"][1]}},
        "403": {"class_type": "HyperFlowSigmas", "inputs": {
            "model": L(402, 0), "steps": int(N[403]["widgets_values"][0])}},
    }
    return nodes, L(402, 0), L(403, 0)


def build_api(wf, doc, texts, refs, cfg):
    N = {n["id"]: n for n in wf["nodes"]}
    run_name = cfg["run_name"]
    width = cfg.get("width") or doc.get("width") or 736
    height = cfg.get("height") or doc.get("height") or 416
    total_frames = sum(round(float(s["seconds"]) * 24) for s in doc["shots"])

    w400 = N[400]["widgets_values"]
    tl = json.loads(w400[11])
    tl["totalFrames"] = total_frames
    tl["frameRate"] = 24
    tl["width"] = width
    tl["height"] = height
    tl["global"]["prompt"] = doc.get("global") or ""
    tl["segments"] = []
    start = 0
    for i, (s, t) in enumerate(zip(doc["shots"], texts)):
        fr = round(float(s["seconds"]) * 24)
        tl["segments"].append({
            "id": "%s%d" % (run_name, i + 1),
            "start": start, "length": fr, "frameCount": fr,
            "durationSec": float(s["seconds"]),
            "prompt": t,
            "taskType": "", "refs": [], "referenceVideo": {},
            "genImage": {"imageFile": ""},
            "negativePrompt": "",
        })
        start += fr

    s312 = {}
    for k, v in zip(KEYS312, N[312]["widgets_values"]):
        if k:
            s312[k] = v
    s312["chunks"] = len(doc["shots"])
    s312["chunk_seconds"] = float(doc["shots"][0]["seconds"])
    s312["preset"] = cfg.get("preset") or "Draft — 0.30 MP"
    s312["custom_mp"] = float(cfg.get("custom_mp") or 0.3)
    s312["run_name"] = run_name
    s312["width"] = width
    s312["height"] = height
    if cfg.get("seed") is not None:
        s312["base_seed"] = int(cfg["seed"])

    s400 = {
        "task_type": w400[0], "global_prompt": w400[1],
        "cfg": float(w400[3]),
        "seed": int(cfg["seed"]) if cfg.get("seed") is not None else int(w400[4]),
        "frame_rate": 24.0, "width": width, "height": height,
        "ref_max_size": int(w400[9]), "total_frames": total_frames,
        "timeline_data": json.dumps(tl, ensure_ascii=False),
    }

    w348 = list(N[348]["widgets_values"])
    w348[0] = "Per chunk"
    for i in range(1, len(w348)):
        w348[i] = "off"
    in348 = {"reference_use": w348[0]}
    for slot in range(1, 10):
        in348["reference_r%d_chunks" % slot] = "off"
    for slot in range(1, 6):
        in348["reference_image_%d" % slot] = L(REF_NODES[slot - 1], 0)

    prompt = {}
    used = dict(refs)
    for slot, fn in refs:
        nid = REF_NODES[slot - 1]
        prompt[str(nid)] = {"class_type": "H3EasyLoadImage", "inputs": {"image": fn}}
        sel = "1-%d" % len(doc["shots"])
        w348[slot] = sel
        in348["reference_r%d_chunks" % slot] = sel
    for slot in range(1, 6):
        if slot not in used:
            nid = REF_NODES[slot - 1]
            prompt[str(nid)] = {"class_type": "H3EasyLoadImage",
                                "inputs": {"image": N[nid]["widgets_values"][0]}}
            in348["reference_r%d_chunks" % slot] = "off"

    video_vae = cfg.get("video_vae") or N[135]["widgets_values"][0]
    prompt["135"] = {"class_type": "VAELoader", "inputs": {"vae_name": video_vae}}
    prompt["136"] = {"class_type": "VAELoader", "inputs": {"vae_name": N[136]["widgets_values"][0]}}
    prompt["139"] = {"class_type": "KSamplerSelect", "inputs": {"sampler_name": N[139]["widgets_values"][0]}}
    prompt["142"] = {"class_type": "CLIPLoaderMultiGPU", "inputs": {
        "clip_name": N[142]["widgets_values"][0], "type": N[142]["widgets_values"][1],
        "device": N[142]["widgets_values"][2]}}
    head, mlink, slink = model_head(cfg, N)
    prompt.update(head)

    prompt["348"] = {"class_type": "H3ContinuumReferenceImagesV39", "inputs": in348}
    prompt["400"] = {"class_type": "MiniMaxH3Director", "inputs": dict(s400, **{
        "model": mlink, "video_vae": L(135, 0), "audio_vae": L(136, 0), "clip": L(142, 0)})}
    prompt["401"] = {"class_type": "H3DirectorBridge", "inputs": {
        "director_node_id": "400", "passthrough": "",
        "include_global_on_first_chunk": True, "fallback_to_single_chunk": True}}

    in312 = dict(s312)
    in312.update({
        "model": mlink, "clip": L(142, 0), "video_vae": L(135, 0),
        "sampler": L(139, 0), "sigmas": slink, "sequence_prompt": L(401, 0),
        "reference_images": L(348, 0)})
    prompt["312"] = {"class_type": "H3ContinuumSamplerV39", "inputs": in312}

    w344 = N[344]["widgets_values"]
    prompt["344"] = {"class_type": "H3DecodeCacheHelper", "inputs": {
        "cache_mode": w344[0], "ram_budget_mb": int(w344[1]),
        "disk_budget_gb": int(w344[2]), "reset_token": int(w344[3]),
        "video_samples": L(312, 0), "video_vae": L(135, 0),
        "audio_samples": L(312, 1), "audio_vae": L(136, 0)}}
    w306 = N[306]["widgets_values"]
    prompt["306"] = {"class_type": "H3ContinuumAssembleSeamV35", "inputs": {
        "exact_total_duration": bool(w306[0]), "audio_seam": w306[1],
        "video_seam": w306[2], "buffer_backend": w306[3], "diagnostics": w306[4],
        "images": L(344, 0), "audio": L(344, 1),
        "assembly_plan": L(312, 2), "driving_audio": L(312, 4)}}
    w228 = N[228]["widgets_values"]
    prompt["228"] = {"class_type": "CreateVideo", "inputs": {
        "images": L(306, 0), "audio": L(306, 1),
        "fps": float(w228[0]), "color_space": w228[2]}}
    prompt["191"] = {"class_type": "SaveVideo", "inputs": {
        "video": L(228, 0), "filename_prefix": cfg["prefix"],
        "format": N[191]["widgets_values"][1]}}

    return prompt, total_frames


def prep_refs(cfg):
    refs = []
    for r in cfg.get("refs") or []:
        src = os.path.join(REFDIR, r["file"])
        if not os.path.exists(src):
            alt = os.path.join(SRC, r"资产卡-doubao\定稿", r["file"])
            src = alt if os.path.exists(alt) else src
        if not os.path.exists(src):
            print("× 参考图缺失：%s" % r["file"])
            sys.exit(2)
        dst = os.path.join(INPUT, r["as"])
        shutil.copy2(src, dst)
        refs.append((int(r["slot"]), r["as"]))
    return refs


# ============================================================
#  B 引擎：SequenceForge（H3SeamlessChainSampler）
# ============================================================
# 不走 UI 图，直接拼 API。模型/VAE/CLIP 仍从同一份工作流读，
# 保证 A/B 两路的权重选择完全一致（这也是指纹锁对 B 仍有意义的原因）。

# 29 个 widget 型输入在 widgets_values 里的位次（[07] 是种子的 generate 控制位，跳过）
W_B = {
    "宽高比": 0, "百万像素": 1, "宽度": 2, "高度": 3, "每段时长": 4, "引导帧数": 5,
    "种子": 6, "步数": 8, "CFG": 9, "采样器": 10, "调度器": 11,
    "自动存档": 12, "存档目录": 13, "桥帧门控": 14, "清晰度阈值": 15,
    "回退上限": 16, "锚定加噪": 17, "审片模式": 18, "自动保存": 19,
    "重跑起始段": 20, "接缝重摇": 21, "重摇阈值": 22, "重摇上限": 23,
    "递减锚定": 24, "生成模式": 25, "自动成片": 26, "导演台状态": 27,
    "参考图像尺寸": 28, "响度对齐强度": 29,
}


def build_director_state(doc, texts, cfg):
    """拼导演台状态 JSON。

    每段只挂「本段 appears 里真实出场」的参考图 —— 学生不在场的镜头就吃不到学生图，
    模型没法凭空多造一个人。挂图顺序决定 <Picture k> 编号，mk_prompt 里必须同步编号。
    """
    assets = []
    tag2label = {}
    for r in sorted(cfg.get("refs") or [], key=lambda x: int(x["slot"])):
        lab = str(r.get("label") or ("p%d" % int(r["slot"])))
        assets.append({"file": r["as"], "label": lab, "kind": "image"})
        tag2label[int(r["slot"])] = lab

    segs, empty = [], []
    for i, s in enumerate(doc["shots"]):
        tags = sorted(int(t) for t in (s.get("appears") or []))
        seg_refs = [tag2label[t] for t in tags if t in tag2label]
        if not seg_refs:
            empty.append(str(s.get("id") or i + 1))
        segs.append({
            "seconds": float(s["seconds"]),
            "refs": seg_refs,
            "scene_prompt": "",      # 留空：六段式已在 prompts[] 里，不再拼接
            "character_prompt": "",
            "soundscape": "",
            "music": "",
        })
    if empty:
        raise ValueError("段 %s 的 appears 没对上任何参考图槽位，会导致该段裸跑" % "、".join(empty))

    return {
        "mode": cfg.get("gen_mode") or "多参视频",
        "prompts": texts,
        "segments": segs,
        "ref_assets": assets,
    }


def build_api_b(wf, doc, texts, refs, cfg):
    N = {n["id"]: n for n in wf["nodes"]}
    nid = str(cfg["nodes"]["sampler"])
    tpl = list(N[cfg.get("sampler_template_node") or 312]["widgets_values"]) \
        if cfg.get("sampler_template_node") else None

    ds = build_director_state(doc, texts, cfg)
    seed = int(cfg["seed"]) if cfg.get("seed") is not None else int(time.time()) % (2 ** 31)
    seg_sec = float(doc["shots"][0]["seconds"])

    head, mlink, slink = model_head(cfg, N)

    inputs = {
        # 连线槽
        "模型": mlink,
        "文本编码器": L(142, 0),
        "视频VAE": L(135, 0),
        "音频VAE": L(136, 0),
        "一采自定义Sigmas": slink,
        # widget
        "宽高比": cfg.get("aspect") or "16:9",
        "百万像素": float(cfg.get("mp") or 0.3),
        "宽度": int(cfg.get("width") or 736),
        "高度": int(cfg.get("height") or 416),
        "每段时长": seg_sec,
        "引导帧数": str(cfg.get("guide_frames") or "22"),
        "种子": seed,
        "步数": int(cfg.get("steps") or 4),
        "CFG": float(cfg.get("cfg") or 1.0),
        "采样器": cfg.get("sampler_name") or "er_sde",
        "调度器": cfg.get("scheduler") or "simple",
        "自动存档": "关闭",
        "存档目录": cfg.get("project_dir") or cfg["run_name"],
        "桥帧门控": cfg.get("bridge_gate") or "标注",
        "清晰度阈值": float(cfg.get("sharp_threshold") or 30.0),
        "回退上限": int(cfg.get("fallback_limit") or 34),
        "锚定加噪": 0.0,
        "审片模式": "关闭",
        "自动保存": "分段",
        "重跑起始段": 0,
        "接缝重摇": cfg.get("resample") or "自动",
        "重摇阈值": float(cfg.get("resample_threshold") or 0.06),
        "重摇上限": int(cfg.get("resample_limit") or 1),
        "递减锚定": "关闭",
        "生成模式": "多参视频",
        "自动成片": "开启",
        "导演台状态": json.dumps(ds, ensure_ascii=False),
        "参考图像尺寸": "match",
        "响度对齐强度": float(cfg.get("loudness_align") or 1.0),
    }

    prompt = {
        nid: {"class_type": "H3SeamlessChainSampler", "inputs": inputs},
        "135": {"class_type": "VAELoader", "inputs": {"vae_name": cfg.get("video_vae") or N[135]["widgets_values"][0]}},
        "136": {"class_type": "VAELoader", "inputs": {"vae_name": N[136]["widgets_values"][0]}},
        "142": {"class_type": "CLIPLoaderMultiGPU", "inputs": {
            "clip_name": N[142]["widgets_values"][0], "type": N[142]["widgets_values"][1],
            "device": N[142]["widgets_values"][2]}},
    }
    prompt.update(head)

    # 输出链：B 采样器 output_node=False（输出 IMAGE/AUDIO/STRING/INT），
    # 不接 SaveVideo 会被 ComfyUI 以 prompt_no_outputs 拒收。
    w228 = N[228]["widgets_values"]
    prompt["228"] = {"class_type": "CreateVideo", "inputs": {
        "images": L(nid, 0), "audio": L(nid, 1),
        "fps": float(w228[0]), "color_space": w228[2]}}
    prompt["191"] = {"class_type": "SaveVideo", "inputs": {
        "video": L(228, 0), "filename_prefix": cfg["prefix"],
        "format": N[191]["widgets_values"][1]}}

    total_frames = sum(round(float(s["seconds"]) * 24) for s in doc["shots"])
    return prompt, total_frames


def fix_devices(prompt):
    """把工作流里写死的 device 校正到本实例真看得见的设备。

    病灶：导演台工作流节点 142（CLIPLoaderMultiGPU）widget 存的是 cuda:1（双卡分摊）。
    只起 GPU0 一个实例时，ComfyUI 只暴露 ['cpu','cuda:0']，提交直接
    HTTP 400 value_not_in_list，一段都不出。工作流文件受指纹锁保护，不能改源文件，
    只能在提交前改内存里的 prompt。

    双卡 SP 实例（V2.6.1）下 cuda:0 / cuda:1 都合法，但 142 落 cuda:1 会把 14.9GB
    的文本编码器 staged 在 cuda:1，再靠 CPU-staging DLPack 搬回 cuda:0，
    实测 8 段整跑直接 cudaErrorIllegalAddress 把实例打死（2026-12-10 两次崩溃）。
    所以文本编码器一律钉在 cuda:0（与 bench 口径一致），WINLY_CLIP_DEVICE 可覆盖。
    """
    try:
        info = json.load(urllib.request.urlopen(HOST + "/object_info/CLIPLoaderMultiGPU", timeout=30))
        inp = (info or {}).get("CLIPLoaderMultiGPU", {}).get("input", {}) or {}
        opts = None
        for sect in ("required", "optional"):
            opts = (inp.get(sect) or {}).get("device")
            if opts:
                break
        allowed = list(opts[0]) if isinstance(opts, (list, tuple)) and opts and isinstance(opts[0], (list, tuple)) else []
    except Exception:
        return
    if not allowed:
        return
    fallback = next((x for x in allowed if str(x).startswith("cuda")), allowed[0])
    force_clip = os.environ.get("WINLY_CLIP_DEVICE") or "cuda:0"
    fixed = []
    for nid, node in prompt.items():
        ins = node.get("inputs") or {}
        if (node.get("class_type") == "CLIPLoaderMultiGPU"
                and force_clip in allowed and ins.get("device") != force_clip):
            fixed.append("%s#%s:%s→%s(强制)" % (node.get("class_type"), nid, ins.get("device"), force_clip))
            ins["device"] = force_clip
            continue
        if "device" in ins and ins["device"] not in allowed:
            fixed.append("%s#%s:%s→%s" % (node.get("class_type"), nid, ins["device"], fallback))
            ins["device"] = fallback
    if fixed:
        print("     设备锁定（本实例看得见 %s）：%s" % (allowed, "，".join(fixed)))


def _measure_audio(v):
    """ebur128 量整条片的积分响度与真峰，返回 (I, TPK)，量不到给 None。"""
    p = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-i", v,
                        "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    i_val = tp_val = None
    for line in (p.stderr or "").splitlines():
        s = line.strip()
        if s.startswith("I:") and "LUFS" in s:
            try:
                i_val = float(s.split()[1])
            except (IndexError, ValueError):
                pass
        elif s.startswith("Peak:") and "dBFS" in s:
            try:
                tp_val = float(s.split()[1])
            except (IndexError, ValueError):
                pass
    return i_val, tp_val


def limit_peak(v, cfg):
    """响度对齐 + 真峰卡线，视频流 copy 不重编码。

    V2.6.3 只做固定 −2 dB 限峰，实测能压住峰（+0.71 → −1.52 dBTP），但遇到原本
    偏轻的片会连响度一起带出窗口：2026-12-10 那轮 8 段片 raw I=−14.9，限完变
    −15.21 LUFS，T4（−14±1）反而挂。V2.6.4 改成先量后修：ebur128 量积分响度，
    按 `audio_target_lufs`（默认 −14）补齐增益（钳在 ±6 dB），再 alimiter 把真峰
    卡到 `audio_peak_db`（默认 −1.5，给 aac 重编码留 0.5 dB 回弹）。设
    `audio_fix: false` 可整段关掉。
    """
    if not cfg.get("audio_fix", True):
        return v
    if not os.path.exists(FFMPEG):
        print("\n! 没找到 ffmpeg（%s），跳过音频修正 —— T4/T5 可能不过" % FFMPEG)
        return v
    target = float(cfg.get("audio_target_lufs", -14.0))
    peak_db = float(cfg.get("audio_peak_db", -1.5))
    i_val, tp_val = _measure_audio(v)
    if i_val is None:
        print("\n! 量不到响度，跳过音频修正（T4/T5 需人工看）")
        return v
    gain = max(-6.0, min(6.0, target - i_val))
    limit = 10 ** (peak_db / 20.0)
    out = os.path.splitext(v)[0] + "__tp.mp4"
    print("\n音频修正 实测 I=%.2f LUFS 真峰=%.1f dBTP → 增益%+.2f dB + 限峰%.1f dB → %s"
          % (i_val, tp_val if tp_val is not None else 0.0, gain, peak_db,
             os.path.basename(out)))
    p = subprocess.run([FFMPEG, "-y", "-i", v, "-c:v", "copy",
                        "-af", "volume=%.2fdB,alimiter=limit=%.4f:level=disabled" % (gain, limit),
                        "-c:a", "aac", "-b:a", "192k", out],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0 or not os.path.exists(out):
        print("! 音频修正失败，保留原片：%s" % (p.stderr or "")[-300:])
        return v
    return out


def post(path, obj):
    req = urllib.request.Request(HOST + path, data=json.dumps(obj).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def wait_ready():
    for _ in range(90):
        try:
            st = json.load(urllib.request.urlopen(HOST + "/system_stats", timeout=3))
            return st
        except Exception:
            time.sleep(2)
    print("× ComfyUI 没起来（8188 无响应）")
    sys.exit(2)


def poll(pid, limit_min=60):
    t0 = time.time()
    while time.time() - t0 < limit_min * 60:
        try:
            h = json.load(urllib.request.urlopen(HOST + "/history/" + pid, timeout=10))
            if pid in h:
                return h[pid]
        except Exception:
            pass
        el = int(time.time() - t0)
        print("    ... %02d:%02d" % (el // 60, el % 60), end="\r")
        time.sleep(10)
    print("\n× 超时 %d 分钟" % limit_min)
    return None


def save_cfg(cfg):
    with open(cfg["_path"], "w", encoding="utf-8") as f:
        d = {k: v for k, v in cfg.items() if not k.startswith("_")}
        json.dump(d, f, ensure_ascii=False, indent=2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(HERE, "configs", "EP01-P1.json"))
    ap.add_argument("--project", default="", help="作品根目录（不填则看配置 project_root / 环境变量 WINLY_PROJECT / 脚本上一级）")
    ap.add_argument("--unlock-once", action="store_true")
    ap.add_argument("--accept-fingerprint", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--resume", action="store_true",
                    help="复用配置里的 project_dir 存档目录（断点续跑 / 只补末段）。"
                         "默认每次用 <project_dir>_<时间戳> 的独立目录，避免采样器拿旧分段拼一遍还报 success")
    ap.add_argument("--backend", default="", choices=("", "hyperflow", "buqi"),
                    help="出片后端：hyperflow=原口径整模型；buqi=双卡 Ulysses SP + 3 步蒸馏 LoRA"
                         "（736×416 / cache Off / --fp16-vae，20 s 片 80.24 s）。不填则读配置 backend")
    a = ap.parse_args()

    if not os.path.exists(a.config):
        print("× 配置不存在：%s" % a.config)
        sys.exit(2)
    cfg = json.load(io.open(a.config, encoding="utf-8"))
    cfg["_path"] = a.config
    if a.backend:
        cfg["backend"] = a.backend

    root = (a.project or cfg.get("project_root")
            or os.environ.get("WINLY_PROJECT") or os.path.dirname(HERE))
    set_project(root, cfg)

    # 存档目录隔离（V2.4.2）：SequenceForge 看到同名 存档目录 里已有 seg_*.mp4 会直接复用，
    # 只重拼一条 final 还报 success —— 实测整片「重跑」只用 4 分 56 秒，画面全是旧的。
    # 默认每次给独立目录；要断点续跑显式 --resume。
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    base_dir = cfg.get("project_dir") or cfg["run_name"]
    cfg["project_dir"] = base_dir if a.resume else "%s_%s" % (base_dir, stamp)

    print("=" * 74)
    print("  %s   %s" % (cfg.get("episode", "?"), cfg.get("scene", "")))
    print("  配置 %s" % os.path.basename(a.config))
    print("  作品 %s" % SRC)
    print("=" * 74)

    # 稿子先校、环境后锁（V2.4.1）。build_segments + validate_all 纯本地、毫秒级，
    # 放前面才能先暴露「段 2 缺 handoff」这类错；否则得先把工作流指纹、节点契约对齐、
    # 甚至等 ComfyUI 起来（wait_ready），才看得见稿子的错。
    sbfile = os.path.join(SRC, cfg["storyboard"])
    doc, texts = build_segments(cfg)
    validate_all(sbfile, doc, texts)

    wf, actual_md5, waived = lock_workflow(cfg, a.unlock_once, a.accept_fingerprint)
    lock_nodes(wf, cfg)
    if a.dry_run:
        print("\n（--dry-run 跳过锁三与提交）")
    else:
        wait_ready()
        lock_classes(cfg)

    total = sum(round(float(s["seconds"]) * 24) for s in doc["shots"])
    # 链式续拍的真实帧数账（2026-12-20 实测多批运行）：每段提交 17k+5，只有首段真出 17k+5，
    # 第 2 段起每段少 5 帧（接缝那 5 帧不重复输出）。所以成片 = 首段 + 其余各 -5。
    chain = total - 5 * (len(doc["shots"]) - 1) if len(doc["shots"]) > 1 else total
    print("\n提交计划")
    print("     分镜 %s" % os.path.basename(sbfile))
    print("     段数 %d　请求帧 %d（%.2f 秒）　实出帧 %d（%.2f 秒）"
          % (len(doc["shots"]), total, total / 24.0, chain, chain / 24.0))
    print("     画幅 %d×%d　预设 %s" % (cfg.get("width") or 736, cfg.get("height") or 416,
                                       cfg.get("preset") or "Draft"))
    print("     参考图 %s" % [r.get("as") for r in (cfg.get("refs") or [])])
    if backend_name(cfg) != "hyperflow":
        print("     出片后端 buqi · 双卡 SP(world_size=%d) + LoRA %s · %s×%d 步 · cache Off · 需 --fp16-vae"
              % (int(cfg.get("world_size") or 2),
                 os.path.basename(cfg.get("lora") or BUQI_LORA)[:48],
                 cfg.get("scheduler") or "beta", int(cfg.get("steps") or 3)))
    else:
        print("     出片后端 hyperflow · 整模型（原口径）")
    print("     工作流指纹 %s%s" % (actual_md5[:8], "（本次豁免）" if waived else ""))
    print("     存档目录 %s%s" % (cfg["project_dir"], "（--resume 复用）" if a.resume else "（本次独占，不复用旧分段）"))

    if a.dry_run:
        print("\n--dry-run 结束，未提交。")
        return 0

    refs = prep_refs(cfg)
    engine = str(cfg.get("engine") or "A").upper()
    print("     引擎 %s" % ("B · SequenceForge 段间引导续拍" if engine == "B"
                            else "A · H3-Continuum 导演台接管"))
    if engine == "B":
        prompt, total_frames = build_api_b(wf, doc, texts, refs, cfg)
        for k, v in prompt.items():
            if v["class_type"] == "H3SeamlessChainSampler":
                ds = json.loads(v["inputs"]["导演台状态"])
                print("     导演台状态：%d 段 / %d 素材 / 引导帧 %s"
                      % (len(ds["segments"]), len(ds["ref_assets"]),
                         v["inputs"]["引导帧数"]))
    else:
        prompt, total_frames = build_api(wf, doc, texts, refs, cfg)

    fix_devices(prompt)

    # 存档：提交前把完整 prompt 落盘，出问题能查到底发了什么
    run_dir = os.path.join(LEDGER, "%s_%s" % (cfg["run_name"], stamp))
    os.makedirs(run_dir, exist_ok=True)
    snap = copy.deepcopy(prompt)
    with open(os.path.join(run_dir, "prompt.json"), "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, indent=2)
    with open(os.path.join(run_dir, "config.json"), "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in cfg.items() if not k.startswith("_")}, f,
                  ensure_ascii=False, indent=2)
    with open(os.path.join(run_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump({"workflow": os.path.basename(cfg["workflow"]["path"]),
                   "workflow_md5": actual_md5, "waived": waived,
                   "storyboard": os.path.basename(sbfile),
                   "segments": len(doc["shots"]), "frames": total_frames,
                   "submitted_at": stamp}, f, ensure_ascii=False, indent=2)
    print("\n存档 %s" % run_dir)

    try:
        r = post("/prompt", {"prompt": prompt, "client_id": "runep-" + uuid.uuid4().hex[:8]})
    except urllib.error.HTTPError as e:
        print("× HTTP %s" % e.code)
        print("  " + e.read().decode("utf-8", "replace")[:2500])
        return 1
    pid = r.get("prompt_id")
    if r.get("node_errors"):
        print("× node_errors: %s" % json.dumps(r["node_errors"], ensure_ascii=False)[:2000])
        return 1
    submit_epoch = time.time()
    print("已提交 prompt_id=%s" % pid)
    with open(os.path.join(run_dir, "meta.json"), "r+", encoding="utf-8") as f:
        m = json.load(f)
        m["prompt_id"] = pid
        f.seek(0); f.truncate()
        json.dump(m, f, ensure_ascii=False, indent=2)

    print("\n等待完成（Ctrl+C 可中断，任务仍在 ComfyUI 里跑）")
    hist = poll(pid)
    if not hist:
        return 1

    status = hist.get("status") or {}
    print("\n状态 %s" % status.get("status_str", "?"))
    outs = []
    for nid, o in (hist.get("outputs") or {}).items():
        # SaveVideo 走的是 "images" 键（带 subfolder），gifs/videos 是别家节点的键
        for key in ("images", "gifs", "videos"):
            for v in (o.get(key) or []):
                if isinstance(v, dict) and v.get("filename"):
                    outs.append(v)
        for t in (o.get("text") or []):
            print("\n--- 节点 %s 报告 ---" % nid)
            print(str(t)[:3000])
    print("产物 %s" % [v["filename"] for v in outs])

    # B 采样器自己成片（output_node=False，IMAGE 输出只是单帧封面）：
    # 真成片在 output\h3_projects\<project_dir>\finals\final_*.mp4
    if engine == "B":
        pdir = os.path.join(CF, "output", "h3_projects",
                            cfg.get("project_dir") or cfg["run_name"])
        cand = []
        for p in glob.glob(os.path.join(pdir, "finals", "final_*.mp4")):
            try:
                if os.path.getmtime(p) >= submit_epoch - 5:
                    cand.append(p)
            except OSError:
                pass
        if not cand:  # 退化：全 output 扫，但排除 1 帧空壳
            for root, _, files in os.walk(os.path.join(CF, "output")):
                for fn in files:
                    if fn.lower().endswith(".mp4"):
                        p = os.path.join(root, fn)
                        try:
                            if os.path.getmtime(p) >= submit_epoch - 5:
                                cand.append(p)
                        except OSError:
                            pass
        vids = sorted(cand, key=os.path.getmtime, reverse=True)
        if not vids:
            print("\n× 没找到本次成片 —— finals 与 output 都没有新 mp4")
        # 分段新产校验（V2.4.2）：成片 mtime 是新的不代表画面是新的。
        # 采样器认存档里已有的分段缓存（finals\seg_*.mp4 与根目录 seg_*.pt 两处）时只重拼 final。
        segs = (sorted(glob.glob(os.path.join(pdir, "finals", "seg_*.mp4")))
                + sorted(glob.glob(os.path.join(pdir, "seg_*.pt"))))
        n_seg = len(doc["shots"])
        stale = [p for p in segs if os.path.getmtime(p) < submit_epoch - 5]
        if stale or len(segs) < n_seg:
            print("\n× 这次没有真正重渲：存档目录 %s 里有 %d/%d 段是旧的（%s）"
                  % (cfg["project_dir"], len(stale), n_seg,
                     ", ".join(os.path.basename(p) for p in stale[:4]) or "段数不足"))
            print("  采样器复用了这个目录里已有的分段缓存，成片只是重拼。"
                  "不带 --resume 重跑，让它用 <project_dir>_<时间戳> 的独立目录。")
            return 4
    else:
        vids = [os.path.join(CF, "output", v.get("subfolder") or "", v["filename"]) for v in outs]
        vids = [p for p in vids if os.path.exists(p) and p.endswith(".mp4")]
    if vids:
        v = max(vids, key=os.path.getmtime)
        v = limit_peak(v, cfg)
        print("\n跑质检 %s" % os.path.basename(v))
        # 段界按「实出帧」累加，不按请求秒数累加：链式续拍只有首段真出 17k+5，
        # 第 2 段起每段少 5 帧（SKILL 第八节「帧数账」）。按秒数累加会让第二道缝
        # 起偏 ~0.21 s（5 帧），h3qc 的段界判据当场取错位置。
        seams = []
        acc = 0
        shots = doc["shots"]
        for i, s in enumerate(shots):
            req = int(round(float(s["seconds"]) * 24))
            acc += req if i == 0 else max(0, req - 5)
            if i < len(shots) - 1:
                seams.append("%.2f" % (acc / 24.0))
        cmd = [sys.executable, os.path.join(HERE, "h3qc.py"), v,
               "--segments", str(len(doc["shots"])), "--note", cfg["run_name"]]
        if seams:
            cmd += ["--seams", ",".join(seams)]
        subprocess.run(cmd)

        # 语义核对表（V2.4.3）：技术检拦不住「琴身没了」「多一只手」，
        # 这里把每段首/中/尾三帧摆出来，只问三件事。失败不挡出片，但会把话说死。
        try:
            sb = os.path.join(root, cfg["storyboard"]) if not os.path.isabs(cfg["storyboard"]) \
                else cfg["storyboard"]
            out_dir = os.path.join(root, "成片", "_核对")
            subprocess.run([sys.executable, os.path.join(HERE, "qc_semantic.py"), v,
                            "--json", sb, "--out", out_dir])
            print("\n× 上面那张语义表没看，不许说成片过了。")
        except Exception as e:
            print("\n! 语义核对表没生成（%s）：成片仍需人工看抽帧" % e)
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
