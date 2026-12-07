---
name: winly-drama
description: |
  Winly Drama（WINLY）· 本地 MiniMax H3 出片生产线 V1.2.0。通用出片机，任何作品都能用。
  一个入口走完：备资产图 → 写分镜 → 组装官方 Ref2VA 六段式 → 两道校验 → 锁定工作流提交 → 出片质检。
  用于：Winly Drama / 出片 / 跑片 / 出低精度样片 / 写分镜 / 改分镜 / 重写分镜 /
  这一章分镜 / 分镜校验 / 分镜太乱 / 角色漂 / 人物漂 / 对白被吞 / 声音偏弱 /
  一个镜头里多出一个人 / 资产图 / 人物卡 / 场景卡 / 缺图补图 / 生成角色图 / 生成场景图 /
  新作品出片 / 换一部戏做片 / 对账 / storyboard / shot list。
  不用于：纯写小说正文（novel-core）、只写剧本不拍（novel-script）、
  云端 Seedance 投喂（short-drama-director）、不绑 H3 的通用分镜（novel-storyboard）。
version: 1.2.1
agent_created: true
---

# Winly Drama · H3 出片生产线

**一句话**：这是一台出片机器，作品是塞进去的料。工具装在 skill 里，作品目录随便放，用 `--project` 指过去。

**一个判断**：只要挂了参考图，官方就走 **Ref2VA 六段式**，不是三字段。
格式错了，后面再怎么改措辞都是白改——这是历史上六代返工的病根。

---

## 一、两层结构（先分清这个）

```
skill（这套工具，装一次永久用）          作品（每次出片换一个，随便放哪）
winly-drama\                            <作品根>\
├─ SKILL.md                             ├─ 剧本\           分镜 v3 json
├─ scripts\                             ├─ 资产卡\_refs\   喂 H3 的裁切图
│   ├─ run_ep.py      ← 唯一出片通道      ├─ _台账\runs\     提交存档
│   ├─ mk_prompt.py   ← 六段式组装        └─ 成片\           混音后的成片
│   ├─ h3qc.py        ← 质检
│   └─ validate_storyboard.py
├─ templates\         ← 照着抄的模板
└─ references\        ← 约束条例全文
```

**工具不知道任何作品的存在。** 作品根由 `--project` 传，或在配置里写 `project_root`。
作品目录结构不合这套约定时，在配置里用 `refs_dir` / `storyboard_dir` / `ledger_dir` 改。

---

## 二、新作品四步上手

**第 0 步** 备资产图。没有人物卡、场景卡就先跑图——**这一步不许拿别的模型凑**，
生成和出片必须同属 H3 体系，脸才对得上。做法见第十三节。

**第 1 步** 建目录（名字随意，下面只是推荐）

```
<作品根>\
├─ 剧本\
├─ 资产卡\_refs\
├─ _台账\runs\
└─ 成片\
```

**第 2 步** 抄两份模板

```powershell
$T = "C:\Users\nhwin\AppData\Local\Doubao\User Data\Default\.doubao\agent_mode\workspace\.user_skills\winly-drama\templates"
Copy-Item "$T\config.example.json"           "<作品根>\剧本\EP01-P1-配置.json"
Copy-Item "$T\storyboard-v3.example.json"    "<作品根>\剧本\EP01-P1-场景-v3.json"
```

**第 3 步** 改配置里的这五项，其余先别动

| 字段 | 改成 |
|---|---|
| `storyboard` | 你的分镜文件相对路径 |
| `refs` | 你的参考图（`file` 文件名、`as` 换新名、`label` 标签） |
| `storyboard` / `run_name` / `prefix` | 按集数场景命名 |
| `project_root` | 留空，走命令行 `--project` 即可 |
| `workflow.md5` | 第一次跑会报不符，确认是自己的图后 `--accept-fingerprint` |

**skill 的真实路径**（本机）：

```
C:\Users\nhwin\AppData\Local\Doubao\User Data\Default\.doubao\agent_mode\workspace\.user_skills\winly-drama
```

---

## 三、四条命令

以下 `$S` 指 skill 根、`$P` 指作品根、`$PY` 指 ComfyUI 的 python。

| 命令 | 用途 |
|---|---|
| `& $PY "$S\scripts\gen_asset.py" --project $P [--spec 清单] [--dry-run] [--only C01,S01]` | 用 MiniMax H3 生图模型出资产图 |
| `& $PY "$S\scripts\mk_prompt.py" <分镜json>` | 组装六段式 + 官方校验（`E_*` 必须清零） |
| `& $PY "$S\scripts\validate_storyboard.py" <分镜json>` | 物理与内容禁令 |
| `& $PY "$S\scripts\run_ep.py" --config <配置> --project $P --dry-run` | 三道锁 + 组装 + 双校验，**不提交** |
| `& $PY "$S\scripts\run_ep.py" --config <配置> --project $P` | 正式出片（内部已含上面三步 + 自动质检） |

**`run_ep.py` 是唯一出片通道。禁止自己写 curl、禁止自己搭图、禁止读别的 workflow。**

`--project` 可以省略，省略时依次看：配置 `project_root` → 环境变量 `WINLY_PROJECT` → 脚本上一级。

---

## 四、分镜 v3 格式

```json
{
  "project": "EP01-P1", "scene": "场景名", "fps": 24,
  "style": "The target video uses a realistic Chinese drama style with natural skin texture and soft daylight from a tall window.",
  "subjects": [
    {"tag":1,"type":"Subject","name":"Lin Zeye","sid":"S1","pics":[1],
     "desc":"a man in his early forties with short black hair and a dark grey jacket.",
     "retention":"his face shape, short black hair and the dark grey jacket are retained."}
  ],
  "summary": "[reference generation] The target video shows ...",
  "soundscape": "A low room hum and the tick of a wall clock continue through the scene.",
  "music": "N/A",
  "shots": [
    {"id":1,"seconds":7.292,"appears":[1,2,3],
     "desc":"<Subject 1> (S1) sits on a wooden stool ... <d>[Chinese] 台词。</d> He closes his lips ..."}
  ]
}
```

- `seconds` 必须落在 17k+5 帧网格：5.167 / 5.875 / 6.583 / 7.292 / 8.0 / 8.71 / 9.42 / 10.125 …
- **单段 ≤ 10 秒**。10.8 秒段长模型撑不住，会把后面的 cut 吞成定格。
- `pics` 是参考图槽号（1–5），决定 `<Picture k>` 编号，必须与挂图顺序一致
- `appears` 写本段出场的主体 tag。**执行器按它决定本段挂哪几张图**，不在场的人不给图
- 完整含注释版：`templates\storyboard-v3.example.json`

---

## 五、六段式正文怎么落笔

| 要素 | 写 | 不写 |
|---|---|---|
| 人物 | `<Subject 1> (S1)` 跨段同一编号 | `the teacher`、裸 `he`、`a student`（不定指会造新人） |
| 台词 | `<d>[Chinese] 原文逐字</d>`，说完接 `He closes his lips` | 中文双引号（会被烧成字幕） |
| 朝向 | **固定物锚**：面对门口 / 背对窗 / 身体朝她转了半圈 | `at the left of frame`、`画面右侧` |
| 景别 | **裁切线**：头顶到腰际之间切断 | `中景`、`特写`、`50mm`、`shallow depth of field` |
| 运镜 | `Push In` / `Pan Left` / `Static Shot` / `Arc Shot` + 幅度 + 速度 | 焦段、机位高度当运镜 |
| 切镜 | `[Shot 2] At 00:03.500, the shot cuts to` | `At about 1 second`、给 `[Shot 1]` 加时间 |
| 声音 | 1–4 句具体声源 | `Room tone.` 一句话交差 |
| 配乐 | 配器+速度+力度，或 `N/A` | tense / sad / 紧张 / 悲伤 |
| 长度 | 7.29 秒段 **146–510 词** | 低于下限（模型会自己填内容补空） |

**一段一个主要动作。** 写第二个动作等于两个都不做。

---

## 六、三大红线

1. **禁画面左右**——只许绝对方位与固定物锚。这是站位漂移的根因
2. **禁景别词与焦段**——模型不认，它只认身体裁切线
3. **禁裸否定句**——`nobody else`、`does not appear`、`without anyone` 全部反向凑数

控人数不要靠喊数量。靠两件事：**只描述在场主体的动作**，以及**不给不在场的人挂参考图**。
确需提一句人数时，用一次性的正向陈述并放在段末，出片后必须核对人数。

---

## 七、出片闸门（不许跳过）

提交前必须报出这三个数，等确认再跑：

```
段数 / 总时长 / 画幅    +   预计耗时
```

只许出 **Draft 736×416**。要 720P 或 1080P，先跑 Draft 验完再说。

---

## 八、双引擎 A / B

配置里 `"engine"` 一个字段切换，代码与三道锁完全共用：

| | A | B（默认） |
|---|---|---|
| 采样器 | `H3ContinuumSamplerV39` | `H3SeamlessChainSampler` |
| 段缝 | 上段末帧**图像**喂下段首帧（重画） | 上段尾帧 **latent** 直切 |
| 叠影风险 | 有（重画产生 morph） | 低 |
| 依赖 | 312 节点（31 widget 锁死） | 无需 312 |

B 出问题就改 `"engine": "A"`，零成本回滚。详见 `references\B路改造与回滚说明.md`。

**B 路三个特殊点**：节点输入名是中文；每段只挂 `appears` 里的人；没有 SaveVideo，「自动成片」自己落盘。

---

## 九、三道锁

| 锁 | 查什么 | 不过怎么办 |
|---|---|---|
| 锁一 | 工作流 MD5 与配置一致 | 默认中止 / `--unlock-once` / `--accept-fingerprint` |
| 锁二 | 契约节点在，312 正好 31 个 widget | 换 B 引擎（不依赖 312）或查插件是否被升级 |
| 锁三 | 所有 `class_type` 已注册 | B 引擎缺 `H3SeamlessChainSampler` = 没重启 ComfyUI |

锁二严格的原因：31 个 widget 位次决定参数填哪个格子，多一位就整体错位且不报错。

---

## 十、出片后对账（不做等于没交付）

`run_ep.py` 自动跑 `h3qc.py`：

```
每段帧数 17k+5   分辨率 32 倍数   响度 −14±1 LUFS
真峰 ≤ −1 dBTP   接缝无叠影（清晰度 ≥ 邻帧 65%）
```

再人工过四件事：**台词、身份、人数、手与道具结构**。

响度 `loudnorm=I=-14:TP=-1:LRA=11`，单遍会超峰，**必须两遍**（第二遍 `linear=true`，必要时补 `alimiter=limit=0.891`）。

---

## 十一、分工边界

写小说正文 → `novel-core`；只写剧本 → `novel-script`；人物场景卡 → `novel-characters` / `novel-art`；
成片连戏审查 → `short-drama-review`；云端 Seedance 投喂 → `short-drama-director`（字段不同，**不要混用**）。

---

## 十二、实战教训（换集前先读）

| 症状 | 真实原因 | 处理 |
|---|---|---|
| 模型自己加台词、加人 | 六段式字数低于下限 | 补到 146 词以上，长复合句少句号 |
| 一个镜头里两个人 | 不定指 `a student` / 全局挂人像 / 数量锁 | 只用 `<Subject N>`；按 `appears` 分段挂图 |
| 人脸漂移 | `<Subject N>` 编号跨段变了，或 `retention` 没写具体特征 | 全链同一编号，retention 写脸型发型衣服 |
| 段缝叠影 | 末帧图像重画 | 换 B 引擎 |
| 对白被吞 | 台词粘成串、单段超 3 句、称呼词跑音 | 单段 ≤3 句，短句 ≤7 字，改实词占字数 |
| 声音偏小 | 单遍 loudnorm 未达标 | 两遍，第二遍 `linear=true` |
| 道具结构错 | 没写死结构 | 正文写明构件数量，如"两侧各三钮、共六钮" |
| 提交报节点未注册 | ComfyUI 没重启 | 重启后等 60 秒再查 `/object_info` |
| 找不到成片 | B 节点无 SaveVideo | 扫 `ComfyUI\output` 下新 mp4，或看节点报告 |
| 脸和片子对不上 | 资产图用了别的模型生成 | 用 `gen_asset.py`，同一套 H3 权重 |

---

## 十三、资产图生成（没有图先跑这里）

**为什么必须用这个**：出片用的是 H3 权重，资产图也用 H3 生图权重，
同一个体系里生成的脸才稳。换别的模型出卡，等于拿两张不同来源的脸去对齐。

### 模型链路（已核实）

| 环节 | 文件 | 位置 |
|---|---|---|
| UNet | `minimax\minimax_h3_image_pruned-Q8_0.gguf`（19.97 GB） | `models\diffusion_models\` |
| 文本编码器 | `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors`（14.61 GB） | `models\text_encoders\` |
| VAE | `minimax_h3_image_vae_fp16.safetensors`（1.09 GB） | `models\vae\` |

采样：`euler` + `simple`，6 步，CFG 1.0，denoise 1.0。出 2048² 约 20 秒/张。

### 用法

```powershell
$S  = 'C:\Users\nhwin\AppData\Local\Doubao\User Data\Default\.doubao\agent_mode\workspace\.user_skills\winly-drama'
$P  = '<作品根>'

# 先空跑，只做环境检查和计划清单
& $PY "$S\scripts\gen_asset.py" --project $P --dry-run

# 正式生成
& $PY "$S\scripts\gen_asset.py" --project $P

# 只补某几张
& $PY "$S\scripts\gen_asset.py" --project $P --only C01,S01
```

清单默认读 `<作品根>\剧本\assets.json`，抄 `templates\assets.example.json` 改。

### 清单长什么样

```json
{
  "out_dir": "资产卡\\_refs",
  "defaults": { "w": 2048, "h": 2048, "steps": 6, "cfg": 1.0, "seed": 44 },
  "assets": [
    {"key": "C01", "kind": "char",  "file": "C01-主角-H3.png",   "prompt": "Create a character reference sheet of ..."},
    {"key": "S01", "kind": "scene", "file": "S01-琴行-H3.png", "w": 2048, "h": 1152, "prompt": "Empty scene plate, no people. ..."}
  ]
}
```

`kind` 只是给人看的分类，不影响生成；尺寸靠 `w`/`h` 覆盖。

### 三种卡怎么写

| 类型 | 尺寸 | 写法要点 |
|---|---|---|
| 角色全身卡 | 2048² | 左全身正面 / 中侧身 / 右三个头视图（正、四分之三、后脑），**每张视图服装一致**，纯浅灰背景 |
| 半角色卡（不露脸角色） | 2048² | 分三格：背影肩线 / 双手特写 / 鞋子，任何一格都不出现正脸 |
| 场景空镜 | 2048×1152 | 开头写 `Empty scene plate, no people`，结尾写 `no people, no text, no watermark` |

### 生成后的两件事

1. **看图挑**：一次通常出得来，不对就换 seed 重抽；废片直接删，不用问
2. **进配置**：把文件放进 `<作品根>\资产卡\_refs\`（或清单的 `out_dir`），
   然后在出片配置的 `refs` 里登记，`as` 字段**每次换新文件名**，否则会命中缓存读旧图

### 顺序提醒

资产图 → 分镜里 `subjects[].pics` 对齐槽号 → 出片配置 `refs` 对齐槽号 → 空跑。
这三处的槽号必须一致，错一个就是把人脸接到场景上。

## 十四、版本与同步（改完必须做，不许跳过）

**规矩一：改就升版本。** frontmatter 的 `version` 必须递增，不许原地改。补一句话、修一个错字都算。

| 改动性质 | 怎么升 | 例子 |
|---|---|---|
| 补内容、修 bug、加脚本 | 第三位 +1 | 1.2.0 → 1.2.1 |
| 换引擎、加新流程、改结构 | 第二位 +1 | 1.2.1 → 1.3.0 |
| 推倒重写、不兼容 | 第一位 +1 | 1.3.0 → 2.0.0 |

**规矩二：改就推仓库。** 本机 skill 目录已经是 git 仓库，remote 指向 GitHub。

```powershell
$S = "C:\Users\nhwin\AppData\Local\Doubao\User Data\Default\.doubao\agent_mode\workspace\.user_skills\winly-drama"
git -C $S status            # 先看改了什么
git -C $S add -A
git -C $S commit -m "chore: v1.2.1 补充版本与同步规则"
git -C $S push
```

仓库：`https://github.com/nhwinlin/winly-drama-skill`（public，main 分支）

**规矩三：推完核对远端。** commit 成功不等于推上去了，看一眼 raw。

```powershell
(Invoke-WebRequest "https://raw.githubusercontent.com/nhwinlin/winly-drama-skill/main/SKILL.md" -UseBasicParsing).Content -split "`n" | Select-String "^version:"
```

**不推会怎样。** 本机改了、仓库没改，换台机器拉下来的就是旧版；下次对着旧版改，等于把这轮的修复重新丢掉一次。

**别推的东西**：`__pycache__`、`*.pyc`、任何作品产出（成片、资产卡、台账）都不属于这个仓库，已在 `.gitignore` 里挡住。仓库里只有工具和规范，不含任何一部戏的素材。
