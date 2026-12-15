# -*- coding: utf-8 -*-
"""
Winly Drama · 资产图生成（MiniMax H3 生图）

没有资产图就跑这个，别拿别的模型凑。它和出片用的是同一套 H3 权重，
所以生成出来的脸和片子里的脸是同一个体系。

用法：
    python gen_asset.py --project <作品根> [--spec 资产清单.json] [--dry-run] [--only C01,S01]

默认清单位置：<作品根>\\剧本\\assets.json
清单格式见 templates\\assets.example.json
"""
import argparse
import io
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request

API = "http://127.0.0.1:8188"
CF = os.environ.get("WINLY_COMFYUI") or r"D:\comfyui_V10.3_整合版（绘世）\ComfyUI"

MODEL_DIRS = {"unet": "diffusion_models", "clip": "text_encoders", "vae": "vae"}

DEFAULT_NEG = (
    "cartoon, anime, cgi, 3d render, plastic skin, airbrushed, over-smoothed, beautified, "
    "different faces, inconsistent identity, deformed hands, extra fingers, missing fingers, "
    "text, labels, watermark, logo"
)

STYLE_TAIL = {
    # 3D 国漫（仿三维国风动画）：画风靠正向提示词的尾句钉住，负向分支被 ConditioningZeroOut 清零，不靠 negative
    "3d_guoman": (
        " Rendered as a Chinese 3D animated feature film: fully three-dimensional volume, "
        "physically based materials, subsurface-scattering skin with fine pores and faint "
        "flaws, fabric with visible weave and thread, hair as thin three-dimensional strands, "
        "cinematic depth of field, volumetric light, soft global illumination and real contact "
        "shadows on surfaces. High-end CG animation look — not a drawing, no cel shading, "
        "no ink outline, no flat colour blocks."
    ),
    "photoreal": " Shot as live-action photoreal cinematography.",
}
STYLE = "3d_guoman"

STYLE_NEG = {
    # 3D 国漫（仿三维国风动画，2026-12 起为默认画风）
    "3d_guoman": (
        "cel shading, flat shading, 2d anime, manga line art, ink outline, thick black contour, "
        "poster flat color, screentone, chibi proportions, plastic skin, airbrushed, over-smoothed, "
        "beautified, different faces, inconsistent identity, deformed hands, extra fingers, "
        "missing fingers, text, labels, watermark, logo"
    ),
    # 写实影视
    "photoreal": (
        "cartoon, anime, cel shading, 3d render look, plastic skin, airbrushed, over-smoothed, "
        "beautified, different faces, inconsistent identity, deformed hands, extra fingers, "
        "missing fingers, text, labels, watermark, logo"
    ),
}

DEFAULTS = {
    "w": 2048, "h": 2048, "steps": 6, "cfg": 1.0, "seed": 44,
    "sampler": "euler", "scheduler": "simple", "denoise": 1.0,
    "unet": "minimax/minimax_h3_image_pruned-Q8_0.gguf",
    "clip": "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
    "clip_type": "minimax",
    "vae": "minimax_h3_image_vae_fp16.safetensors",
    "device_unet": "cuda:0",
    "device_clip": "cuda:0",
    "negative": STYLE_NEG["3d_guoman"],
}


def model_path(kind, name):
    return os.path.join(CF, "models", MODEL_DIRS[kind], name.replace("\\", os.sep))


def http_json(path, payload=None, timeout=180):
    if payload is None:
        return json.loads(urllib.request.urlopen(API + path, timeout=timeout).read())
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(API + path, data=data,
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def check_env(d):
    ok = True
    print("== 环境检查 ==")
    for kind in ("unet", "clip", "vae"):
        p = model_path(kind, d[kind])
        if os.path.exists(p):
            print("  [OK] %s  %s" % (kind, os.path.basename(p)))
        else:
            print("  [缺] %s  %s" % (kind, p))
            ok = False
    try:
        oi = http_json("/object_info", timeout=120)
        need = ["UnetLoaderGGUFMultiGPU", "MiniMaxH3ImageConditioning",
                "ConditioningZeroOut", "CLIPLoaderMultiGPU", "VAELoader",
                "KSampler", "VAEDecode", "SaveImage"]
        miss = [c for c in need if c not in oi]
        print("  节点 %s" % ("齐备" if not miss else "缺 %s" % miss))
        ok = ok and not miss
    except Exception as e:
        print("  [×] 连不上 ComfyUI：%s" % e)
        ok = False
    return ok


def resolve_devices(d):
    """把写死的 device 回退到本实例真看得见的设备。

    病灶：DEFAULTS 里 unet 走 cuda:0、clip 走 cuda:1（双卡分摊）。
    只起 GPU0 一个实例时，ComfyUI 暴露的设备列表只有 ['cpu','cuda:0']，
    提交直接 HTTP 400 value_not_in_list（device: 'cuda:1' not in [...]），一张都出不来。
    """
    try:
        info = http_json("/object_info/CLIPLoaderMultiGPU", timeout=30)
        inp = (info or {}).get("CLIPLoaderMultiGPU", {}).get("input", {}) or {}
        opts = None
        # device 是这个节点的 optional 输入（required 里只有 clip_name / type），两处都试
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
    for k in ("device_unet", "device_clip"):
        if d.get(k) not in allowed:
            print("  ! %s=%s 不在本实例可用设备 %s，回退 %s" % (k, d.get(k), allowed, fallback))
            d[k] = fallback


def build(asset, d):
    p = asset["prompt"].strip()
    if STYLE in STYLE_TAIL and STYLE_TAIL[STYLE].strip() not in p:
        p = p + STYLE_TAIL[STYLE]
    prefix = "资产/%s" % asset["key"]
    return {
        "1": {"class_type": "UnetLoaderGGUFMultiGPU",
              "inputs": {"unet_name": d["unet"], "device": d["device_unet"]}},
        "2": {"class_type": "CLIPLoaderMultiGPU",
              "inputs": {"clip_name": d["clip"], "type": d["clip_type"],
                         "device": d["device_clip"]}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": d["vae"]}},
        "20": {"class_type": "MiniMaxH3ImageConditioning",
               "inputs": {"clip": ["2", 0], "prompt": p,
                          "width": int(asset.get("w") or d["w"]),
                          "height": int(asset.get("h") or d["h"]),
                          "vae": ["3", 0]}},
        "21": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["20", 0]}},
        "30": {"class_type": "KSampler",
               "inputs": {"model": ["1", 0], "positive": ["20", 0], "negative": ["21", 0],
                          "latent_image": ["20", 1],
                          "seed": int(asset.get("seed") or d["seed"]),
                          "steps": int(d["steps"]), "cfg": float(d["cfg"]),
                          "sampler_name": d["sampler"], "scheduler": d["scheduler"],
                          "denoise": float(d["denoise"])}},
        "31": {"class_type": "VAEDecode", "inputs": {"samples": ["30", 0], "vae": ["3", 0]}},
        "32": {"class_type": "SaveImage",
               "inputs": {"images": ["31", 0], "filename_prefix": prefix}},
    }


def wait(pid, limit=900):
    t0 = time.time()
    while time.time() - t0 < limit:
        try:
            h = http_json("/history/" + pid, timeout=30)
        except Exception:
            h = {}
        if pid in h:
            imgs = []
            for _nid, o in (h[pid].get("outputs") or {}).items():
                for im in (o.get("images") or []):
                    imgs.append(im)
            return h[pid].get("status", {}).get("status_str"), imgs
        el = int(time.time() - t0)
        print("    ... %02d:%02d" % (el // 60, el % 60), end="\r")
        time.sleep(5)
    return "TIMEOUT", []


def scene_preflight(assets):
    """资产卡提交前自检：场景清单缺项/写了禁物、道具缺状态或有手，直接拦下不提交。

    出图一张要 20 秒，写完提示词就先拦，别等图出来才发现画错了地方、或道具图上多只手。
    """
    try:
        import check_scene as CS
    except Exception as e:
        print("  ! 载入 check_scene 失败（%s），跳过资产自检" % e)
        return True
    bad = []
    for x in assets:
        kind = (x.get("kind") or "")
        key = x.get("key") or "?"
        prompt = x.get("prompt") or ""

        if kind == "scene":
            miss = [k for k in ("place", "view", "must_have", "must_not_have") if not x.get(k)]
            if miss:
                bad.append("%s 场景清单缺字段 %s（没有 must_not_have 等于不设防）" % (key, miss))
                continue
            hit = CS.hits(prompt, x.get("must_not_have") or [])
            if hit:
                bad.append("%s 正向提示词写了禁物 %s（写了就等于点菜）" % (key, hit))
                print("      正解：把这些东西从描述里删掉，用正面句子写清这个空间里有什么")
            txt = CS.hits(prompt, CS.TEXT_WORDS, allow_negated=True)
            if txt:
                bad.append("%s 正向提示词带文字元素 %s（AI 写中文必镜像或乱码）" % (key, txt))
            rev = x.get("reverse")
            if rev is not None and (not isinstance(rev, dict) or not rev.get("prompt")):
                bad.append("%s 反打卡声明了但没 prompt（补不了那面墙）" % key)

        elif kind == "prop":
            miss = [k for k in ("file", "prompt", "state") if not x.get(k)]
            if miss:
                bad.append("%s 道具卡缺字段 %s（state 写初始→中间→最终，无变化写 no state change）"
                           % (key, miss))
                continue
            hp = CS.hits(prompt, CS.PROP_HUMAN_WORDS, allow_negated=True)
            if hp:
                bad.append("%s 道具提示词带人物/手 %s（道具图必须纯静物，出人就长第二只手）" % (key, hp))
                print("      正解：只写这件东西本身，人和手交给分镜去写")
            txt = CS.hits(prompt, CS.TEXT_WORDS, allow_negated=True)
            if txt:
                bad.append("%s 道具提示词带文字元素 %s（AI 写中文必镜像或乱码）" % (key, txt))
    if bad:
        print("\n== 资产自检 ==")
        for b in bad:
            print("  × %s" % b)
        return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True, help="作品根目录")
    ap.add_argument("--spec", default="", help="资产清单 json，默认 <作品根>\\剧本\\assets.json")
    ap.add_argument("--out", default="", help="输出目录，默认清单里的 out_dir")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", default="", help="只跑这些 key，逗号分隔")
    a = ap.parse_args()

    root = os.path.abspath(a.project)
    spec_file = a.spec or os.path.join(root, "剧本", "assets.json")
    if not os.path.exists(spec_file):
        print("× 清单不存在：%s" % spec_file)
        print("  从 templates\\assets.example.json 抄一份改名即可")
        sys.exit(2)

    spec = json.load(io.open(spec_file, encoding="utf-8"))
    global STYLE
    STYLE = str(spec.get("style") or STYLE)
    if STYLE not in STYLE_TAIL:
        print("× 未知画风 %s，可选：%s" % (STYLE, " / ".join(STYLE_TAIL)))
        sys.exit(2)
    d = dict(DEFAULTS)
    d.update(spec.get("defaults") or {})

    out_dir = a.out or os.path.join(root, spec.get("out_dir") or r"资产卡\_refs")
    assets = spec.get("assets") or []
    if a.only:
        want = {x.strip() for x in a.only.split(",") if x.strip()}
        assets = [x for x in assets if x.get("key") in want]

    print("=" * 70)
    print("  资产图生成 · %d 项 · 画风 %s" % (len(assets), STYLE))
    print("  作品 %s" % root)
    print("  输出 %s" % out_dir)
    print("=" * 70)

    if not check_env(d):
        print("\n× 环境不齐，先解决上面标 [] 的项")
        sys.exit(1)

    resolve_devices(d)

    if not scene_preflight(assets):
        print("\n× 场景卡没过自检，一张都没提交（省下的时间够你改提示词）")
        print("  逐条核对用：python check_scene.py --project <作品根>")
        sys.exit(1)

    if a.dry_run:
        print("\n== 计划 ==")
        for x in assets:
            print("  %-8s %-6s %dx%d  %s" %
                  (x.get("key"), x.get("kind", ""),
                   int(x.get("w") or d["w"]), int(x.get("h") or d["h"]),
                   os.path.basename(x.get("file") or "")))
        print("\n--dry-run 结束，未提交。")
        return 0

    os.makedirs(out_dir, exist_ok=True)
    ledger = os.path.join(root, "_台账", "assets")
    os.makedirs(ledger, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    rows = []

    for i, x in enumerate(assets, 1):
        key = x.get("key") or ("A%02d" % i)
        print("\n[%d/%d] %s" % (i, len(assets), key))
        try:
            r = http_json("/prompt", {"prompt": build(x, d), "client_id": "winly-asset"})
        except urllib.error.HTTPError as e:
            print("  × 提交失败 HTTP %s" % e.code)
            print("    " + e.read().decode("utf-8", "replace")[:600])
            rows.append({"key": key, "status": "submit_failed"})
            continue
        if r.get("node_errors"):
            print("  × node_errors %s" % json.dumps(r["node_errors"], ensure_ascii=False)[:400])
            rows.append({"key": key, "status": "node_error"})
            continue
        pid = r["prompt_id"]
        print("  已提交 %s" % pid)
        st, imgs = wait(pid)
        print("\n  %s" % st)
        if not imgs:
            rows.append({"key": key, "status": st, "prompt_id": pid})
            continue
        im = imgs[0]
        src = os.path.join(CF, "output", im.get("subfolder", ""), im["filename"])
        dst_name = x.get("file") or (key + ".png")
        dst = os.path.join(out_dir, dst_name)
        if os.path.exists(src):
            shutil.copy2(src, dst)
            print("  → %s" % dst)
            rows.append({"key": key, "status": st, "src": src, "dst": dst,
                         "prompt_id": pid})
        else:
            print("  × 找不到落盘文件 %s" % src)
            rows.append({"key": key, "status": "missing_file", "src": src})

    with io.open(os.path.join(ledger, "gen_%s.json" % stamp), "w", encoding="utf-8") as f:
        json.dump({"spec": spec_file, "out_dir": out_dir, "rows": rows},
                  f, ensure_ascii=False, indent=2)
    done = sum(1 for r in rows if r.get("dst"))
    print("\n完成 %d/%d，台账 _台账\\assets\\gen_%s.json" % (done, len(assets), stamp))
    return 0 if done == len(assets) else 1


if __name__ == "__main__":
    sys.exit(main())
