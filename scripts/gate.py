# -*- coding: utf-8 -*-
r"""
gate.py —— 门禁台（V2.10.0 新增，出处 OneTake v2.27.0 的 S0–S7 状态机 + P0 错误目录）

七阶段之外加一道 K1（首帧定版），九个阶段一条链：

    P0 立项锁 → P1 剧本 → P2 资产卡 → P3 分镜 → P4 前端校验
              → K1 首帧定版 → P5 出片 → P6 质检 → D1 交付

子命令：
    init      建台账（<作品>\_台账\gate\）
    probe     环境自检（网关 / 工作流库 / ffmpeg / 台账可写）→ host_profile.json
    stage     改阶段状态（前面没过不许开工；跳过必须写理由）
    status    位置对账（打断、换会话、换机器，先跑这个）
    workflow  锁工作流（file_sha256 + graph_sha256 + 状态分级）
    keyframe  首帧三门槛（色温门自动算；结构门 / 视线门 / i2v 预检要签字）
    batch     批次放行（P4 过 + 首帧全签 + 工作流已锁 + 网关在线）
    motion    真运动判定（像素帧差中位数 ≥5.0 才算动了）
    ratio     有效出片率（生成总秒 ÷ 成片秒）

退出码：0 过 / 1 不过 / 2 用法或文件缺失 / 3 降级（降级不等于绿）

纯标准库。图像取色与帧差走 ffmpeg（WINLY_FFMPEG → PATH → 绘世路径），
找不到就报降级并退 3，绝不假装通过——这是 OneTake「禁止静默降级」的 H3 口径落地。

用法示例：
    python gate.py init --project "D:\作品\EP01" --mode supervised
    python gate.py probe --project "D:\作品\EP01" --config "D:\作品\EP01\剧本\配置.json"
    python gate.py stage --project "D:\作品\EP01" P3 approved --by 用户
    python gate.py status --project "D:\作品\EP01"
    python gate.py workflow --project "D:\作品\EP01" --config "D:\作品\EP01\剧本\配置.json"
    python gate.py keyframe --project "D:\作品\EP01" "资产卡\_refs\S01-琴行-H3.png"
    python gate.py keyframe --project "D:\作品\EP01" "资产卡\_refs\S01-琴行-H3.png" --sign --structure ok --gaze ok --i2v ok --by 用户
    python gate.py batch --project "D:\作品\EP01" --batch f --refs "资产卡\_refs\a.png" "资产卡\_refs\b.png"
    python gate.py motion 成片.mp4
    python gate.py ratio --project "D:\作品\EP01" --final "成片\EP01-V11e.mp4" --segs "成片\segs"
"""
import argparse
import datetime
import hashlib
import json
import os
import statistics
import subprocess
import sys
import urllib.request

SCHEMA = "1.0"

# 九阶段：code / 中文名 / 语义键 / 说明
STAGES = [
    ("P0", "立项锁", "lock", "画风锁、时长、画幅、交付口径，没锁完不许动笔"),
    ("P1", "剧本", "script", "剧本体检 S-01~S-06 过关，台词逐句可演"),
    ("P2", "资产卡", "asset", "场景四查 + 道具单实例锁 + 四张卡出齐"),
    ("P3", "分镜", "storyboard", "v3 JSON 定稿，blocking / handoff / props / size 齐备"),
    ("P4", "前端校验", "precheck", "check_all.py 六道：0 剧本 / 1 分镜 / 2 六段式 / 3 资产 / 4 预演 / 5 人眼"),
    ("K1", "首帧定版", "keyframe", "每个要出的首帧过三门槛并签字，不合格不许进批"),
    ("P5", "出片", "clip", "run_ep.py 唯一通道，批次按空间切"),
    ("P6", "质检", "qc", "技术 8 项 + 语义三问 + 抽帧三类归属"),
    ("D1", "交付", "delivery", "成片 + 后期清单 + 有效出片率一起交"),
]
STAGE_CODES = [s[0] for s in STAGES]
STATUS_VALUES = ["pending", "in_progress", "approved", "skipped", "blocked"]
WF_STATUS = {
    "verified": "已验证：本项目有产物 + 实测 QC + 用户验收",
    "conditional": "条件验证：有产物但语言/分辨率/时长没覆盖全",
    "experimental": "实验：只试跑过，正式生产需用户同意",
    "rejected": "已否决",
    "unsubmittable": "不可提交：未登记 / 哈希不符 / 网关拒绝",
}
COLOR_MIN_RB = 10.0        # 色温门：R-B 均值 ≥ +10
COLOR_MIN_WARM = 0.20      # 色温门：暖像素占比 ≥ 20%
COLOR_MAX_DELTA = 12.0     # 相邻镜 R-B 差 ≤ 12
MOTION_PASS = 5.0          # 帧差中位数 ≥5.0 才算真运动
MOTION_FAIL = 3.0          # <3.0 直接判废


# ---------------------------------------------------------------- 基础
def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def gdir(project):
    return os.path.join(os.path.abspath(project), "_台账", "gate")


def fpath(project, name):
    return os.path.join(gdir(project), name)


def read_json(p, default=None):
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def write_json(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def append_jsonl(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def read_jsonl(p):
    out = []
    if not os.path.exists(p):
        return out
    with open(p, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except Exception:
                continue
    return out


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_graph(p):
    """规范化图的哈希：键排序、去空白，换编辑器不换内容就算同一张图。"""
    try:
        with open(p, "r", encoding="utf-8") as f:
            obj = json.load(f)
        blob = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()
    except Exception:
        return ""


def _which(name):
    exe = name + (".exe" if os.name == "nt" else "")
    for d in (os.environ.get("PATH") or "").split(os.pathsep):
        if not d:
            continue
        p = os.path.join(d, exe)
        if os.path.isfile(p):
            return p
    return None


FFDIR = r"D:\comfyui_V10.3_整合版（绘世）\.ext\Library\bin"


def ffmpeg_bin():
    for c in (os.environ.get("WINLY_FFMPEG"), _which("ffmpeg"),
              os.path.join(FFDIR, "ffmpeg.exe"),
              r"D:\comfyui_V10.3_整合版（绘世）\python\ffmpeg.exe"):
        if c and os.path.isfile(c):
            return c
    return None


def ffprobe_bin():
    for c in (os.environ.get("WINLY_FFPROBE"), _which("ffprobe"),
              os.path.join(FFDIR, "ffprobe.exe"),
              r"D:\comfyui_V10.3_整合版（绘世）\python\ffprobe.exe"):
        if c and os.path.isfile(c):
            return c
    if os.name != "nt":
        for c in ("/usr/bin/ffprobe", "/usr/local/bin/ffprobe"):
            if os.path.exists(c):
                return c
    return None


def media_duration(p):
    ff = ffprobe_bin()
    if not ff or not os.path.exists(p):
        return None
    try:
        out = subprocess.run(
            [ff, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", p],
            capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
        return float(out.strip())
    except Exception:
        return None


def load_ledger(project):
    p = fpath(project, "stage_ledger.json")
    if not os.path.exists(p):
        return None
    return read_json(p)


def save_ledger(project, led):
    led["updated_at"] = now()
    write_json(fpath(project, "stage_ledger.json"), led)


def stage_index(code):
    return STAGE_CODES.index(code) if code in STAGE_CODES else -1


def prev_incomplete(led, code):
    """返回 code 之前还没 approved / 没带理由跳过的阶段列表。"""
    i = stage_index(code)
    bad = []
    for s in led["stages"][:i]:
        if s["status"] == "approved":
            continue
        if s["status"] == "skipped" and (s.get("skip_reason") or "").strip():
            continue
        bad.append(s)
    return bad


# ---------------------------------------------------------------- init
def cmd_init(a):
    project = os.path.abspath(a.project)
    if not os.path.isdir(project):
        print("× 作品根不存在：%s" % project)
        return 2
    if os.path.exists(fpath(project, "stage_ledger.json")) and not a.force:
        print("! 台账已存在，不覆盖（要重建加 --force，会先备份）")
        print("  %s" % fpath(project, "stage_ledger.json"))
        return 2
    os.makedirs(gdir(project), exist_ok=True)
    old = fpath(project, "stage_ledger.json")
    if os.path.exists(old):
        bak = old + ".bak-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        os.replace(old, bak)
        print("  旧台账已备份：%s" % os.path.basename(bak))

    led = {
        "schema_version": SCHEMA,
        "project": os.path.basename(project),
        "project_root": project,
        "created_at": now(),
        "updated_at": now(),
        "mode": a.mode,
        "mode_values": ["supervised", "unattended"],
        "current_stage": "P0",
        "rules": [
            "上一阶段未 approved，下一阶段不得开工；skipped 必须写 skip_reason。",
            "approved_by 写具体岗位或「用户」，不写 auto/system；无人值守自动通过记 user_delegated:<规则号>。",
            "history 只追加不覆盖；每次状态变化记时间、人、原因。",
            "打断 / 换会话 / 换机器后先跑 gate.py status 对账，不凭记忆定位进度。",
            "P5 开工前必须有 host_profile.json 且 gateway=true；降级项写进 degradations，交付时随片交。",
        ],
        "stages": [
            {"stage": c, "name": n, "key": k, "desc": d, "status": "pending",
             "approved_by": None, "approved_at": None, "artifacts": [],
             "skip_reason": None, "blocked_by": [], "history": []}
            for c, n, k, d in STAGES
        ],
    }
    save_ledger(project, led)
    for name in ("workflow_ledger.jsonl", "keyframe_ledger.jsonl", "batch_ledger.jsonl"):
        p = fpath(project, name)
        if not os.path.exists(p):
            open(p, "a", encoding="utf-8").close()
    print("√ 台账建好：%s" % gdir(project))
    print("  模式：%s（监督式每个阶段要人批；无人值守只在 P0-blocker 停）" % a.mode)
    print("  下一步：gate.py probe --project \"%s\" --config <配置.json>" % project)
    return 0


# ---------------------------------------------------------------- probe
def _get(url, timeout=3):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")
    except Exception as e:
        return "ERR:%s" % e


def cmd_probe(a):
    project = os.path.abspath(a.project)
    if not os.path.isdir(gdir(project)):
        print("× 还没建台账：先跑 gate.py init --project \"%s\"" % project)
        return 2
    host = (a.host or os.environ.get("WINLY_HOST") or "http://127.0.0.1:8188").rstrip("/")
    prof = {"checked_at": now(), "host": host, "degradations": [], "blocking": []}

    # 1 网关
    stats = _get(host + "/system_stats", 3)
    prof["gateway"] = not stats.startswith("ERR:")
    prof["gateway_detail"] = "200" if prof["gateway"] else stats[:120]
    if prof["gateway"]:
        q = _get(host + "/queue", 3)
        try:
            j = json.loads(q)
            prof["queue_running"] = len(j.get("queue_running") or [])
            prof["queue_pending"] = len(j.get("queue_pending") or [])
            if prof["queue_running"] == 0:
                prof["degradations"].append("队列没有 running 任务（实例空转，不等于坏）")
        except Exception:
            prof["queue_running"] = None
        oi = _get(host + "/object_info/CLIPLoaderMultiGPU", 5)
        try:
            dev = (json.loads(oi)["CLIPLoaderMultiGPU"]["input"]["optional"]["device"][0])
            prof["clip_devices"] = dev
        except Exception:
            prof["clip_devices"] = None
            prof["degradations"].append("读不到 CLIPLoaderMultiGPU 的设备列表（142 回退无法预判）")
    else:
        prof["blocking"].append("网关不可达：P5 出片阶段禁止开工")

    # 2 工作流库
    wf = {}
    cfg = read_json(a.config) if a.config else None
    if cfg and cfg.get("workflow"):
        w = cfg["workflow"]
        wf["path"] = w.get("path", "")
        wf["exists"] = bool(wf["path"]) and os.path.isfile(wf["path"])
        if wf["exists"]:
            wf["sha256"] = sha256_file(wf["path"])[:16]
            wf["graph_sha256"] = sha256_graph(wf["path"])[:16]
            md5cfg = (w.get("md5") or "").lower()
            h = hashlib.md5(open(wf["path"], "rb").read()).hexdigest()
            wf["md5"] = h
            wf["md5_match"] = (not md5cfg) or (h == md5cfg)
            if not wf["md5_match"]:
                prof["blocking"].append("工作流 MD5 与配置不一致（锁一不过）：%s ≠ %s" % (h[:12], md5cfg[:12]))
        else:
            prof["blocking"].append("工作流文件不存在：%s" % (wf["path"] or "(配置没写)"))
    elif a.config:
        prof["degradations"].append("配置里没有 workflow 段，工作流库没查")
    else:
        prof["degradations"].append("没给 --config，工作流库没查")

    # 3 剪辑/测量后端
    prof["ffmpeg"] = ffmpeg_bin()
    prof["ffprobe"] = ffprobe_bin()
    if not prof["ffmpeg"]:
        prof["degradations"].append("没有 ffmpeg：色温门 / 帧差 / 有效出片率全部降级为人工（退 3，不算绿）")

    # 4 台账可写
    try:
        t = fpath(project, ".wtest")
        with open(t, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(t)
        prof["ledger_writable"] = True
    except Exception as e:
        prof["ledger_writable"] = False
        prof["blocking"].append("台账目录不可写：%s" % e)

    prof["python"] = sys.version.split()[0]
    write_json(fpath(project, "host_profile.json"), prof)

    print("=" * 72)
    print("  环境自检  %s" % host)
    print("=" * 72)
    print("  网关        %s" % ("在线" if prof["gateway"] else "不可达"))
    if prof.get("clip_devices"):
        print("  可见设备    %s" % ",".join(map(str, prof["clip_devices"])))
    if wf:
        print("  工作流      %s  md5:%s  graph:%s" % (
            "在" if wf.get("exists") else "缺", wf.get("md5", "-")[:12], wf.get("graph_sha256", "-")[:12]))
    print("  ffmpeg      %s" % (prof["ffmpeg"] or "缺（降级）"))
    print("  台账可写    %s" % ("是" if prof["ledger_writable"] else "否"))
    if prof["degradations"]:
        print("\n  降级项（写进交付清单，不许当没发生）：")
        for d in prof["degradations"]:
            print("    ! %s" % d)
    if prof["blocking"]:
        print("\n  阻断项（不解决不许进 P5）：")
        for d in prof["blocking"]:
            print("    × %s" % d)
        return 1
    if prof["degradations"]:
        return 3
    print("\n  全项通过。")
    return 0


# ---------------------------------------------------------------- stage
def cmd_stage(a):
    project = os.path.abspath(a.project)
    led = load_ledger(project)
    if not led:
        print("× 没有台账：先跑 gate.py init --project \"%s\"" % project)
        return 2
    code = a.stage.upper()
    i = stage_index(code)
    if i < 0:
        print("× 不认识的阶段 %s，可选：%s" % (code, " ".join(STAGE_CODES)))
        return 2
    st = a.status.lower()
    if st not in STATUS_VALUES:
        print("× 状态只能是 %s" % " / ".join(STATUS_VALUES))
        return 2
    node = led["stages"][i]

    if st in ("in_progress", "approved"):
        bad = prev_incomplete(led, code)
        if bad:
            print("× 前面还有 %d 个阶段没过：%s" % (len(bad), "、".join("%s %s" % (b["stage"], b["status"]) for b in bad)))
            print("  要么把它推到 approved，要么 skipped 并写 --skip-reason。")
            return 1
        if code == "P5" and not a.force:
            prof = read_json(fpath(project, "host_profile.json"))
            if not prof:
                print("× P5 禁止开工：没有 host_profile.json，先跑 gate.py probe")
                return 1
            if prof.get("blocking"):
                print("× P5 禁止开工：自检有阻断项 %s" % prof["blocking"])
                return 1
            if not prof.get("gateway"):
                print("× P5 禁止开工：网关不可达")
                return 1

    if st == "skipped" and not (a.skip_reason or "").strip():
        print("× 跳过必须写 --skip-reason，否则下游当成「没做」。")
        return 1
    if st == "approved" and not (a.by or "").strip():
        print("× approved 必须写 --by（具体岗位或「用户」），不许留空。")
        return 1

    node["status"] = st
    if st == "approved":
        node["approved_by"] = a.by
        node["approved_at"] = now()
    if st == "skipped":
        node["skip_reason"] = a.skip_reason
        node["approved_by"] = a.by or "用户"
    if a.artifact:
        node["artifacts"] = sorted(set(node["artifacts"] + a.artifact))
    if a.note:
        node["history"].append({"at": now(), "to": st, "by": a.by or "-", "note": a.note})
    led["current_stage"] = code
    save_ledger(project, led)
    print("√ %s %s → %s%s" % (code, node["name"], st,
                              "（%s）" % a.by if a.by else ""))
    nxt = STAGE_CODES[i + 1] if i + 1 < len(STAGE_CODES) else None
    if st == "approved" and nxt:
        print("  下一阶段：%s" % nxt)
    return 0


# ---------------------------------------------------------------- status
def cmd_status(a):
    project = os.path.abspath(a.project)
    led = load_ledger(project)
    if not led:
        print("× 没有台账：%s" % fpath(project, "stage_ledger.json"))
        return 2
    print("=" * 72)
    print("  位置对账  %s" % led.get("project", os.path.basename(project)))
    print("  模式 %s   建立 %s   更新 %s" % (led.get("mode"), led.get("created_at"), led.get("updated_at")))
    print("=" * 72)
    mark = {"pending": "·", "in_progress": ">", "approved": "√", "skipped": "-", "blocked": "x"}
    for s in led["stages"]:
        extra = ""
        if s["status"] == "approved":
            extra = "  %s %s" % (s.get("approved_by") or "", (s.get("approved_at") or "")[:16])
        elif s["status"] == "skipped":
            extra = "  %s" % (s.get("skip_reason") or "")
        print("  %s %-3s %-8s %-12s%s" % (mark.get(s["status"], "?"), s["stage"], s["name"], s["status"], extra))
    cur = next((s for s in led["stages"] if s["status"] not in ("approved", "skipped")), None)
    print("-" * 72)
    if cur:
        print("  当前：%s %s — %s" % (cur["stage"], cur["name"], cur["desc"]))
        nxt = STAGE_CODES[stage_index(cur["stage"]) + 1] if stage_index(cur["stage"]) + 1 < len(STAGE_CODES) else None
        print("  下一步：把 %s 做出来推 approved%s" % (cur["stage"], "，然后才轮到 %s" % nxt if nxt else ""))
    else:
        print("  九个阶段全过。交付时别忘把降级项和后期清单一起交。")

    prof = read_json(fpath(project, "host_profile.json"))
    if prof:
        print("  自检：网关%s / ffmpeg%s / 阻断 %d 项 / 降级 %d 项" % (
            "在线" if prof.get("gateway") else "离线",
            "有" if prof.get("ffmpeg") else "缺",
            len(prof.get("blocking") or []), len(prof.get("degradations") or [])))
    else:
        print("  自检：没跑过 probe（P5 会拦）")
    wf = read_jsonl(fpath(project, "workflow_ledger.jsonl"))
    kf = read_jsonl(fpath(project, "keyframe_ledger.jsonl"))
    signed = [k for k in kf if k.get("signed")]
    print("  工作流记录 %d 条 / 首帧记录 %d 条（已签 %d）" % (len(wf), len(kf), len(signed)))
    ratio = read_json(fpath(project, "ratio.json"))
    if ratio:
        print("  有效出片率 %.3f（生成 %.2fs ÷ 成片 %.2fs，%s）" % (
            ratio["ratio"], ratio["generated_s"], ratio["final_s"], ratio["at"]))
    return 0


# ---------------------------------------------------------------- workflow
def cmd_workflow(a):
    project = os.path.abspath(a.project)
    if not os.path.isdir(gdir(project)):
        print("× 还没建台账：先 gate.py init")
        return 2
    cfg = read_json(a.config) if a.config else None
    path, name, backend, md5cfg = a.file, a.name, a.backend, ""
    if cfg and cfg.get("workflow"):
        path = path or cfg["workflow"].get("path", "")
        name = name or os.path.basename(path) or "workflow"
        backend = backend or cfg.get("backend", "")
        md5cfg = (cfg["workflow"].get("md5") or "").lower()
    if not path or not os.path.isfile(path):
        print("× 工作流文件不存在：%s" % (path or "(用 --file 或 --config 给)"))
        return 2
    if a.status not in WF_STATUS:
        print("× 状态只能是 %s" % " / ".join(WF_STATUS))
        return 2
    rec = {
        "at": now(), "by": a.by or "-", "name": name, "backend": backend,
        "file": path, "file_sha256": sha256_file(path),
        "graph_sha256": sha256_graph(path),
        "md5": hashlib.md5(open(path, "rb").read()).hexdigest(),
        "status": a.status, "fits": a.fits or "", "not_fits": a.not_fits or "",
        "note": a.note or "",
    }
    hist = [h for h in read_jsonl(fpath(project, "workflow_ledger.jsonl")) if h.get("name") == name]
    if hist:
        last = hist[-1]
        if last.get("graph_sha256") != rec["graph_sha256"] and not a.accept:
            print("× 同一工作流的 graph 哈希变了：")
            print("    旧 %s" % (last.get("graph_sha256") or "")[:16])
            print("    新 %s" % rec["graph_sha256"][:16])
            print("  图被谁改过要查清楚。确认是有意改动再加 --accept-from %s" % (last.get("graph_sha256") or "")[:12])
            return 1
        if a.accept_from and not rec["graph_sha256"].startswith(a.accept_from):
            print("× --accept-from 对不上当前图，说明改的不是你认可的那版")
            return 1
    if md5cfg and md5cfg != rec["md5"]:
        print("! MD5 与配置不一致：配置 %s / 实际 %s" % (md5cfg[:12], rec["md5"][:12]))
        print("  要么更新配置，要么这不是你要跑的那张图。记录照写，P5 前请改到一致。")
    append_jsonl(fpath(project, "workflow_ledger.jsonl"), rec)
    print("√ 已锁：%s  %s" % (name, rec["status"]))
    print("  file  sha256 %s" % rec["file_sha256"][:16])
    print("  graph sha256 %s" % rec["graph_sha256"][:16])
    print("  %s" % WF_STATUS[rec["status"]])
    return 0 if a.status in ("verified", "conditional", "experimental") else 1


# ---------------------------------------------------------------- keyframe
def _png_pixels(path):
    """纯标准库解 PNG（8 位、非隔行、RGB/RGBA/灰度/调色板），返回 (w, h, ch, 调色板, 像素字节)。
    ffmpeg 不在时用这条；H3 出的首帧都是 8 位非隔行 PNG。"""
    import struct
    import zlib
    data = open(path, "rb").read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("不是 PNG")
    pos, idat, plte = 8, b"", None
    w = h = bd = ct = interlace = 0
    while pos + 8 <= len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        typ = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + ln]
        if typ == b"IHDR":
            w, h, bd, ct, _comp, _filt, interlace = struct.unpack(">IIBBBBB", chunk)
        elif typ == b"PLTE":
            plte = chunk
        elif typ == b"IDAT":
            idat += chunk
        elif typ == b"IEND":
            break
        pos += 12 + ln
    if bd != 8 or interlace != 0:
        raise ValueError("只支持 8 位非隔行 PNG（bd=%d interlace=%d）" % (bd, interlace))
    ch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ct)
    if not ch:
        raise ValueError("不支持的色彩类型 %d" % ct)
    if ct == 3 and not plte:
        raise ValueError("调色板缺失")
    raw = zlib.decompress(idat)
    stride = w * ch
    if len(raw) < (stride + 1) * h:
        raise ValueError("像素数据不足")
    out = bytearray(h * stride)
    prev = bytearray(stride)
    p = 0
    for y in range(h):
        f = raw[p]
        p += 1
        line = bytearray(raw[p:p + stride])
        p += stride
        if f == 1:
            for i in range(ch, stride):
                line[i] = (line[i] + line[i - ch]) & 255
        elif f == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 255
        elif f == 3:
            for i in range(stride):
                left = line[i - ch] if i >= ch else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 255
        elif f == 4:
            for i in range(stride):
                a = line[i - ch] if i >= ch else 0
                b = prev[i]
                c = prev[i - ch] if i >= ch else 0
                pa = abs(b - c)
                pb = abs(a - c)
                pc = abs(a + b - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 255
        out[y * stride:(y + 1) * stride] = line
        prev = line
    return w, h, ch, ct, plte, bytes(out)


def _stats_from_rgb(get, w, h):
    sx = max(1, w // 320)
    sy = max(1, h // 180)
    px = rb_sum = warm = luma = 0
    for y in range(0, h, sy):
        for x in range(0, w, sx):
            r, g, b = get(x, y)
            d = r - b
            rb_sum += d
            if d > 25:
                warm += 1
            luma += (r * 299 + g * 587 + b * 114) // 1000
            px += 1
    return {"rb": rb_sum / px, "warm": warm / px, "luma": luma / px, "sampled": px}


def img_stats(path):
    """返回 {rb, warm, luma}；PNG 走纯 Python，其余走 ffmpeg。都读不出来返回 None。"""
    if not os.path.isfile(path):
        return None
    if os.path.splitext(path)[1].lower() == ".png":
        try:
            w, h, ch, ct, plte, buf = _png_pixels(path)
            if ct == 3:
                def get(x, y):
                    i = plte[buf[y * w + x] * 3:][:3]
                    return i[0], i[1], i[2]
            elif ch >= 3:
                def get(x, y):
                    o = (y * w + x) * ch
                    return buf[o], buf[o + 1], buf[o + 2]
            else:
                def get(x, y):
                    v = buf[y * w + x]
                    return v, v, v
            return _stats_from_rgb(get, w, h)
        except Exception:
            pass
    ff = ffmpeg_bin()
    if not ff:
        return None
    try:
        p = subprocess.run(
            [ff, "-v", "error", "-i", path, "-vf", "scale=320:180",
             "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            capture_output=True)
        raw = p.stdout
    except Exception:
        return None
    n = 320 * 180 * 3
    if len(raw) < n:
        return None
    raw = raw[:n]
    rb_sum = 0
    warm = 0
    luma = 0
    px = 320 * 180
    for i in range(0, n, 3):
        r = raw[i]
        g = raw[i + 1]
        b = raw[i + 2]
        d = r - b
        rb_sum += d
        if d > 25:
            warm += 1
        luma += (r * 299 + g * 587 + b * 114) // 1000
    return {"rb": rb_sum / px, "warm": warm / px, "luma": luma / px}


def cmd_keyframe(a):
    project = os.path.abspath(a.project)
    if not os.path.isdir(gdir(project)):
        print("× 还没建台账：先 gate.py init")
        return 2
    ff = ffmpeg_bin()
    rows = []
    degraded = False
    for ref in a.refs:
        p = ref if os.path.isabs(ref) else os.path.join(project, ref)
        if not os.path.isfile(p):
            print("× 找不到首帧：%s" % p)
            return 2
        s = img_stats(p)
        if s is None:
            degraded = True
            rows.append({"file": p, "sha256": sha256_file(p), "stats": None})
            print("! %s：没 ffmpeg 或解不出来，色温门降级为人工看" % os.path.basename(p))
            continue
        ok_c = s["rb"] >= COLOR_MIN_RB and s["warm"] >= COLOR_MIN_WARM
        rows.append({"file": p, "sha256": sha256_file(p), "stats": s, "color_pass": ok_c})
        print("%s %-34s R-B %+6.1f  暖 %4.1f%%  亮度 %5.1f  %s" % (
            "√" if ok_c else "×", os.path.basename(p), s["rb"], s["warm"] * 100, s["luma"],
            "色温门过" if ok_c else "色温门不过（灰/冷，重绘或先做 shot matching）"))

    # 相邻镜 R-B 差
    good = [r for r in rows if r.get("stats")]
    if len(good) >= 2:
        rbs = [r["stats"]["rb"] for r in good]
        delta = max(rbs) - min(rbs)
        print("  同批 R-B 极差 %.1f（门限 ≤%.0f）%s" % (
            delta, COLOR_MAX_DELTA, "" if delta <= COLOR_MAX_DELTA else "  × 冷暖不齐"))

    if a.sign:
        if degraded:
            print("× 有首帧算不出色温，不能签字（先装 ffmpeg 或设 WINLY_FFMPEG）")
            return 3
        if any(not r.get("color_pass") for r in rows):
            print("× 有色温不过的首帧，签字无效；先重绘")
            return 1
        if (a.structure or a.gaze or a.i2v) and not all(
                (a.structure == "ok", a.gaze == "ok", a.i2v == "ok")):
            print("× 结构门 / 视线门 / i2v 预检三项都要显式打 ok，缺一项不许签字")
            return 1
        for r in rows:
            rec = {"at": now(), "by": a.by or "用户", "file": r["file"],
                   "sha256": r["sha256"], "stats": r["stats"],
                   "structure": a.structure, "gaze": a.gaze, "i2v_ready": a.i2v,
                   "note": a.note or "", "signed": True}
            append_jsonl(fpath(project, "keyframe_ledger.jsonl"), rec)
        print("√ 已签 %d 张，可进批（sha256 锁定，图一改签字作废）" % len(rows))
        return 0

    print("\n  还要人看两件事（脚本判不了，别让脚本替你看）：")
    print("    结构门：人数对不对、手在不在肩上、道具整件在框里、脚着地、身高差")
    print("    视线门：瞳孔没看镜头（除非本镜标了 intentional）")
    print("  都过了再签：--sign --structure ok --gaze ok --i2v ok --by 用户")
    return 0 if not degraded else 3


# ---------------------------------------------------------------- batch
def cmd_batch(a):
    project = os.path.abspath(a.project)
    led = load_ledger(project)
    if not led:
        print("× 没有台账：先 gate.py init")
        return 2
    problems = []

    p4 = next((s for s in led["stages"] if s["stage"] == "P4"), None)
    if not p4 or p4["status"] != "approved":
        problems.append("P4 前端校验没过（%s）" % (p4["status"] if p4 else "缺"))

    signed = {}
    for rec in read_jsonl(fpath(project, "keyframe_ledger.jsonl")):
        if rec.get("signed"):
            signed[rec["sha256"]] = rec
    for ref in a.refs:
        p = ref if os.path.isabs(ref) else os.path.join(project, ref)
        if not os.path.isfile(p):
            problems.append("首帧不在盘上：%s" % ref)
            continue
        h = sha256_file(p)
        rec = signed.get(h)
        if not rec:
            problems.append("首帧没签字（或签完又被改过）：%s" % os.path.basename(p))
            continue
        if rec.get("structure") != "ok" or rec.get("gaze") != "ok" or rec.get("i2v_ready") != "ok":
            problems.append("首帧签字不完整：%s" % os.path.basename(p))

    wf = [h for h in read_jsonl(fpath(project, "workflow_ledger.jsonl"))
          if h.get("status") in ("verified", "conditional")]
    if not wf:
        problems.append("没有已验证 / 条件验证的工作流记录（先 workflow --status verified|conditional）")

    prof = read_json(fpath(project, "host_profile.json"))
    if not prof:
        problems.append("没跑过 probe（环境没自检）")
    elif not prof.get("gateway"):
        problems.append("网关离线")

    print("=" * 72)
    print("  批次放行  %s  （%d 张首帧）" % (a.batch or "-", len(a.refs)))
    print("=" * 72)
    checks = [
        ("P4 前端校验", "approved" if p4 and p4["status"] == "approved" else "没过"),
        ("首帧签字", "%d/%d" % (sum(1 for r in a.refs
                                  if os.path.isfile(r if os.path.isabs(r) else os.path.join(project, r))
                                  and sha256_file(r if os.path.isabs(r) else os.path.join(project, r)) in signed),
                              len(a.refs))),
        ("工作流锁定", "%d 条可用" % len(wf)),
        ("网关", ("在线" if prof and prof.get("gateway") else "离线")),
    ]
    for k, v in checks:
        print("  %-12s %s" % (k, v))
    if problems:
        print("\n  不放行：")
        for x in problems:
            print("    × %s" % x)
        return 1
    append_jsonl(fpath(project, "batch_ledger.jsonl"),
                 {"at": now(), "by": a.by or "-", "batch": a.batch,
                  "refs": [os.path.basename(r) for r in a.refs], "released": True})
    print("\n  放行。报三个数给用户再提交：段数 / 总时长 / 画幅 + 预计耗时。")
    return 0


# ---------------------------------------------------------------- motion
def cmd_motion(a):
    ff = ffmpeg_bin()
    if not ff:
        print("× 没有 ffmpeg：帧差判不了（退 3，不算绿）。设 WINLY_FFMPEG 或装 ffmpeg")
        return 3
    if not os.path.isfile(a.video):
        print("× 找不到视频：%s" % a.video)
        return 2
    W, H, FPS = 256, 144, a.fps
    try:
        p = subprocess.run(
            [ff, "-v", "error", "-i", a.video, "-t", str(a.max_sec),
             "-vf", "fps=%s,scale=%d:%d,format=gray" % (FPS, W, H),
             "-f", "rawvideo", "-"],
            capture_output=True)
        raw = p.stdout
    except Exception as e:
        print("× ffmpeg 抽帧失败：%s" % e)
        return 2
    n = W * H
    frames = [raw[i * n:(i + 1) * n] for i in range(len(raw) // n)]
    if len(frames) < 3:
        print("× 抽到的帧太少（%d），这个文件可能不是视频" % len(frames))
        return 2
    diffs = []
    for i in range(1, len(frames)):
        a0, b0 = frames[i - 1], frames[i]
        s = 0
        for x, y in zip(a0, b0):
            s += x - y if x > y else y - x
        diffs.append(s / n)
    med = statistics.median(diffs)
    print("  帧数 %d（%d×%d @%sfps，取前 %ss）" % (len(frames), W, H, FPS, a.max_sec))
    print("  帧差 中位数 %.2f  最小 %.2f  最大 %.2f" % (med, min(diffs), max(diffs)))
    dead = sum(1 for d in diffs if d < 1.0)
    print("  近似静止帧对 %d/%d" % (dead, len(diffs)))
    if med >= a.min:
        print("√ 真运动（中位数 ≥ %.1f）" % a.min)
        return 0
    if med < MOTION_FAIL:
        print("× 判废：中位数 < %.1f，这是站桩 / 慢镜 / 静图糊弄，换快切也救不了" % MOTION_FAIL)
        return 1
    print("! %.1f ≤ 中位数 < %.1f：动作偏弱，回看是不是一镜塞了两件事或机位太远" % (MOTION_FAIL, a.min))
    return 1


# ---------------------------------------------------------------- ratio
def cmd_ratio(a):
    project = os.path.abspath(a.project)
    if not os.path.isdir(gdir(project)):
        print("× 还没建台账：先 gate.py init")
        return 2
    final = a.final if os.path.isabs(a.final) else os.path.join(project, a.final)
    d = media_duration(final)
    if not d:
        print("× 读不到成片时长（ffprobe 缺或文件不对）：%s" % final)
        return 3
    segs_dir = a.segs if os.path.isabs(a.segs) else os.path.join(project, a.segs)
    if not os.path.isdir(segs_dir):
        print("× 分段目录不存在：%s" % segs_dir)
        return 2
    total, cnt = 0.0, 0
    for fn in sorted(os.listdir(segs_dir)):
        if not fn.lower().endswith((".mp4", ".mov", ".webm", ".mkv")):
            continue
        if a.pattern and a.pattern not in fn:
            continue
        t = media_duration(os.path.join(segs_dir, fn))
        if t:
            total += t
            cnt += 1
    if not cnt:
        print("× 分段目录里没有可读视频：%s" % segs_dir)
        return 2
    rec = {"at": now(), "final": final, "final_s": round(d, 3),
           "segs_dir": segs_dir, "seg_count": cnt, "generated_s": round(total, 3),
           "ratio": round(total / d, 3)}
    write_json(fpath(project, "ratio.json"), rec)
    append_jsonl(fpath(project, "ratio_ledger.jsonl"), rec)
    print("  成片      %.3f s" % d)
    print("  生成素材  %.3f s（%d 段）" % (total, cnt))
    print("  有效出片率 %.3f  → 每 1 秒成片用了 %.2f 秒素材" % (rec["ratio"], rec["ratio"]))
    if rec["ratio"] > 2.0:
        print("! 超过 2.0：返工浪费偏大，交付时把被替代的秒数写进后期清单")
    return 0


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Winly Drama 门禁台")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("init", help="建台账")
    p.add_argument("--project", required=True)
    p.add_argument("--mode", default="supervised", choices=["supervised", "unattended"])
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_init)

    p = sub.add_parser("probe", help="环境自检")
    p.add_argument("--project", required=True)
    p.add_argument("--config", default="")
    p.add_argument("--host", default="")
    p.set_defaults(fn=cmd_probe)

    p = sub.add_parser("stage", help="改阶段状态")
    p.add_argument("--project", required=True)
    p.add_argument("stage")
    p.add_argument("status")
    p.add_argument("--by", default="")
    p.add_argument("--artifact", action="append", default=[])
    p.add_argument("--skip-reason", dest="skip_reason", default="")
    p.add_argument("--note", default="")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_stage)

    p = sub.add_parser("status", help="位置对账")
    p.add_argument("--project", required=True)
    p.set_defaults(fn=cmd_status)

    p = sub.add_parser("workflow", help="锁工作流")
    p.add_argument("--project", required=True)
    p.add_argument("--config", default="")
    p.add_argument("--file", default="")
    p.add_argument("--name", default="")
    p.add_argument("--backend", default="")
    p.add_argument("--status", default="conditional",
                   choices=["verified", "conditional", "experimental", "rejected", "unsubmittable"])
    p.add_argument("--fits", default="")
    p.add_argument("--not-fits", dest="not_fits", default="")
    p.add_argument("--accept", action="store_true", help="确认图是有意改的")
    p.add_argument("--accept-from", dest="accept_from", default="")
    p.add_argument("--by", default="")
    p.add_argument("--note", default="")
    p.set_defaults(fn=cmd_workflow)

    p = sub.add_parser("keyframe", help="首帧三门槛")
    p.add_argument("--project", required=True)
    p.add_argument("refs", nargs="+")
    p.add_argument("--sign", action="store_true")
    p.add_argument("--structure", default="", choices=["", "ok", "no"])
    p.add_argument("--gaze", default="", choices=["", "ok", "no"])
    p.add_argument("--i2v", default="", choices=["", "ok", "no"])
    p.add_argument("--by", default="")
    p.add_argument("--note", default="")
    p.set_defaults(fn=cmd_keyframe)

    p = sub.add_parser("batch", help="批次放行")
    p.add_argument("--project", required=True)
    p.add_argument("--batch", default="")
    p.add_argument("--refs", nargs="+", required=True)
    p.add_argument("--by", default="")
    p.set_defaults(fn=cmd_batch)

    p = sub.add_parser("motion", help="真运动判定")
    p.add_argument("video")
    p.add_argument("--min", type=float, default=MOTION_PASS)
    p.add_argument("--fps", type=float, default=6.0)
    p.add_argument("--max-sec", dest="max_sec", type=float, default=30.0)
    p.set_defaults(fn=cmd_motion)

    p = sub.add_parser("ratio", help="有效出片率")
    p.add_argument("--project", required=True)
    p.add_argument("--final", required=True)
    p.add_argument("--segs", required=True)
    p.add_argument("--pattern", default="seg")
    p.set_defaults(fn=cmd_ratio)

    a = ap.parse_args()
    if not getattr(a, "fn", None):
        ap.print_help()
        return 2
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
