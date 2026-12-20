---
name: winly-drama
description: |
  Winly Drama（WINLY）· 小说到成片的一条龙生产线 V2.10.8。本地 MiniMax H3 出片。
  丢小说或剧本进去，一路走完：立项锁 → 写剧本 → 备资产图（场景四查 + 道具卡）→ 拆分镜（直出 v3 JSON）→
  前端机检 → 首帧定版（gate 门禁）→ 提交 ComfyUI 出片 → 后端抽帧质检。
  用于：Winly Drama / 出片 / 跑片 / 一条龙 / 丢小说进去 / 拆分镜 / 写剧本 / 改编成片 /
  门禁 / 台账 / 对账 / 进度到哪了 / 首帧签字 / 首帧三门槛 / 色温门 / 批次放行 / 有效出片率 /
  环境自检 / 工作流锁 / 指纹变了 / 帧差 / 站桩判定 / 交付清单 / 降级项 /
  低精度样片 / 分镜校验 / 场景校验 / 场景不对 / 内景出成街景 / 琴房里出现卷闸 / 招牌乱码 /
  重跑 / 假重跑 / 复用旧分段 / 提示词里没有房间 / 存档目录 /
  道具没立卡 / 琴身不见了 / 只剩琴头 / 多出一只手 / 六指 / 多几条手臂 / 景别 / size / 语义核对 /
  角色漂 / 人物漂 / 对白被吞 / 一个镜头里多出一个人 /
  道具一致性 / 道具漂 / 手里东西换手 / 段间站位漂 / 反打盲区 / 那把吉他变了 / 物件变样 /
  剧本检查 / 剧本自相矛盾 / 台词串段 / 标称句数不对 / 画面左右 / 剧本↔分镜对不上 /
  学生消失 / 手印贴错人 / 特写装不下两个人 /
  穿模 / 手穿进琴身 / 琴穿进人 / 手消失 / 指头合不拢 / 琴颈弦断 / 接触句 / 人和东西粘在一起 /
  参考图带手 / 道具图里有一只手 / 六指 / 多几根手指 / 手和琴黏住 /
  景别变化 / 段内推近 / 画框裁到哪 / 切镜裸代词 / 光照冲突 / 画面里出现招牌文字 /
  资产图 / 人物卡 / 场景卡 / 道具卡 / 缺图补图 / 新作品出片 / 换一部戏做片 / 对账 / storyboard /
  链式引导 / 场景切不过去 / 单人镜里冒出两个人 / 首帧驱动 / 批次切分 / 科普分期片 / 抽帧自查 / 首帧重出 / 无主之手 / 主体替换。
  不用于：纯写小说正文（novel-core）、云端 Seedance 投喂（short-drama-director，本版只把它当规则库）。
version: 2.10.8
agent_created: true
---

# Winly Drama · 小说到成片

**一句话**：丢进来的是小说或剧本，走出去的是片子。中间八个阶段，每个阶段都有一道过不去就不许往下走的门。

**一个判断**：只要挂了参考图，官方就走 **Ref2VA 六段式**，不是三字段。格式错了，后面再怎么改措辞都是白改——这是历史上六代返工的病根。

**一个结构**：分镜的唯一真相是 v3 JSON。人读的分镜稿由 `render_md.py` 从 JSON 生成，不是手写。手写稿和 JSON 一旦分家，校验过的就不是出片的那个东西。

**一个账本**：进度、环境、工作流、首帧签字、放行、出片率全部落在 `<作品>\_台账\gate\`。换会话、换机器、隔天回来，先 `gate.py status` 对账——不靠对话记忆，也不靠"我记得跑到哪儿了"。

---

## 一、八阶段总览

```
P0 立项锁 → P1 剧本 → P2 资产 → P3 分镜 → P4 前端校验 → K1 首帧定版 → P5 出片 → P6 后端质检
   锁         体检       出卡      出 JSON      机检清零        逐帧签字         提交        抽帧验片
```

**K1 是 V2.10.0 新加的一道门**（出处 OneTake v2.27.0，见第十八节）：首帧是成片的天花板，模型忠实继承首帧的光色、构图、姿态、视线，首帧错一个字都补不回来。所以它单独成阶段、单独签字，没签不许进批。

| 阶段 | 进去什么 | 出来什么 | 过不去的门 |
|---|---|---|---|
| **P0** 立项锁 | 用户的需求 | 锁台账（素材来源/画幅/段缝/画风） | 四项未锁 = 不开始 |
| **P1** 剧本 | 小说原文 / 已有剧本 | 分集分场剧本 md | 台词体检不过 = 不进 P3 |
| **P2** 资产 | 剧本里的人物 / 场景 / 关键道具 | `资产卡\_refs\` 下的图 | **场景四查不过 = 不进 P5**；**道具缺 state 或带人手 = 不进 P5**；主角卡缺失 = 不进 P5（图没好照样能先写 P3，见下） |
| **P3** 分镜 | 剧本 + 资产卡 | `storyboard-v3.json` | 帧数不在网格 = 不改；**多段缺 blocking / 段 2 起缺 handoff = 不改** |
| **P4** 前端校验 | v3 JSON + 配置 | 校验报告（`E_*` 清零） | 有 E 级 = 不提交 |
| **K1** 首帧定版 | 定版首帧 PNG | `keyframe_ledger.jsonl` 里的签字 | **色温门不过 = 重绘**；结构/视线/i2v 三项没签 = 不许签；签完图又改了 = 签字作废 |
| **P5** 出片 | 配置 + 图 | `成片\*.mp4` | 三道锁不过 = 不跑；**本批首帧没签 = 不跑**（`gate.py batch` 拦） |
| **P6** 后端质检 | 成片 | 质检报告 + 人工四看 | 叠影/响度不达标 = 回 P3 改；帧差 <3.0 = 回 P5 重跑 |

**P2 与 P3 可以并行**：分镜不依赖图出完，只依赖槽号约定。图没好也能先把 JSON 写完。

### 每个阶段要弹什么（规范见第十四节）

| 阶段 | 弹窗批次 | 问什么 |
|---|---|---|
| P0 | 批次 1（4 题） | 素材来源 / 画幅 / 段缝 / 画风 |
| P1 前 | 批次 2（2–3 题） | 原著保留度 / 台词口语化 / 分集切法 |
| P3 前 | 批次 3（2–3 题） | 切段粒度 / 台词超限怎么办 / 字数不足怎么办 |
| P5 前 | 批次 4（1–2 题） | 三个数确认 + 有警告时怎么处理 |

**一个阶段最多弹一次。** 要问的攒到批次里一次问完，不许一问一停。

---

## 二、P0 立项锁（不锁完不许动笔）

四道锁，逐项问，不许代填。**一次弹完，批次 1（规范见第十四节）。**

| 锁 | 选项 | 未指定 |
|---|---|---|
| **素材来源** | ① 原创 ② 改编（有原著）③ 对标爆款 ④ 热点速成 | 停下问 |
| **画幅** | 16:9 横屏 / 9:16 竖屏 / 21:9 宽幕 | 停下问 |
| **段缝** | ① 末帧承接 ② 换机位硬切 ③ 空镜过渡 ④ 技巧转场 | 多段任务必问 |
| **画风** | **3D 国漫（仿三维国风动画，默认）** / 写实 / 2.5D | 停下问；**赛璐璐·二维国漫已弃用，不许再选** |

### 画风锁：3D 国漫这一套（V2.7.0 · 赛璐璐已弃用）

**默认画风 = 3D 国漫（仿三维国风动画）**，参照《万妖图录》那类当红三维国漫的质感：整体是三维实体、有体积与厚度，不是画出来的。

资产图与分镜提示词里必须落这几句（`gen_asset.py` 已把 `style: 3d_guoman` 的尾句自动接在每条 prompt 后面，分镜正文自己也要按这个口径写）：

- `fully three-dimensional volume`：三维实体、有厚度、有转折
- `physically based materials` / `subsurface-scattering skin with fine pores`：皮肤次表面散射、有毛孔、有轻微瑕疵，不是平涂
- `fabric with visible weave and thread` / `hair as thin three-dimensional strands`：布料有织纹、头发是一根根三维发丝，不是色块
- `cinematic depth of field` / `volumetric light` / `soft global illumination and real contact shadows`：电影级景深、体积光、接触阴影，人和物真的踩在地上、坐在椅上
- 明确写反向约束句：`not a drawing, no cel shading, no ink outline, no flat colour blocks`

**禁用词**（写了就回到二维）：`cel shading`、`cel-shaded`、`anime`、`manga`、`line art`、`ink outline`、`flat colour`、`poster colour`、`screentone`、`chibi`。

**为什么不能靠 negative 字段**：H3 生图的负向分支被 `ConditioningZeroOut` 清零，`negative` 写了等于没写。画风只能靠正向尾句钉住——旧版 `DEFAULT_NEG` 里那串 `cartoon, anime, cgi, 3d render` 已经把片子钉在二维，这是 EP01 出成赛璐璐的直接原因（V2.7.0 已删掉 `3d render`、按画风分档）。

**模型不用问**——本 skill 只有 MiniMax H3 一条路，这是设备决定的，不是偏好。

**多段判定**：成片时长 ÷ 单段上限（本机实测 **单段 ≤10 秒**，写 10.8 秒会被吞 cut）> 1，即多段任务。

锁的结果写成台账，放在作品根 `_台账\立项锁.md`，每项一行：

```
[LOCK] name=画幅 | value=9:16 | src=user | ev=用户原话"竖屏" | ts=2026-12-07
```

`src` 只许写 `user`。写 `default`、`agent`、`infer` 都算代填。

---

## 三、P1 剧本

**读规则**（在 `short-drama-director` 下，见第四节）：

```
sd-script-engine/SKILL.md
sd-script-engine/references/six-stage-pipeline.md
sd-script-engine/references/dialogue-naturalization.md
references/dialogue-doctor-7d.md
```

**产出**：`<作品根>\剧本\EP01.md`，分场写。

**H3 特有的三条改法**（云端规则要落地成 H3 能拍的东西）：

1. **一场戏 ≤ 10 秒的整数倍**。剧本按场写，但分镜按段切，场太长就在剧本里先标出切点。
2. **每句台词标说话人 + 语气**。裸对话在六段式里会被模型认成旁白或换人。
3. **写完先过台词体检**——单段不超过 3 句、短句不超过 7 字、称呼词不跑音。这三条是"对白被吞"的唯一成因。

**门的判据**：剧本里每一场都能回答"这场戏是给谁看的、情绪的起和落在哪"。答不出来 = 回去改，别往分镜走。

---

## 四、规则库依赖（本 skill 不复制方法论）

剧本、分镜、调度、表演这些方法论不在本 skill 里，在 **`short-drama-director`** 里。本 skill 只负责把它翻译成 H3 能执行的东西。

**基础路径**（`$env:LOCALAPPDATA` 展开后即为下面这串，换机器只换用户名）：

```
$env:LOCALAPPDATA\Doubao\User Data\Default\.doubao\agent_mode\workspace\.user_skills\short-drama-director
```

| 阶段 | 必读 | 拿来干什么 |
|---|---|---|
| P1 剧本 | `sd-script-engine/SKILL.md` + `six-stage-pipeline.md` + `dialogue-naturalization.md` + `dialogue-doctor-7d.md` | 六阶段编剧链、台词拟人化、台词七维 |
| P2 资产 | `sd-asset-engine/references/character-portrait-templates.md` + `scene-grid-template.md` | 立绘版面、场景五视图 |
| P3 分镜 | `sd-storyboard-engine/SKILL.md` + `short-drama-camera-system.md` + `blocking-direction.md` + `wenxi-wuxi-storyboard-logic.md` + `acting-direction.md` | 机位体系、调度、分镜逻辑、表演层 |
| P6 质检 | `sd-qc-engine/SKILL.md` + `machine-check-manual.md` | 判据标准 |

**只读，不改，不抄。** 抄一份进来就成了两套口径，改一处忘一处，最后谁也不知道该信哪份。

**路径不在时**（换了机器、别人拿走这个 skill）：降级用本 skill 内置的 `references\H3分镜与提示词约束条例-v2.md`、`-v2.1-Ref2VA六段式补充.md` 与 `-v2.2-接触与几何.md`。这三份是 H3 专属的硬约束，即使没有方法论库也能出片，只是分镜会平。

**提示词机制库（可选，V2.6.9 新增）**：`~/.doubao/agent_mode/workspace/.skill-libraries/t8-h3-prompt-library/`，282 个 H3/Seedance 可复用创意机制，`INDEX.md` 可按机制名检索。分镜卡壳、需要某种"手/道具/接触"的具体打法时去查，查到的是手法不是文案，别整段搬。接触类五个：`empty-hand-functional-object-materialization-payoff`、`hand-bounded-local-medium-window`、`reciprocal-touch-state-confirmation`、`owner-tool-detail-to-action`、`contact-proof-to-substrate-breach`。

**官方 H3 提示词原文**：`references/official/base-en.txt`、`ref-en.txt`（MiniMax 官方仓库 `h3-prompt-writing`；本地安装版在 `~/.doubao/agent_mode/workspace/.user_skills/h3-prompt-writing/`）。本 skill 的 v2.1/v2.2 条例是中文摘要加落地细则，口径有争议时以原文为准。

**`short-drama-director` 的新定位**：规则库，不再是入口。它的锁体系是给云端 Seedance 设计的（七段式、M0/M1/M2 不出图、件数上限 3），和本 skill 的"自己出图自己出片"是两套契约。**不要把两边的交付规则混着用。**

---

## 五、P2 资产图

**为什么必须用 H3 生图模型**：出片用的是 H3 权重，资产图也用 H3 生图权重，同一个体系里生成的脸才稳。换别的模型出卡，等于拿两张不同来源的脸去对齐。

### 模型链路（已核实）

| 环节 | 文件 | 位置 |
|---|---|---|
| UNet | `minimax\minimax_h3_image_pruned-Q8_0.gguf`（19.97 GB） | `models\diffusion_models\` |
| 文本编码器 | `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors`（14.61 GB） | `models\text_encoders\` |
| VAE | `minimax_h3_image_vae_fp16.safetensors`（1.09 GB） | `models\vae\` |

采样 `euler` + `simple`，6 步，CFG 1.0。2048² 约 20 秒/张。**单实例、双卡分摊、串行排队**——UNet 在 cuda:0、编码器在 cuda:1，两张卡加起来已用 36 GB / 48 GB，开第二个实例必爆。

### 用法

```powershell
& $PY "$S\scripts\gen_asset.py" --project $P --dry-run          # 环境 + 计划
& $PY "$S\scripts\gen_asset.py" --project $P                    # 全部出
& $PY "$S\scripts\gen_asset.py" --project $P --only C01,S01     # 补指定几张
```

清单读 `<作品根>\剧本\assets.json`，抄 `templates\assets.example.json`。

```json
{
  "out_dir": "资产卡\\_refs",
  "defaults": { "w": 2048, "h": 2048, "steps": 6, "cfg": 1.0, "seed": 44 },
  "assets": [
    {"key": "C01", "kind": "char",  "file": "C01-主角-H3.png", "prompt": "Create a character reference sheet of ..."},
    {"key": "S01", "kind": "scene", "file": "S01-琴行-H3.png", "w": 2048, "h": 1152,
     "place": "a small guitar teaching room inside a neighbourhood music school, interior only",
     "view": "interior",
     "must_have": ["wooden stool", "music stand", "tall window", "children's poster"],
     "must_not_have": ["roller shutter", "shop sign", "lettering", "street", "corridor"],
     "prompt": "Empty scene plate, no people. Interior of a small guitar teaching room ..."}
  ]
}
```

### 场景卡四查（V2.2.0 新增 · 不许跳）

**为什么加这道门**：分镜 `desc` 可以写得再内景，参考图是街景，模型就服从参考图。资产层错了，后面所有门都拦不住。实测反例见第十一节"琴房里的卷闸"。

`kind=scene` 必须写全四件。少任何一件，`check_scene.py` 直接报 E：

| 查什么 | 字段 | 不写的后果 |
|---|---|---|
| 这是个什么地方 | `place` | 说不清空间性质，只能靠提示词自由发挥 |
| 从哪看 | `view`（interior / exterior / aerial） | 内外景错位，最容易出街景 |
| 必须有 | `must_have` | 场景变成背景板，道具全靠模型想象 |
| **必须没有** | `must_not_have` | **没有这一项就等于不设防**——这是卷闸那次的直接成因 |

`must_not_have` 是这个空间的免疫清单，按"上一场有什么、街景店面有什么"往下排：`roller shutter` / `shutter` / `shop sign` / `signboard` / `lettering` / `street` / `corridor` / `glass shopfront door` / `parked car` / `retail shelf` / `cashier counter`……

**这些词一旦出现在正向提示词里，写得再小心也算点菜。** 想删就删，不要写 `no shutter` ——见下面"否定句为什么没用"。

三道检查（脚本自动跑）：

| 层 | 查什么 | 级别 |
|---|---|---|
| **L1 清单完整性** | 四件缺任一 | E |
| **L2 提示词自洽** | 正向含 `must_not_have` 的词 / 正向含招牌文字类词 / `must_have` 写进不到一半 / 没写空镜声明 | E / E / W / W |
| **L3 分镜串景** | 给 `--json` 时，所有场景的禁物并集扫 storyboard 每段 `desc` 与 `cuts` | E |

```powershell
& $PY "$S\scripts\check_scene.py" --project $P                              # 只查清单 + 提示词
& $PY "$S\scripts\check_scene.py" --project $P --json "$JSON"               # 连分镜一起查
```

`gen_asset.py` 提交前也会先跑这套，不过就一张都不提交。

### 否定句为什么没用（V2.2.0 新增）

`gen_asset.py` 拼的图里，负向分支接的是 `ConditioningZeroOut`——**H3 生图根本没有负向提示词**。所以：

- 写 `no text, no watermark` 排除不掉文字，白占字数；
- 写 `no people` 只在**空镜声明**这一处有用（它是给模型的场景类型信号），其余地方按 H3 的裸否定禁令，越禁越容易反向生成；
- 要排除什么，唯一有效的办法是**把禁物从描述里删掉，然后用正面句把该有的写满**——`the walls are plain and unmarked`、`only the one poster hangs on the walls` 这种。

`check_scene.py` 的 `TEXT_WORDS` 检查对 `no lettering` 这种否定式放行，对 `must_not_have` 的词**不放行**（连 `no shutter` 也报），就是为了逼你改成正向写法。

### 四种卡

| 类型 | `kind` | 尺寸 | 要点 |
|---|---|---|---|
| 角色全身卡 | `char` | 2048² | 左全身正面 / 中侧身 / 右三个头视图（正、四分之三、后脑），每张视图服装一致，纯浅灰背景 |
| 不露脸角色卡 | `char` | 2048² | 三格：背影肩线 / 双手特写 / 鞋子，任何一格都不出现正脸 |
| 场景空镜 | `scene` | 2048×1152 | 开头 `Empty scene plate, no people`，**四查字段写全**，收尾用正面句写干净（`the walls are plain and unmarked`），不写 `no text, no watermark` |
| **道具静物** | `prop` | 2048×1152 | 一件东西一张卡、纯静物、**不许有人手**，必须写 `state`（初始→中间→最终，无变化写 `no state change`） |

废片直接删，不用问。

### 道具卡：一物一卡，单实例锁（V2.3.0 新增 · 出处 sd-asset-engine）

**为什么加**：道具在分镜里没有独立身份时，只能靠 `desc` 里一句 `the guitar on his right thigh` 撑着。段与段之间没有第二份证据，模型就会给你换一把琴、或让同一件东西在桌上和手里各出现一个。治法是给它一张卡 + 一个锁。

只有**承担证据、身份、秘密、转折**的物件才需要单独建卡（凶器、信件、遗物、那把特定的琴）；背景里的凳子、窗、海报属于场景 `must_have`，不建道具卡，否则槽位会被塞满。

`kind=prop` 必写三件，缺一件 `check_scene.py` 直接 E：

| 字段 | 写什么 | 不写的后果 |
|---|---|---|
| `file` | 一张卡只对一件东西 | 两件道具共用一张图 → 片里长成两个实例 |
| `state` | `初始 → 中间 → 最终`，无变化写 `no state change` | 状态没法追踪，破损/换手/被拿走全看不见 |
| `prompt` | 只写这件东西本身：材质、构件数量、磨损、颜色 | 写了人或手，模型就给你配一只手 |

**单实例锁四条**（一条不满足，就会出"桌上一个、手里一个"）：

1. **对应关系**：一物一卡一 key，不许一卡两物；
2. **数量限制**：正文首次出现写清构件与数量（`three tuning pegs on the upper side`、`a row of six keys`），复数物件不许在后续段里变数；
3. **用途限定**：这件东西在戏里只干一件事（写信的笔不拿去撬锁），换了用途就要显式写状态变化；
4. **状态互斥**：破损与完好不许同时存在（同一段里不能既 `intact` 又 `chipped`）。

`check_scene.py` 机检能抓的是 1、4 的写法痕迹（key/file 重复、prompt 里人手、state 缺失）；2、3 要靠写正文时自己守。

**和分镜 `props` 是一件事的两头（V2.4.3）**：这里管"卡怎么出、怎么不重复"（`assets.json` 的 `kind=prop`），第六节的 `props` 管"卡怎么进提示词、每一段怎么挂、谁持着它"。建了卡却没在分镜 `props` 里立、或立了却没进 `appears`，等于图出了但没给模型看——`P-01` 就是抓这个缺口。两处 `desc`/`prompt` 里的构件数量必须写成同一套数字（三颗钮就是三颗钮）。

### 反打盲区母版（V2.3.0 新增 · 出处 sd-asset-engine 图1B）

一张场景卡只拍到一面墙。剧本一旦有**推门进出**、或段内要 **180° 反打**，那张卡的背面就是盲区——反打镜头里模型只能自由发挥，最典型的结果是"同一间琴房背面变成另一间房"。

规矩：

- 需要反打的场景，`assets.json` 里加 `reverse` 对象（`file` + `prompt`），跟母版**同一空间、同一焦段、同一光向**，机位转 **160°~180°**；
- 反打卡也必须是空镜（`Empty scene plate, no people`），不许借机塞人物；
- 母版与反打卡的 `must_have` 交叉项要一致（同一面墙、同一扇门），否则两张卡拼起来会跳；
- 只需要正面戏的场景**不要建**反打卡，白出图白占槽。

`check_scene.py` 会报「反打卡还没出」的 W；`gen_asset.py` 会拦「声明了 reverse 却没 prompt」的 E。

---

## 六、P3 分镜（直出 v3 JSON）

### 文件长什么样

```json
{
  "project": "EP01-P1", "scene": "琴行", "fps": 24,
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

- `seconds` 必须落在 **17k+5 帧网格**：5.167 / 5.875 / 6.583 / 7.292 / 8.0 / 8.71 / 9.42 / 10.125
- **单段 ≥124 帧（5.167 秒）、≤240 帧（10 秒），两头都是硬规则**。低于 124 帧 `H-02` 直接报违规；10.8 秒模型撑不住，会把后面的镜头吞成定格
- `pics` 是参考图槽号（1–5），决定 `<Picture k>` 编号，必须与挂图顺序一致
- `appears` 写本段出场的主体 tag，执行器按它决定挂哪几张图——**不在场的不给图**
- 完整含注释版：`templates\storyboard-v3.example.json`

### 六段式正文怎么写

| 要素 | 写 | 不写 |
|---|---|---|
| 人物 | `<Subject 1> (S1)` 跨段同一编号 | `the teacher`、裸 `he`、`a student`（不定指会造新人） |
| 台词 | `<d>[Chinese] 原文逐字</d>`，说完接 `He closes his lips` | 中文双引号（会被烧成字幕） |
| 朝向 | **固定物锚**：面对门口 / 背对窗 / 身体朝她转了半圈 | `at the left of frame`、`画面右侧` |
| 景别 | **裁切线**：头顶到腰际之间切断；切镜景别写进 `cuts[].size`（见下节） | `中景`、`特写`、`50mm` 这类孤立术语（不带裁切线就不认） |
| 运镜 | `Push In` / `Pan Left` / `Static Shot` / `Arc Shot` + 幅度 + 速度 | 焦段、机位高度当运镜 |
| 切镜 | JSON 里写 `cuts` 字段（见下节），渲染成 `[Shot 2] At 00:03.750, the shot cuts to` | `At about 1 second`、给 `[Shot 1]` 加时间、在 `desc` 里手写 `[Shot 1]` |
| 声音 | 1–4 句具体声源 | `Room tone.` 一句话交差 |
| 配乐 | 配器+速度+力度，或 `N/A` | tense / sad / 紧张 / 悲伤 |
| 长度 | 7.29 秒段 **146–450 词（450 是硬上限，超了 `F-14` 直接违规）** | 低于下限模型自己补空；超上限模型必 rush、动作被抹平 |

**一段一个主要动作。** 写第二个动作等于两个都不做。

### 接触与几何：持物镜头必须写接触句（V2.6.9 新增 · 出处 v2.2 条例 + 官方 ref-en）

**为什么加**：EP01-P1 八段里四处穿模——8 s 老师左手消失、吉他从学生胸口穿过；12 s 握琴颈的手断开、琴体一道硬亮切线；40 s 手臂插进琴身；50 s 指板末端弦断。这四条都不是格式问题，是正文里**没有接触句**：模型只知道"该有手、该有琴"，就把两者各画完整再叠在一起。否定句治不了——写 `no clipping` 时重叠已经发生了。

**六要素，缺一就穿**：① 部位（写到指节、掌根、前臂，不写"手"）② 承物面（东西的哪个构件）③ 方向 ④ 力与惯性 ⑤ **相对位置**（谁在前谁在后、最小间距）⑥ 可见后果（压弦几毫米、影子怎么变）。

第 ⑤ 条是治"穿进别人身体"的唯一手段：**两个主体在同一画面里靠近，就必须显式写前后遮挡与最小间距**，不写模型默认重叠。可直接套的句式：

```
The fingertips of his left hand press down on the fretboard between the third and fifth fret, the neck passing in front of <Subject 2> (S2)'s chest at least a hand's width clear of it.
```

**四条硬规矩**：

1. **一个槽一种职责**：`<Subject N>`（可复用、全程一致）与 `<Picture N>`（只当某一镜的构图锚）不许混用；道具卡走 `<Subject>` 时，`retention_analysis` 必须写 `no person or hand is transferred from this reference`。
2. **道具参考图不许带手**。`check_scene.py` 只抓 prompt 里写的人手，抓不到图里画着的手——**图这一关必须人眼过一遍**。带手的道具图会被当成"道具的一部分"搬进每一段，再和真人的手打架。
3. **结尾约束只留六类**：身份 / 几何 / 介质 / 接触 / 文案 / 连续性。禁数量锁（`two people only`、`nobody else`，会反向凑人数）与泛否定堆叠（`no weird hands`）。
4. **机位安全区**：单接触点近特、胸口高度横越第三人、构件切在画框边——这三种机位不改就必穿（改法见条例第五节）。

**机检**：`validate_storyboard.py` 已加 `W-19`——手和道具出现在同一句、却没有接触词，直接报警告并给出该补的句式。

细则、六要素正例与 EP01-P1 四条事故逐条归因见 `{baseDir}/references/H3接触与几何约束条例-v2.2.md`；官方 H3 提示词原文在 `{baseDir}/references/official/`（`base-en.txt`、`ref-en.txt`），口径有争议以原文为准。

### 段内切镜（句子太密时唯一的正解）

单镜超过 4 句会报 `W_BEAT_DENSE`。解法是在**同一段内**切镜，不是把一段拆成两个短段：

```json
{
  "id": 1, "seconds": 7.292, "appears": [1,2,3],
  "desc": "第一镜正文，不要自己写 [Shot 1]",
  "cuts": [
    {"after": 3.5, "desc": "第二镜正文"}
  ]
}
```

- `desc` 就是第 1 镜，**绝对不要加 `[Shot 1]` 前缀**——`mk_prompt` 组装时会自动加，写了就重复
- `cuts[].desc` 是第 2 镜正文；要三镜就再放一条，`after` 填**上一镜**的秒数
- `after` 会被 `legal_frames` 规整到帧网格，`3.5` → 90 帧 → 渲染成 `At 00:03.750`
- 段长、帧数、段总数、总时长全部不变，只影响段内切点与句数分布
- **不要拆段**：把 7.292 秒拆成两个 3.75 秒会撞 `H-02` 下限（124+124=248 帧已超上限），这条路物理上走不通
- 句数按 `[.!?。！？]` 切，**台词里的标点也算一句**：`<d>[Chinese] 怎么了？</d>` 就占 1 句

### 道具锁 `props` + 切镜景别 `size`（V2.4.3 新增 · 有东西被拿就必须写）

**为什么加**：P1 低精度片里，13 秒吉他只剩琴颈琴头悬在老师手里，琴身整块消失，学生两手搭在膝盖上还在"被调弦"；47 秒凭空长出一只不带躯干的巨手 + 六指，背景里老师自己还有一双手。

两个错同源：**道具只是散文，不是主体**。稿子里 `appears` 没有吉他、`subjects` 没有吉他、就没有参考图，每段随机重造；`cut` 又只写"六颗弦钮 + 木纹"这种细节句，模型自动推成极近特写，全尺寸琴身必然出框。

三件必做的事：

1. **凡被拿、被看、被修、被递的东西，都在 `props` 里立卡**

```json
"props": [
  {"tag": 4, "type": "Prop", "name": "the acoustic guitar", "sid": "P1", "pics": [4],
   "desc": "a full-size acoustic guitar with a light amber spruce top, a dark rosewood fingerboard, six steel strings, a slotted headstock carrying three dull metal pegs on each side, and a small white dot inlay at the fifth fret.",
   "hold": "it rests flat across the student's thighs with its body toward the window and its bridge near his right knee, and the teacher's left hand closes around the neck just below the headstock",
   "retention": "its full body, amber top and slotted six-peg headstock are retained at full size."}
]
```

`desc` 要把材质、颜色、尺寸、可数的零件写死（三颗钮、六个弦、第五品白点）——这是出道具卡的提示词。`hold` 写清**谁持 / 用什么部位 / 在画面哪个位置**，`mk_prompt` 会把它编成一句固定锚逐段下发：

> The acoustic guitar stays fully inside the frame from the first frame to the last: it rests flat across the student's thighs… It is shown at its full size, from one end to the other, and keeps the same colour, shape and proportions in every shot.

道具卡参考图**不许带手**（`check_scene.py` 已有词表拦）。挂进配置 `refs` 占一个槽。

2. **每一段 `appears` 都要带上它**，否则那一段不挂道具图，外形照漂（`P-01`）

3. **每个 cut 写 `size`（必须）与 `angle`（建议）**

```json
"cuts": [{"after": 3.5, "size": "mcu", "angle": "window", "desc": "..."}]
```

| size | 编译成 |
|---|---|
| `wide` | a wide shot with the whole room in frame |
| `full` | a full shot cutting below the feet |
| `medium` | a medium shot cutting at waist height |
| `mcu` | a medium close-up cutting at chest height |
| `close` | a close-up cutting at collarbone height |
| `insert` | a tight insert shot on the object being handled |

`angle`：`eye` / `low` / `high` / `ots`（过肩）/ `window` / `behind`。

**规则判据（`validate_storyboard.py` 新增）**

| 规则 | 查什么 | 级别 |
|---|---|---|
| `P-01` | 正文用了道具词（强道具词表 + 你的 `props` 名），但没立卡；或立了卡本段 `appears` 没带 | 违规 |
| `P-02` | 立了卡的道具本段出场，但正文没有一句写清谁持、怎么持、在哪 | 违规 |
| `P-03` | 写了 `headstock` / `tuning peg` / `fret` / `木纹` 这类极近细节，却没配 `insert`/`close` | 提示 |
| `P-04` | 肢体特写（`back of his hand` / `hand hangs` / `fingers fill`）所在片段没有 `<Subject n>` | 违规 |
| `P-05` | 涉及道具或细节的 cut 没写 `size` | 违规 |
| `W-12` | 写了 `size` 没写 `angle` | 提示 |
| `F-13` | 正文（主镜 + 切镜）低于 `200 × 秒数 / 10` 词——模板词数不算；过短模型会自己补空（转脸、添手、加人） | 提示 |

V2.5.0 另加 `P-06` / `P-07` / `B-05` / `W-15` / `W-16`，见下面「变化向量」与「视觉三条」两节。

**手部特写为什么按「片段」查**：段 7 原文是 `<Subject 2> says, <d>…。</d> His hand hangs there…`。标签和手之间隔着一句台词，模型接不住那个 `His`，就自己造了一只属于"没人"的手。所以台词 `</d>` 后面换指代时，必须重新写一次 `<Subject n>`。

`summary` 也会自动补一句肢体归属（`cast_guard`，可手写覆盖）：`Every hand, arm and limb visible in the frame belongs to one of the people named above, attached to a shoulder and a body that is also in the frame.`

### 变化向量 `shots[].size` + 每镜重挂锚（V2.5.0 · 出处 OpenMontage / Seedance 官方指南）

两个来源，解决的是同一类问题——**这一镜自己说不清，模型就自己编**：

1. **OpenMontage `cinematic/scene-director` 的 5-aspect 骨架**，Spatial 槽原文：`shot size + position-in-frame + depth (FG/MG/BG) + camera-height-relative; and how those CHANGE across the beat`。最后半句是重点：**画面在段内怎么变，必须写出来**。我们原来每段只描述一个静态画面，一个 7 秒段里镜头从全身收到近景，这件事一个字没有，模型自己决定裁到哪——13 秒琴身整块出框就是这个原因。
2. **Seedance 官方提示词指南**：`Repeat identity verbatim across every shot`——模型把每个 `Shot` 都当成冷启动，`His` / `the same man` / 代词一律接不住。这是 47 秒凭空长手的第二个成因（第一个是 P-04 那条没绑主体）。

**所以段级要写 `size`**：

```json
{"id": 4, "seconds": 7.292, "size": "full", "appears": [1,2,3,4],
 "desc": "...",
 "cuts": [{"after": 3.5, "size": "insert", "angle": "eye", "desc": "..."}]}
```

`size` 六档与 cut 的 `size` 同一套。`mk_prompt.build_framing_change()` 读出「首镜 → 末镜」的链路，自动生成一句变化句，插在道具锚之后、`[Shot 1]` 之前：

> The frame starts on a full shot cutting below the feet and tightens to a tight insert shot on the object being handled over the segment: the camera pushes in with small amplitude at slow speed, and whatever is being handled stays whole inside the frame while it happens.

跳一档写成 `the frame closes in slightly`；反过来是 `opens out … the camera pulls back`；先收后回写成 `moves in to … and comes back to … by the end`。**没写段级 `size` 就生成不出来**，这是 `P-07` 要催的东西。

**每镜重挂锚**：一个 `cuts[]` 的 `desc` 不许用人称代词开头（`His` / `Her` / `He` / `They`）。写 `<Subject 2> (S2) keeps his right hand hanging over the strings…`，不要写 `His hand hangs there…`。`P-06` 直接拦。

### 正文密度 `F-13`（V2.5.5 · F-12 的量纲错位）

`F-12` 量的是 `mk_prompt` 拼好的 `detailed_description`，而模板本身就自带房间锚、道具锚、变化句、肢体归属句，加起来一百多词；v3 稿又没有 `text` 字段，`F-12` 那条分支压根跑不到。结果是正文再薄也不会报警——v10 段 3 正文只有 **48 词**照样全绿，成片里模型就把学生的脸转正、把衬衫上的手印自己编掉。

`F-13` 只量正文（`desc` + 全部 `cuts[].desc`），阈值同官方密度：`200 × 秒数 / 10`（7.292 秒 = 145 词）。低于下限报提示，文案直指后果：**过短模型会自己补空——转脸、添手、加人**。

补法不是加句子数（会撞 `W_BEAT_DENSE`），是往既有句子里加**可见细节**：光从哪来、谁在哪、手在哪、身上有什么、镜头与主体相对什么。

### 提示词预算铁律 `F-14`（V2.7.0 · 用户拍板的硬线）

**正文（`desc` + 全部 `cuts[].desc`，去掉标签后计数）每 7.292 秒不得超过 450 词，超了直接报 ERROR，不许提交。**

- 折算口径：`450 × 秒数 / 7.292`，`validate_storyboard.py` 按段算，不是整份平均
- 为什么是硬线不是提示：EP01 重做时 22 段里有 14 段落在 550–700 词，官方 `W_REF_LENGTH` 只给警告照样提交，成片里演员动作被抹成平均运动、手部与持物细节最先丢——这正是穿模与「糊一只大手」的温床
- 压字数的手法（按优先级）：① 删同义堆叠（`very/softly/gently` 这类副词与重复形容）② 一个镜头只留一个主要动作，第二个动作拆到下一段 ③ 把三次重复的锚句收成一次，但**不许删接触句与前后遮挡** ④ 最后才动可见细节，且优先保留「手在哪」「谁在前」两类
- 下限 `F-13`（145 词）与上限 `F-14`（450 词）同时成立，区间就是 **146–450 词**
- 官方 `mk_prompt --check` 的 `W_REF_LENGTH`（145–510）从此只当第二道参考，**本 skill 以 450 为准**

### 视觉三条：光照冲突 / 画面内文字 / 切镜过量（V2.5.0 · 出处 Seedance「What to avoid」）

| 规则 | 查什么 | 级别 |
|---|---|---|
| `P-06` | 切镜第一句以人称代词开头，同句没有 `<Subject n>`（肢体句由 `P-04` 管，此处不重复报） | 违规 |
| `P-07` | 切镜都写了 `size`，段级没写——首镜景别缺，变化链路算不出来 | 提示 |
| `B-05` | 段内镜头数超过 `max(2, 秒数/4)`（v3 稿原来没有这条，老格式的 `B-01` 只看 `text` 字段） | 提示 |
| `W-15` | 同一镜里光照冲突（`sunlight` vs `neon` / `at night` 之类同时出现）——模型只取一个，另一个白写 | 提示 |
| `W-16` | 正文要求画面出现可读文字（`sign … says`、`text on the wall`、`写着`）——横版模型烧成糊块或乱码 | 提示 |

`W-17`（单句 `and` 链 4 段以上动作）试过，**实测误报率太高**：正常叙述里 `and` 连并列名词，一镜 4 句的稿子几乎每段都中。密度问题交给 `W_BEAT_DENSE` 与 `B-05`，这条不启用。

### 人物层三条：人和景别配不配（V2.5.3 · 出处 v4 实跑三处硬伤）

v4 稿跑到 57 秒成片，字面上一句没错，官方八项全绿，画面却出了三件事：**段 3 起学生整段消失**（凳子空着、吉他架在空中）、**学生肩上的灰手印贴到了老师胸口**、**段 8 末帧一根巨指伸进画面**。根因不是「字写错了」，是「字写给了错的人，或者写在了物理上装不下那个人的景别里」。

| 规则 | 查什么 | 级别 |
|---|---|---|
| `P-08` | 本段声明 ≥2 人在场，却有一半以上的镜是 `close` / `insert`——切到锁骨或物体，物理上只装得下一个人，模型会把第二个人直接删掉 | 违规 |
| `P-09` | 衣物 / 身体印记句（`shirt`、`fabric`、`mark`、`handprint`…）既没 `<Subject n>` 也没所有格——裸句只能按「最近的浅色衣服」挂，v4 就是这么把手印贴到老师胸口的 | 违规 |
| `W-18` | 同类句子只有 `his` / `her`，没挂 `<Subject n>`——两人同场时代词会被挂到错的人身上 | 提示 |

两人同场的段，`size` 一律抬到 `medium` 以上；真要贴脸就用 `mcu` + `ots`，并在正文写明前景是谁的肩。肩上的印记写成 `On the right shoulder of <Subject 2> (S2) sits …`，不要写 `On the light grey checked shirt sits …`。

**场景不占人数**：v4 把场景也挂在 `subjects` 里（tag 3 = the guitar classroom），`P-08` 已按名字里的场景词（room / classroom / hall / corridor…）与 `props` 的 tag 剔掉，单人的段落不会被算成「3 人同场」。

### 剧本层六条（V2.5.3 · 新脚本 `check_script.py`）

每轮返工其实都从剧本开始漂，剧本不过门，分镜怎么改都是把同一处错抄下去。所以 P4 的门从「稿子对不对」往前延伸到「剧本自不自洽」。

| 规则 | 查什么 | 级别 |
|---|---|---|
| `S-01` | 画面左右 / 画左画右 / 左侧右侧 / 左端右端 / 左半右半——反打一翻就互换，分镜照抄必漂 | 违规 |
| `S-02` | 正文里的台词与「台词总表」的段号对不上（总表登记在段 X，段 X 正文没有；或正文有而总表没登记） | 违规 |
| `S-03` | 段落标题写「2 句」，正文实际排了 3 行——改稿只改了半边 | 违规 |
| `S-04` | 单句台词超 7 字——H3 易吞字、与下一句粘成一串；称谓语（老师 / 师父）最容易被念飞 | 提示 |
| `S-05` | 剧本段数 ≠ 分镜段数（要 `--storyboard`） | 提示 |
| `S-06` | 逐段比台词数：剧本排了 N 句，分镜这段只有 M 句；逐句比文字：剧本「松开一点。」→ 分镜「松了就按不住。」 | 提示 |

`S-06` 同时认两种分镜写法：老格式数 `dialogue[]`，v3 稿数正文里的 `<d>[Chinese] …</d>`，语言标签会先剥掉。

实测：剧本 v5 报出 12 条违规（`S-01` 6 条站位、`S-02` 4 条台词串段、`S-03` 2 条标称句数不符）+ 3 条 `S-06`（段 6/7/8 的台词分配与分镜不同），正好是人工逐条看出来的那几处。

**一条踩过的坑（V2.5.4 修）**：`S-06` 头一版只扫主镜 `desc`，漏了 `cuts[].desc`，于是「台词全在切镜上」的段落被数成 0 句，v8 段 4 就被错报成「剧本 2 句、分镜 0 句」。数台词必须把主镜与各切镜一起扫。

### 四大红线

1. **禁画面左右**——只许绝对方位与固定物锚。这是站位漂移的根因
2. **禁景别词与焦段**——模型不认孤立术语，它只认身体裁切线。唯一的例外是 `cuts[].size`，因为那里是术语**和**裁切线一起下发（`mcu` → `a medium close-up cutting at chest height`）
3. **禁裸否定句**——`nobody else`、`does not appear`、`without anyone` 全部反向凑数
4. **禁无接触的持物镜头**（V2.6.9）——手和东西同框却不写接触点与相对位置，必重叠；见第六节「接触与几何」

控人数不靠喊数量。靠两件事：**只描述在场主体的动作**，以及**不给不在场的人挂参考图**。

### 房间基准 `blocking`（V2.3.0 新增 · 多段必填）

多段稿在顶层写一份房间基准，五方位各绑一个**固定物**，全片只写一次：

```json
"blocking": {
  "north": "the door frame set into the far wall",
  "east": "the tall window and the patch of bright floor beneath it",
  "south": "the wall behind the camera, holding a hand-drawn children's poster",
  "west": "the wooden guitar rack leaning on the wall",
  "center": "the old wooden stool and the black music stand beside it"
}
```

段内所有朝向、机位、走位都对着这五个锚写（`面向门口`、`背对窗`、`绕过谱架`），**不写画面左右、不写罗盘角度**。缺方位或整份没写 → `H-07` E；段 2 起正文一个固定物都没提到 → `W-09` W。

**V2.4.2：`blocking` 现在会编译进提示词。** 以前它只喂给校验器，`mk_prompt.py` 一个字都不用——模型只看到 subject 定义里那句模糊的「a small teaching room…tall window」，就按「临街琴行门面」的先验自己搭了卷帘门加红招牌，参考图只顶到人物和光位。现在 `build_room_anchor()` 把五方位按 north→east→south→west→center 拼成一句正向描述（`The room itself stays fixed across the shots: … Every fixture keeps its place, the walls run unbroken from corner to corner, and the tiled floor stays bare and swept.`），接在 `style` 后面，**每段都带**。所以写 `blocking` 不只是过门，它直接决定画面里的墙。

### 末态交接快照 `handoff`（V2.3.0 新增 · 段 2 起必填）

段 2 起每段末尾写四条，下一段 `00:00` 直接照抄，**不要回头去猜上一段结尾**：

| 字段 | 写什么 |
|---|---|
| `camera` | 本段末机位在哪一侧 |
| `anchors` | ≥2 个末态仍在画面里的固定可见锚 |
| `positions` | 谁在哪、朝谁、坐还是站 |
| `hands` | **左右手各拿什么，空手也要写空手** |

`hands` 是这条的核心：出过"拧弦钮之后手里还攥着拨片"这种换手错误，靠回忆段 1 的正文根本记不住。缺任一字段 → `H-08` E。

### 朝向四铁律（红线 1 的执行细则）

1. **方位只绑固定物**——`at 40 degrees`、`frame left`、`画面右侧` 全部报 `F-04`，只许"面向门口 / 背对窗 / 绕过谱架"；
2. **镜内朝向当场写死**——一个镜头里人物转身要写"朝她转了半圈"，不许只写"转身"；
3. **刚性物理参照物优先**——门框、墙线、桌面边缘这类不会变形的参照物，比"左边一点"可靠；
4. **强关联节点合并，不许碎段**——同一动作、同一轮对话、同一空间里的连贯走位，放同一段（段内用 `cuts` 切镜）；只有换空间、换时间、换人物组才断段。段越碎，交接快照越多，漂移面越大。

### 分镜里也别写场景禁物（V2.2.0 新增）

`desc` 和 `cuts[].desc` 里出现的物件，必须是该场景 `must_have` 里的；场景 `must_not_have` 里的词一个都不许写。理由不是怕模型照字面画，而是**写了就等于在提示词里又点了一次菜**——参考图已经错了，文字再提一遍只会加固错误。

`check_scene.py --json` 会自动扫全部段的 `desc` 与 `cuts`，命中即 E。

### 写完渲染人读稿

```powershell
& $PY "$S\scripts\render_md.py" "<作品根>\剧本\EP01-P1-琴行-v3.json"
```

输出同目录 `.md`。这份是给人看的，**不要手改**——要改就改 JSON 再重渲染。脚本会展开段内 `cuts`，逐镜列出切点与句数，并对超 4 句的镜直接标 `W_BEAT_DENSE` 预警，改稿前先看这一栏。

---

## 七、P4 前端校验（第一道检验）

**六道全过才允许提交。** `check_all.py` 能一键跑前五道（剧本层要带 `--script`，出片预演要带 `--config`），第六道人眼它替不了：

```powershell
& $PY "$S\scripts\check_all.py" --project $P --json EP01-P1-琴行-v8.json --script EP01-P1-剧本-v5-原著版.md --config "$P\剧本\EP01-P1-配置.json"
```

不带 `--config` 时它跑到第四道就停，结尾会明说「第 5 道没跑，结论还不是可提交」；不带 `--script` 时它跳过剧本层并提示——**别把少跑一道的绿灯当成可以提交**。

| 命令 | 查什么 | 通过标准 |
|---|---|---|
| `check_script.py <md> --storyboard <json>` | **剧本自洽 S-01~S-06**：画面左右、台词段归属、标称句数、单句超 7 字、剧本↔分镜段数与逐段台词 | 0 违规（`S-04`/`S-05`/`S-06` 只提示） |
| `validate_storyboard.py <json>` | 帧数网格、单段上限、槽号、主体一致性、禁令词、**房间基准 H-07、末态交接 H-08、罗盘/画面左右 F-04**；v3 稿还会**代跑官方六段式 8 项**（2.4.1）；**人物层 P-08/P-09（2.5.3）** | 0 违规；官方没跑起来时退出码 3，不算绿 |
| `mk_prompt.py <json> --check` | 组装六段式 + 官方格式校验 | `E_*` 清零；校验器没载入时退出码 2，**不许报"全部通过"** |
| `check_scene.py --project <P> --json <json> --config <cfg>` | 场景四查三层 + **道具单实例锁 + 反打卡** + 分镜串景 + **L4 槽位一致**（分镜 `<Picture k>` ↔ 配置 refs ↔ 图在不在盘上） | L1–L4 无 E |
| `run_ep.py --config <cfg> --project $P --dry-run` | **先校稿子**（`validate` A + 官方 B），再跑三道锁，**不提交** | 稿子与三道锁全过 |
| 人眼过一遍 `.md` | 段 2 起的交接快照对不对、手里东西有没有换手 | 逐段对得上 |

**2.4.1 修的两处顺序**：`run_ep.py` 改成「稿子先校、环境后锁」——以前锁一锁二排在前面，稿子里缺 `handoff` 也得先把工作流指纹和节点契约对上（非 dry-run 还要等 ComfyUI 起来）才看得见。另外 `run_ep.py` 的校验 A 改用 skill 自己的 `scripts\validate_storyboard.py`，不再用作品目录里的副本：那份旧脚本跑的是上一代规则，会对着有错的稿子报「全绿」。

**2.5.3 把门往前挪了一格**：剧本层（`check_script.py`）排在分镜层前面。理由很实在——每轮返工的错都先出在剧本：站位写成画面左右、台词在正文和总表里归到两个段、标题写 2 句正文排 3 句。剧本这几处不修，分镜怎么改都是照抄。`check_all.py` 的编号随之从 1/4…4/4 变成 0/5…4/5。

**这一层查的是"稿子对不对"**：帧数、结构、槽号、字数、语法、这个场景是不是这场戏那个地方、这件东西是不是那件东西。查不出画面好不好看。

过了这一层，立刻落账再进 K1：

```powershell
& $PY "$S\scripts\gate.py" stage --project $P P4 approved --by 用户 --artifact "校验报告.json"
& $PY "$S\scripts\gate.py" keyframe --project $P "资产卡\_refs\S01-琴行-H3.png" --sign --structure ok --gaze ok --i2v ok --by 用户
```

**别跳过 K1**：首帧就是成片的天花板——色温不对、人数不对、瞳孔看镜头，后面改多少字都补不回来（V2.9.0 的「三类归属」已经证明过这一点）。

---

## 八、P5 出片

### 闸门（不许跳过）

**先过 `gate.py batch`**（P4 过 + 本批首帧全签 + 工作流已锁 + 网关在线，缺一条直接不放行），再报三个数，等确认（批次 4，规范见第十四节）：

```
段数 / 总时长 / 画幅   +   预计耗时
```

只许先出 **Draft 736×416**。要 720P 或 1080P，先跑 Draft 验完再说。

### 命令

```powershell
& $PY "$S\scripts\run_ep.py" --config <配置> --project $P --dry-run
& $PY "$S\scripts\run_ep.py" --config <配置> --project $P
```

**`run_ep.py` 是唯一出片通道。** 禁止自己写 curl、禁止自己搭图、禁止读别的 workflow。

### 出片后端：hyperflow / buqi（V2.6.0）

同一个 `run_ep.py`，A/B 引擎都不变，只换模型头。配置里写 `"backend": "buqi"`，或命令行 `--backend buqi` 临时覆盖。

| 后端 | 模型头接线 | 步数 / 调度 | 适用 |
|---|---|---|---|
| `hyperflow`（原口径） | `402 HyperFlowLoader` → `403 HyperFlowSigmas` | 由 403 的 widget 定（4 步） | 单卡、无蒸馏 LoRA 的环境 |
| `buqi`（2.6.8 起为工作流默认） | `402 MiniMaxH3SPUNETLoader`(world_size=2, devices=auto) → `405 LoraLoaderModelOnly` → `406 BasicScheduler` | beta / 3 步 | 双 3090 + NVLink，追出片速度 |

`buqi` 口径（2026-12-10 深夜实测）：

- 基座 `minimax_h3_ref2va_pruned_int8_convrot.safetensors`（int8 convrot，能吃双卡 SP + LoRA）
- 蒸馏 LoRA `minimax_h3_ref2v_turbo_4step_v0.1_comfyui_resized_avg_rank_21_bf16.safetensors`，strength 1.0
- 736×416、3 步、`344 cache_mode=Off`、ComfyUI 启动**必须带 `--fp16-vae`**（解码 26 s → 12.5 s / 240 帧，像素与 fp32 一致）
- 分段口径**定死 10 秒一段**：20 s 片 2×10 s = 80.24 s（4.01 秒/秒视频）、30 s = 123.1 s、40 s = 162.1 s；切 5 秒一段反而每段多 7.6 s（每段重新 stage 20 GB 权重）
- 节点分解（20 s 片）：`312` 采样 53.26 s、`344` 解码 23.0 s、`191` 出片 3.3 s
- 首次接线冒烟（10 s 单段、真参考图）：`312` 41.27 s、`344` 13.82 s、`191` 1.37 s，整条 61.92 s，画面与参考主体一致

**硬约束**：SP 组按 `(world_size, unet 名, weight_dtype, devices)` 锁定，**换 unet 必须重启 ComfyUI**；换 LoRA 不用重启。SP 卡死**切勿 `kill -9`**（会把消费卡 CUDA 上下文打成 locked，只能重启整机），用启动脚本里的优雅 `kill`。

**双卡 SP 下也把 142 钉死在 cuda:0（V2.6.1 · 8 段整跑踩出来的）**

双卡实例里 `cuda:0` / `cuda:1` 都在 device 列表里，工作流 widget 写的 `cuda:1` 能过校验，但文本编码器（`qwen3vl_32b_minimax_h3_nvfp4_awq`，14.9 GB）会 staged 在 `cuda:1`，再靠 CPU-staging DLPack 搬到 `cuda:0`：

```
[MultiGPU P2P] can_access_peer(1, 0) = False
[MultiGPU DLPack] CPU-staging tensor from cuda:1 to cuda:0 (P2P unavailable)
[ERROR] CUDA error: an illegal memory access was encountered
terminate called after throwing an instance of 'c10::AcceleratorError'
```

ComfyUI 直接 abort（2026-12-10 连崩两次，都在采样前、日志里先刷一串 DLPack staging）。所以 `fix_devices()` 现在对 `CLIPLoaderMultiGPU` 走**强制锁定**：只要 `cuda:0` 在列表里就改过去，打印 `设备锁定（...）：CLIPLoaderMultiGPU#142:cuda:1→cuda:0(强制)`，需要换卡时用 `WINLY_CLIP_DEVICE` 覆盖。

**8 段整跑实测（V2.6.1 · 58.33 s / 1400 帧 / 736×416）**

| 节点 | 耗时 | 折算 |
|---|---|---|
| 402 SP 装模型 + 405 LoRA | 4.24 s | 一次性 |
| 312 采样（8 段） | 246.5 s | 每段 30.8 s，合 **4.22 秒/秒视频**（基准 4.01） |
| 344 解码 | 158.7 s | 每段 19.8 s（10 s 冒烟只要 13.8 s） |
| 306 缝合 + 191 出片 | 2.66 + 7.96 s | 11.1 MB |
| 整条 | **421 s（7:01）** | 合 7.2 秒/秒视频 |

口径结论：**采样确实快 4 倍，整条链路约 2.7 倍**——长跑时解码按段串行、每段约多 6 s，是新的瓶颈。别拿 4.01 s/s 去报整片时长，报「每 10 秒段 ≈ 50 s」才对。

**产物识别修正（V2.6.1）**：`SaveVideo` 的输出键是 `images`（带 `subfolder`，片子落在 `output\video\`），旧代码只扫 `gifs`/`videos`，跑完报「产物 []」，后面 `h3qc.py` 与语义核对表全被跳过。现改成三个键都收、按 `output\<subfolder>\<filename>` 拼真实路径。

**配套环境**：ComfyUI 用仓库 `scripts/start_sp_fp16vae.sh` 起（内含 `NCCL_P2P_LEVEL=NVL`、`MINIMAX_SP_DEVICES=0,1`、`H3_DECODE_UNLOAD=1`、`H3_DECODE_STACK=1` 等导出）。`--fp16-vae` 不在脚本里就等于白跑。

**工作流文件本身已固化 buqi 头（V2.6.8）**

以前 buqi 只是 `run_ep.py` 在内存里换头，工作流文件仍是单卡 HyperFlow 版——打开 UI 点运行还是老口径，图被谁改过也看不出来。现在 `H3-Continuum-导演台接管版.json` 直接就是双卡 SP 版：

| 节点 | 内容 |
|---|---|
| `402` | `MiniMaxH3SPUNETLoader`，`minimax_h3_ref2va_pruned_int8_convrot`，`world_size=2`，`devices=auto` |
| `405` | `LoraLoaderModelOnly`，`minimax_h3_ref2v_turbo_4step_v0.1_comfyui_resized_avg_rank_21_bf16`，`1.0` |
| `406` | `BasicScheduler`，`beta` / `3` 步 / `denoise 1.0` → `312.sigmas` |
| `135` | `minimax_h3_sol_vae_int8_convrot` |
| `344` | `cache_mode=Off` |
| `142` | `cuda:0`（钉死；双卡 SP 下留在 `cuda:1` 会 abort） |

`403 HyperFlowSigmas` 已删除，`312.model` 与 `400.model` 都从 `405` 取。指纹随之变成 `cf20595378d9055e9a19630ddf627467`；旧图完整保留为 **`H3-Continuum-导演台接管版-hyperflow备份.json`**（md5 `3e03410b794eebe3baedec82e5ab65d6`），要跑 hyperflow 口径就把配置指回那份，`backend` 一并改回 `hyperflow`。

契约表改成 `[312,400,348,316,314,313,351,350,306,344,228,191,135,136,139,142,402,401,405,406]`（403 去掉、加 405/406）；`class_types` 去掉 `HyperFlowLoader`/`HyperFlowSigmas`，加 `MiniMaxH3SPUNETLoader`/`LoraLoaderModelOnly`/`BasicScheduler`。

固化后 1 段冒烟（175 帧 / 7.292 s，真参考图 5 槽）：整条 **62.2 s**，`402` 4.32 s、`312` 46.34 s、`344` 2.46 s、`191` 1.04 s；T1/T2/T3/T5/T6/T7 过，T4 响度 −21.6 LUFS 未过——单段音频太稀、raw 只有 −27.8 LUFS，「先量后修」的增益被 ±6 dB 钳住。这是单段用例自身的特性，8 段 58 秒那轮 raw −14.9 是正常的。

**第三方补丁单独存仓库（V2.6.8）**

分组批量解码改的是 `ComfyUI-H3-Continuum/decode_cache/nodes.py`，那是别人的节点包，插件一升级或重装就没了。改动按原样存成 `patches/h3-decode-cache-stack.patch`，用法见 `patches/README.md`（`git apply -p1` 或 `patch -p1`，改完要重启 ComfyUI 才生效）。

### 存档目录隔离与「新产」校验（V2.4.2 · 不许跳）

**为什么加**：采样器看到 `<project_dir>` 存档里已有分段缓存（`finals\seg_*.mp4` 与根目录 `seg_*.pt` 两处）就直接复用，只重拼一条 final，还回 `status=success`。实测一次「整片重跑」只用 4 分 56 秒，`final_*.mp4` 的 mtime 是新的，分段还是上一轮 15:23–15:34 的旧文件——画面一个字没变，卷闸原地不动，照样报成功。

规矩两条：

1. **默认每次独占目录**：`run_ep.py` 自动把 `project_dir` 改成 `<project_dir>_<YYYYmmdd-HHMMSS>` 再提交，配置里写死的老目录不再被复用。要断点续跑 / 只补末段，显式加 `--resume`，提交计划里会打「（--resume 复用）」。
2. **出片后回读段文件**：`finals\seg_*.mp4` 与根目录 `seg_*.pt` 合计任一段 mtime 早于提交时刻，或段数不足，直接打「这次没有真正重渲」并**退出码 4**，不跑质检、不当成功。

判断「这条是不是真重跑过」只看两处：段文件 mtime 全在这次提交之后，且段数 = 分镜段数。final 的 mtime 不算证据。

### 三道锁

| 锁 | 查什么 | 不过怎么办 |
|---|---|---|
| 锁一 | 工作流 MD5 与配置一致 | 默认中止 / `--unlock-once` / `--accept-fingerprint` |
| 锁二 | 契约节点在，312 正好 31 个 widget | 换 B 引擎，或查插件是否被升级 |
| 锁三 | 所有 `class_type` 已注册 | 缺 `H3SeamlessChainSampler` = 没重启 ComfyUI |

锁二严格的原因：31 个 widget 位次决定参数填哪个格子，多一位就整体错位且不报错。

### 双引擎

配置里 `"engine"` 一个字段切换，代码与三道锁共用：

| | A | B（默认） |
|---|---|---|
| 采样器 | `H3ContinuumSamplerV39` | `H3SeamlessChainSampler` |
| 段缝 | 上段末帧**图像**喂下段首帧（重画） | 上段尾帧 **latent** 直切 |
| 叠影风险 | 有（重画产生 morph） | 低 |
| 依赖 | 312 节点（31 widget 锁死） | 无需 312 |

B 出问题就改 `"engine": "A"`，零成本回滚。详见 `references\B路改造与回滚说明.md`。

**B 路三个特殊点**：节点输入名是中文；每段只挂 `appears` 里的人；采样器 `H3SeamlessChainSampler` 的 `output_node=False`（只吐 IMAGE/AUDIO/STRING/INT），**必须接 `CreateVideo`(228) → `SaveVideo`(191)，否则 ComfyUI 直接 400 `prompt_no_outputs`**。

注意这条输出链接到的是**单帧封面**，不是成片。真成片由采样器自己落在 `ComfyUI\output\h3_projects\<project_dir>\finals\final_*.mp4`（每段另有 `seg_*.mp4`），`run_ep.py` 已按这个路径收取。别去扫 `output\video\`，那里的 mp4 只有 1 帧。

### 单卡实例的设备回退（V2.5.2 · 只起一个实例时必须走）

**为什么加**：`gen_asset.py` 的 `DEFAULTS` 与导演台工作流节点 142 都把 clip 写死 `cuda:1`（双卡分摊）。只起 GPU0 一个实例（`--cuda-device 0`）时，ComfyUI 只暴露 `['cpu','cuda:0']`，`/prompt` 直接回：

```
HTTP 400 prompt_outputs_failed_validation
node_errors: {"142": value_not_in_list  device: 'cuda:1' not in ['cpu','cuda:0']}
```

一张图、一段视频都出不来，而且报错在提交阶段，前面三道锁、四道门全绿，容易误判成稿子问题。

**做法**：`gen_asset.py` 的 `resolve_devices(d)` 与 `run_ep.py` 的 `fix_devices(prompt)` 都在提交前查 `/object_info/CLIPLoaderMultiGPU` 的**可选 device 列表**（注意它在 `input.optional.device`，不在 `required` 里），不在列表就回退到第一个 `cuda:*`，并打印 `设备回退（本实例只看得见 [...]）：CLIPLoaderMultiGPU#142:cuda:1→cuda:0`。

工作流文件受指纹锁保护，**不许改源文件**，只能在内存里的 prompt 上改——`fix_devices` 就挂在 `build_api` / `build_api_b` 之后、落盘存档之前。

双卡双实例并行（每实例单卡、各自 `--cuda-device`）时这段不会触发（cuda:1 不在列表里就回退）；但**双卡 SP 单实例**（buqi 后端）必须按上面 V2.6.1 的强制锁定走，cuda:1 合法却会把实例打崩，别被「校验过了」骗过去。

### 批次切分：链式引导 vs 首帧驱动（V2.8.0 · 科普类必看）

**链式引导是有前提的**：`SequenceForge` 把上一段的末帧当下一段的引导帧（`guide_frames=22`），模型会强延续上一段的空间、人数与主体。这个前提是**一场戏连续拍**——一个房间、一桌人、说话不动窝。科普分期片不是这么走的：每 5 秒换一个构图（书页 → 书房 → 书墙 → 图鉴 → 灶台 → 树下），链式一接就把上一段的场景硬拖过来。EP01 二十七镜按 7 批链式跑了三轮，A 批五次重跑全漂：该是"纸签滑到右栏"出成"绒球特写"、该是"李时珍单人伏案"出成"两个主角同框"、该是"书墙抽格背影"出成"伏案写字"。改成 20 批（每批 1–3 段）一次全过。

**切批判据（按空间分，不按镜号顺序分）**：

| 相邻两镜的关系 | 处理 |
|---|---|
| 同一场景、动作连续（如 1-2-3 都在同一本摊开的书上） | 可同批，批内 ≤5 段 |
| 换场景 / 换主体 / 换时间（书页 → 书房 → 书墙） | **必须换批**，新批第一段吃不到上一段的引导帧 |
| 历史人物插入镜、图鉴特写镜、空镜道具 | 一律单段成批（`segments=1`）最稳 |

代价很小：单段批含启动约 30–80 秒，19 批跑完 27 镜总共 17 分钟，比链式反复返工省得多。

**首帧驱动（Keyframe-first）**：每个镜先出一张定版首帧图，出片时这一镜只挂这一张（`pics=[slot]`、`refs` 单槽、`as` 命名 `v16sNN.png`、`label` = `sNN`）。单段批里，首帧是唯一的构图真相，`desc` 只负责"从这张图开始怎么动"。这样换场景、换人数都不再靠模型猜。

**summary 必须中性（比 subject 过滤更早生效）**：`summary` 写 "The two characters and the historical figures act out…"，就算 subject 已按 `appears` 过滤、definition 里根本没有那两个主角，模型照样把两个主角画进每一段。summary 只写场景与事件，**不点任何主体名**：`The dandelion entry of an old herbal is acted out in a photorealistic miniature on a walnut desk.`

**`subject_definitions` 也要按 `appears` 过滤（V2.8.0 已修）**：`retention_analysis` 早就只列本段出场主体，`subject_definitions` 却一直全列——不出现的角色被逐字描述，模型就照描述画进来。`mk_prompt.py` 新增 `_used_subjects()`，`assemble_one` / `assemble` 都走它（Audio 恒留）。原型是本项目临时补丁，v2.8.0 收进脚本。

**拼接口径（V2.8.0 更正旧说法）**：`finals/seg_00N.mp4` 已经是完整段（124 或 141 帧，416×736、24fps），**不是"多 5 帧"**，不需要逐段 trim。直接按镜号 concat，再整体 `setpts` 拉齐到配音时长即可：

```
ffmpeg -f concat -safe 0 -i list.txt -i 配音.wav \
  -filter_complex "[0:v]setpts=<目标时长/实际总长>*PTS,fps=24,scale=416:736[v]" \
  -map "[v]" -map 1:a -c:v libx264 -crf 19 -c:a aac -b:a 192k -t <目标时长> out.mp4
```

EP01 实测：27 段合计 142.29 秒，配音 143.5927 秒，`setpts=1.009146` 慢 0.9%，观感无差。**配音先定稿，视频时长向配音对齐**；反过来剪音频会吃掉尾句。

**配音跨机交接**：配音在 vm 上生成、片子在本机算力机上拼，直接 scp 走不通。把定稿 wav 上传拿 CDN 链接，算力机 `curl` 下来再 `atempo` 复原（V5 = V4 × atempo 1.2），落盘后 `ffprobe` 核时长必须是 143.592744，对上了再拼。

### 产能基线：双卡实测（V2.10.5 · 别在启动参数上瞎加）

口径：生产脚本 `start_comfy_sp.sh`（`NCCL_P2P_LEVEL=NVL` / `MINIMAX_SP_DEVICES=0,1` / `H3_DECODE_UNLOAD=1` / `H3_DECODE_STACK=1`，pytorch attention），2×3090 sm86，固定 seed 同段同参连打。

| 口径 | 出片时长 | 热态采样 | 冷启 | 稳定性 |
|---|---|---|---|---|
| 1 段（416×736 / 3 步 / beta） | 5.17 s | 25.0–25.1 s | 34.4 s | 抖动 ±0.1 s |
| 3 段链式（736×416 / 372 帧 / 3 步） | 15.50 s | 78.7–79.3 s | 88.0 s | **连打 7 次零卡死** |

3 段口径热态极差只有 0.63 s（抖动 0.8%）。折算：**每 1 秒成片约 5.2 秒算力**（含解码与段间 VAE 换进换出，按实出 15.083 s 算）；一集 3 分钟（约 12 段）纯采样约 16 分钟。排期就按这个报，别再拿单次毛刺当基线——单次波动能到 33%，只有三连跑取中位才算数。

**大口径阶梯（V2.10.7 重测 · 同分镜同 seed，只改 `mp`）**：

| `mp` | 实出画布 | 像素 | 热态采样 | 相对基线 | 备注 |
|---|---|---|---|---|---|
| 0.30（基线） | 416×736 | 0.306 MP | 78.7 s | 1.00× | 生产默认 |
| 0.40 | 480×864 | 0.414 MP | 98.7 s | 1.25× | 线性段 |
| 0.44 | 512×896 | 0.459 MP | 107.7 / 108.0 s | 1.37× | |
| 0.45 | 512×928 | 0.475 MP | **110.76 s**（冷启 120.46） | 1.41× | V2.10.5 记的 148.0 是异常值，已复核 |
| 0.60 | 608×1056 | 0.642 MP | **149.05 s**（旧测 149.3） | 1.89× | |
| 1.032 | 768×1376 | 1.032 MP | **崩** | — | rank1 sp_worker 死，gloo 报 Connection closed by peer |

**没有拐点，是一条直线**。拟合 `t ≈ 4 + 226 × MP`（秒），`0.459 MP` 起每 MP 成本恒定在 233 s；`512×928` 相对 `512×896` 只多 2.8% 时间换 3.5% 像素，完全线性。**V2.10.5 说的「512×896 → 512×928 是一级台阶」是错的**——那个 148.0 s 是单点异常（今天同档复测 110.76 热 / 120.46 冷，关编译器 111.52 · 111.88，全部贴着直线）。`1.032 MP` 才是真墙，而且性质是 OOM 崩，不是变慢。

所以：

- **`mp 0.44 / 0.45` 都能用**，0.475 只比 0.44 多 3 秒，要那 3.5% 像素就上，别再当禁区。
- **`mp 0.60` 也可预期**（线性贵 35% 换 35% 像素），只是每集多花 8 分钟，看值不值。
- **`mp 1.032` 别碰**：不是慢，是 rank1 sp_worker 直接猝死。
- 要 1080p 级别的干净画面，正路仍是 416×736 出片 + ComfyUI 内 `RealESRGAN` 2× 超分，不是把 `mp` 往上抬。
- 改清晰度只认 `aspect` + `mp`：`width`/`height` 是旧版兼容位，日志会明说「改它们不生效」（想在 9:16 里卡 `512×896` 这种非标准档，直接写 `mp 0.44`，别去填宽高）。

**方法论教训（比数字重要）**：148.0 这个异常值当初是单跑一次就写进结论的，结果整条生产策略被它带偏了一版。以后凡是「拐点 / 台阶 / 突然变慢」，**必须三连跑复现**才算数，单点异常先当毛刺——这条和第八节开头「单次波动能到 33%」是同一件事。

三条负结论（都别做第二次）：

- **Comfy 编译器对我们零收益，别指望它**：0.47.0 默认就开着（`comfy-aimdo 0.6.2` 已装、`--disable-comfy-compiler` 是关闭开关），日志每轮打 `Comfy model compiler graph breaks: 1, rogues: 0`。实测同分镜同 seed：0.306 档 开 78.7 / 关 78.26；0.475 档 开 110.76 / 关 111.52 · 111.88——**全在 ±1% 内**。原因是它管的是显存分配与 CUDA graph 捕获，而我们的瓶颈是 19.5 GB 权重的换进换出；加上 H3 走自研 SP 补丁、每轮固定 1 处 graph break，编译器进不到采样核心。社区说的「5060 上 720p 从卡着不动变 43 秒/步」不适用于双卡 SP 链路。
- **`--use-ck-attention` 对 H3 零收益**：同段同 seed 三连跑，pytorch 25.04 / 25.02 s 对 ck 25.05 / 25.07 s，差 <0.4%；冷启 34.41 对 34.34。原因是 H3 走自研 SP 补丁（日志 208 patches attached），ComfyUI 层的注意力开关进不到采样核心。`--use-sage-attention` 同理大概率无效，**只有旁路节点 240**（`MiniMaxH3MemoryEfficientSageAttentionPatch`，当前 mode=4 旁路）那条路才可能真生效；而本机无 nvcc、无 sudo、torch 2.13+cu130，节点 240 在 `_cuda_archs is None` 时直接 `raise RuntimeError` 且无降级回退，这条路当前走不通。论坛 3080 上 SageAttention +20~25% 的收益，在这台机器上拿不到。
- **加实验开关会引入卡死**：`--use-ck-attention` 与 `--vram-headroom 1` 两个实例都出现过「第三段卡死」（GPU0 100% / GPU1 0% / 日志零增长 / 等 4 分钟不动）；换回生产脚本连打 7 次零复现。卡住时现场实测：rank0 主线程卡 `ep_poll`、rank1 卡 `futex`、SP 套接字双向队列都是 0/0 —— **不是 NCCL 通信死锁，是 Python 层在等一个永远不会来的指令**。所以「3 段批次不稳」这个旧结论要改写成「加实验开关才不稳」。

抓卡死的现成工具：`hang_watch.sh`（日志 160 秒不涨且 `run_ep.py` 还在跑 → 存 `nvidia-smi` / 进程 / 日志尾，再 `kill -ABRT` 双 rank 让 faulthandler 打全线程栈）。前提是 ComfyUI 用 `PYTHONFAULTHANDLER=1` 起。`py-spy` 在本机被 `ptrace_scope` 挡住（`Permission Denied`），不事先装好也抓不到栈。

### 帧数账：链式只有首段带 +5（V2.10.4 · 写分镜前必读）

H3 的帧网格是 17k+5（5/22/39/…/124=17×7+5，仍是**提交**给每段的口径）。但链式续拍**不按每段 17k+5 产出**：

- **首段**真出 17k+5（124 帧）。
- **第 2 段起每段少 5 帧**，实出 17k（119 帧）——接缝那 5 帧被上一段尾巴占掉，不再重复输出。
- 所以整片 = **17kn+5**，不是 n×(17k+5)。3 段 k=7 → **362 帧 = 15.083 秒**，372 帧 / 15.50 秒是错账。

实测覆盖（2026-12-20 复核历史 run，每批都一致）：`ea33_c/d/e/f`（提交 124 → 124·119·119·119·119）、`ea33_g`（提交 141 → 141·136·136）、`ep01_p1_b/c`（提交 175 → 175·170×4）、`jzs30`（提交 192 → 192·187·187）。规律是每过一条接缝固定掉 5 帧，与分辨率、步数、段数无关。

写分镜时的落账：

- 按「首段 17k+5 + 其余每段 17k」算总时长，`validate_storyboard.py` 仍按 17k+5 校单段（那是提交口径，别改）。
- `run_ep.py` 提交计划现在同时打印「请求帧 / 实出帧」，两者都看，别只信请求帧。
- `h3qc.py` 的 T1 判据已改成 **17kn+5**（`(帧数−5) % 17 == 0` 且 `(帧数−5)/17` 能被段数整除，首段 ≥124），不再按「总帧 / 段数 = 17k+5」判，旧判据会把每一部片子都判成不过。
- 时长/算力折算改按实出秒数：3 段 78.7 s ÷ 15.083 s ≈ **每 1 秒成片 5.2 秒算力**（原来 5.1 是按 15.50 秒算的，差 2%）。

---

## 九、P6 后端质检（第二道检验）

**这一层查的是"画面对不对"，前端查不出来。**

三道自动检验在外，还补一道**真运动**：动作镜（打斗、跑、挥、抓）抽帧看是站桩还是真动，`gate.py motion` 给数——

```powershell
& $PY "$S\scripts\gate.py" motion "$P\成片\EP01-P1-mix_00001_.mp4"
```

判据：256×144 灰度、6fps，**帧差中位数 ≥5.0 才算动了**；<3.0 直接判废（站桩、慢镜、一张静图糊弄），3.0–5.0 回看是不是一镜塞了两件事或机位太远。这条不替代抽帧看图，只把「明明没动却报成功」挡在交付外面。

`run_ep.py` 自动跑 `h3qc.py`：

```
每段帧数 17k+5      分辨率 32 倍数       响度 −14±1 LUFS
真峰 ≤ −1 dBTP      接缝无叠影（清晰度 ≥ 邻帧 65%）
```

再人工过四件事：**台词、身份、人数、手与道具结构**。

### ffprobe 怎么定位（V2.6.2 · 算力机跑 Linux 才暴露）

`h3qc.py` 与 `qc_semantic.py` 原来把 ffmpeg/ffprobe 写死成 `D:\comfyui_V10.3_整合版（绘世）\.ext\Library\bin\ffprobe.exe`，一到 Linux 算力机就是 `FileNotFoundError: ...ffprobe.exe`，质检当场崩，`run_ep.py` 又只是 `subprocess.run` 不检查返回码，于是「片子出来了」和「片子过了质检」被混成一件事。

现在的解析顺序：`WINLY_FFPROBE` / `WINLY_FFMPEG` → `PATH` 里的 `ffprobe`/`ffmpeg` → 绘世自带老路径 → 都没有就明确退出并提示（`sudo apt install ffmpeg`）。算力机（Ubuntu）已装 ffmpeg 6.1.1，`/usr/bin/ffprobe` 直接被 PATH 命中，不用设环境变量。

**8 段实跑质检结果（V2.6.2 · 58.33 s / 1400 帧）**

| 项 | 结果 |
|---|---|
| T1 帧数 | 过，175.00 帧/段 |
| T2 分辨率 | 过，736×416 |
| T3 音轨 | 过，aac |
| T4 响度 | 过，−14.33 LUFS（LRA 23.6） |
| **T5 真峰** | **不过，0.71 dBTP（要求 ≤ −1）** |
| T6/T7 黑帧/定格 | 过，0 段 |
| T8 接缝 | 过，7 条全平滑（帧差 0.004–0.029，清晰度 0.94–1.16） |

结论：画面侧全过，**唯一硬伤是音频真峰超标 1.7 dB**。buqi 后端出的音轨是模型自生成，8 段缝合后峰位叠加，不能直接交付。

### 流程内限峰（V2.6.3 · 把 T5 这条硬伤关在流程里）

先查了算力机 ComfyUI 全部 87 个音频相关节点（`/object_info` 按 audio/limit/loud/normal/gain/volume 过滤）：**没有真峰值限幅节点**。最接近的三个都不合用——`AudioAdjustVolume` 只有整体增益（压峰会削掉整条响度，T4 反而不过）、`VeedCleanAudioNode` 是降噪（strength/loudness 两个参数不动峰）、`ByteDanceSeedAudio15*` 会重新生成音轨。为一个限峰去装第三方自定义节点，等于给「导演台接管 + 双卡 SP」这条已经跑通的生产线再挂一个外部依赖。

所以定在 **`run_ep.py` 内置自动限峰**：出片拿到产物后、跑质检前，用系统 ffmpeg 走 `alimiter`，视频流 `-c:v copy` 不重编码（58 s 片 1.7 s 完成），音频 `aac 192k`。配置项 `audio_limit_db`（默认 `-2.0`，设 `0` 关闭）。限峰后再进 `h3qc.py`，因此台账是对**交付件**的检查，不是对中间件的检查。

**实测（58.33 s / 1400 帧 8 段片，同一素材两种限幅值）**

| 限幅 | T4 响度 | T5 真峰 | 判断 |
|---|---|---|---|
| 原片 | −14.33 LUFS | **+0.71 dBTP** | 超标 1.71 dB |
| `-1.5 dB`（0.841） | −14.66 LUFS | −1.03 dBTP | 过，但只余 0.03 dB |
| `-2.0 dB`（0.794） | −14.88 LUFS | −1.52 dBTP | 过，余 0.52 dB ← **默认取这个** |

为什么要多留 0.5 dB：限幅后要过一遍 aac 重编码，峰位会往上回弹（`-1.5 dB` 限幅实收 −1.03，回弹 0.47 dB）。`-2.0 dB` 是回弹后仍留半 dB 余量的最小值，响度只掉 0.55 LUFS，还在 −14±1 窗口内。

限峰只削峰不改结构：视频流不重编码（画面与接缝零损失，T8 帧差仍是 0.004–0.029），音频限幅器 `level=disabled` 不做自动电平，不会把响度拉回 0 dB。

### 固定限幅改成「先量后修」（V2.6.4 · 2.6.3 的 −2 dB 会踩 T4）

V2.6.3 那一版是固定 −2 dB 限幅，当天晚上用真生产链路复跑 8 段时立刻暴露短板：**同一套参数，音轨响度会漂**。那一轮 raw 测出来 I=−14.9 LUFS，限完变 −15.21，T4（−14±1）直接挂；峰倒是压住了（−1.92 dBTP）。也就是说「固定扣 dB」同时在管两件互相打架的事——峰要压、响度要抬，扣多了响度掉出窗口，扣少了峰压不住。

现改成 `limit_peak()` 里先量后修：

1. `ffmpeg -af ebur128=peak=true` 量整条片的积分响度 I 与真峰 TPK；
2. 增益 = `audio_target_lufs`（默认 −14）− I，钳在 ±6 dB；
3. 滤镜链 `volume=<gain>dB,alimiter=limit=0.8414:level=disabled` 一次过，视频流照旧 `-c:v copy`。

真片实测（raw I=−14.9 / TPK=−0.1 dBFS）：增益 +0.90 dB 再限 −1.5 dB，出来 **−14.45 LUFS、−1.37 dBTP**，T4/T5 同时过，且峰留 0.5 dB 余量给 aac 回弹。对比之下，`-af loudnorm=I=-14:TP=-1.5` 一次动态归一化那版实测 −15.36 LUFS / −0.67 dBTP，两项全挂——动态模式在大 LRA 的片子上不准，不要用。

配置项：`audio_target_lufs` / `audio_peak_db` / `audio_fix`（false 关闭）。

### 视频 VAE 换 int8（V2.6.5 · 解码快 35%）

解码是 buqi 链路的第二块成本（8 段 170 s，仅次于采样）。ComfyUI 0.36.0 起给 int8 权重换了更快的解码核，只换 `135 VAELoader` 的文件即可，采样与工作流结构都不用动：

```json
"video_vae": "minimax_h3_video_vae_int8_convrot.safetensors"
```

实测（2×10 s 基准，736×416，3 步 beta/euler，cache=Off，同 seed）：

| 视频 VAE | 312 采样 | 344 解码 | 整条 |
|---|---|---|---|
| fp16 | 59.30 s | 22.88 s | 80.24 s |
| int8（首跑） | 57.78 s | 15.16 s | 78.1 s |
| int8（复跑） | 52.22 s | 14.91 s | 72.0 s |

解码 **22.88 → 14.9 s（−34.9%，约 1.5 倍）**，整条 80.24 → 72.0 s，每 1 秒视频 4.01 → **3.60 s**。按 8 段等比折算，解码 170 s 约降到 113 s，整条 426.9 s 约到 370 s。

画质：抽帧对比（3 s / 15 s）肉眼一致，只有倒影与雾的细节微差；整片 PSNR 29.1 dB 是两次独立采样的对比，SP 双卡本身非确定，不能当纯解码掉质证据。

注意项：`video_vae` 只在 `backend=buqi` 的生产配置里生效（留空则沿用工作流里 135 节点写的文件；2.6.8 起 135 已是 Sol int8）；ComfyUI 必须 0.36.0+，低于该版本 int8 VAE 反而更慢。

### 再上 Sol-H3-VAE（V2.6.6 · 蒸馏解码器，2 段 6.58 s）

同一仓库还有 NVIDIA Efficient-Large-Model 的蒸馏解码器 Sol-H3-VAE（24 层非因果、整帧解码），ComfyUI 0.43.1+ 核心已能直接用普通 `VAELoader` 打开：

```json
"video_vae": "minimax_h3_sol_vae_int8_convrot.safetensors"
```

实测（同为 2×10 s 基准）：

| 视频 VAE | 2 段解码 | 8 段解码 | 8 段整条 |
|---|---|---|---|
| fp16 | 22.88 s | 158.7 s | 421–426.9 s |
| int8 | 14.91 s | 148.2 s | 415.3 s |
| **Sol int8** | **6.58 s** | **118.5 s** | **372.7 s** |

8 段真片（58.336 s / 1400 帧）**T1–T8 全过**：帧数 175/段未变、响度 −14.59 LUFS、真峰 −1.34 dBTP、7 条接缝帧差 0.004–0.069 平滑。整条 426.9 → **372.7 s**，每 1 秒视频 7.32 → **6.39 s**。

关键观察：2 段解码 Sol 是 int8 的 2.3 倍快，但拉到 8 段只快 20%（118.5 vs 148.2，每段 14.8 s）——**8 段解码的真实瓶颈不是解码核，而是段间 VAE 反复换进换出**，这一块约 60 s 还没吃掉。下一步该往「VAE 常驻 + 分段解码」方向动，而不是继续换解码器。

### 解码前卸载 + 分组批量解码（V2.6.7 · 8 段解码 118.5→19.2 s）

Continuum 的 `H3DecodeCacheHelper`（344）自带两个提速开关，默认都是关的，启动时用环境变量打开即可，不用改工作流：

```bash
export H3_DECODE_UNLOAD=1   # 进节点先把常驻权重请出显存（采样已结束，UNET 不再需要）
export H3_DECODE_STACK=1    # 按 latent 长度分组，一次 VAE 调用解多段
```

实测阶梯（同分镜同参数，8 段真片 1400 帧）：

| 8 段 | 312 采样 | 344 解码 | 整条 | 每 1 秒视频 |
|---|---|---|---|---|
| Sol VAE，什么都不开 | 242.95 s | 118.52 s | 372.69 s | 6.39 s |
| + `H3_DECODE_UNLOAD=1` | 246.94 s | 95.37 s | 357.8 s | 6.13 s |
| + `H3_DECODE_STACK=1` | 252.04 s | **19.24 s** | **285.4 s** | **4.89 s** |

卸载本身只花 0.05 s（只放引用、不搬权重），是纯赚。分组批量解码把「每段固定开销」彻底摊掉：2 段基准每公里 0.0137 s/帧，8 段批量后 0.0127 s/帧，已经追平。

**踩过的坑（V2.6.7 修）**：`H3_DECODE_STACK` 原实现把所有段 padding 到最长 latent 再拼一个 batch，解码回来是 1672 个单帧行、还会多出 padding 帧，装配器直接抛 `ValueError: decoded chunk counts do not match assembly_plan`。已改成**按 latent 长度分组**（同长才拼），每组 `总帧数 // 段数` 切回各段，不做任何 padding：T=52→175、T=57→192、T=62→209 各自还原，装配后仍 175/段。

注意：这两个开关要 ComfyUI 重启才生效（环境变量在启动时读），SP 组按 (world_size, unet 名, dtype, devices) 锁定，换 unet 必须重启；SP 卡死切勿 `kill -9`，只能重启整机。

音轨侧：`H3_DECODE_STACK` 不影响音频解码，但同一分镜不同 take 的原始响度会漂（本次 −15.20 LUFS 差 0.2 掉出 −14±1），「先量后修」照旧，必要时补 +1~1.5 dB 再 `alimiter` 收峰。

### 段界台阶与色度漂移（V2.10.6 · 帧差法会漏）

论坛（lcz.me/topic/3732）有人做 128 秒 / 10 段 latent 续接实测：**53.4 秒处接缝的亮度一帧内掉 6.09、边缘能量掉一半，但那一帧的帧间差只有 3.70，低于全片均值 3.87**。也就是说，只盯帧差尖峰的质检，对这种坏缝必然漏检——我们原来的 T8 正是这一类。

所以 `h3qc.py` 加了三项（默认开扫，`--no-scan` 关）：

| 项 | 判据 | 判决 |
|---|---|---|
| T9 段界台阶 | 给定 `--seams`，在段界 ±2 帧内取最重一帧，算 **台阶 ÷ 邻域 36 帧台阶中位**，亮度 / 边缘能量 / 色度三轴分算 | 任一轴 ≥3.0 倍且台阶过绝对下限 → **不过** |
| T10 段界外硬断点 | 全片扫，需 **≥2 轴同时**超 6 倍且台阶够大（单轴多是运动，不算） | 只做提示：可能是镜内跳场 / 跳镜，人眼确认 |
| T11 色度累积漂移 | 按 1 秒聚合 U/V 均值，找同方向连续偏离全片中位 ≥8 秒的段 | 只做提示（场景本身换色也会触发） |

绝对下限：亮度 3.0 码值、边缘能量 2.5、色度 1.5。低于这个数人眼看不出来——极静画面里 2 个码值也能算出 7 倍比值，1.8 的边缘能量能算出 4.9 倍，全是噪声。标定就是这么来的：10.13 s 那道缝 E 只有 1.83（×4.9），画面验收过、T8 也判平滑，所以下限必须压在 2.5 以上。

**为什么要「段界」和「段界外」分开判**：单帧尖峰对运动同样敏感。同一段慢镜头里一只手入画，亮度也能跳 20 倍；但那种跳是内容变化，不是 latent 接缝。把已知段界单独拎出来判，才可能做到「段界零误报、坏缝不漏」。

**实测（362 帧 / 3 段 / 416×736，`ab_pt` 基准片）**

| 素材 | 5.16 s 段界 | 结论 |
|---|---|---|
| 干净片 | Y×7.0（台阶 2.07）E×1.8（0.83）C×0.4（0.04） | T9 过（台阶没过 3.0 下限）、T10 0 处 |
| 干净片 10.13 s（按实出帧算的第二道缝） | Y×7.8（1.76）E×4.9（1.83）C×2.3（0.22） | T9 过（E 没过 2.5 下限） |
| 人工坏缝（5.16–5.35 s 压暗 6% + `gblur sigma=2.5`） | Y×48.8（14.07）E×24.3（11.30） | T9 不过 |

**段界必须按实出帧算**：`run_ep.py` 原来按「请求秒数」累加段界，链式第 2 段起实出少 5 帧，第二道缝就偏 0.21 s，判据直接看错帧。现已改成首段 `17k+5`、其余 `17k` 累加（`ab_pt` 3 段：5.17 s / 10.13 s，不是 5.17 / 10.33）。

**一条负结论**：先试过「段界前后各 18 帧中位差」当台阶，抓不到——4 帧的短缝只占 18 帧窗口的 4/18，中位数根本不动（干净片和坏缝都是 0 处）。短缝只能靠单帧台阶比，不能靠电平差。

**配套动作**：latent 链式会让上一段的色偏被下一段继承（同帖 54 s–1:44 有一片横跨 5 段的粉调，重跑单段修不掉）。我们一集 12 段且靠 latent 续接，**每 3–4 段做一次色度基准校准**，或换干净锚点重挂；T11 只负责把它标出来。

`--fl2va`：FL2VA 到达 `last_frame` 后末尾约 1 秒是模型必静，加了 `--fl2va` 后片尾 1.6 秒内的定格记成 T7b 提示、不算 T7 失败。收尾镜老在 T7 挂，就是这条。

### 判据自身的两个坑（V2.10.8，0.475 整集实跑踩出来）

**坑一：分辨率是硬编码猜出来的，换档就全盲。** `h3qc.py` 的 `frame_stats()` 与 `frame_diff_at()` 原来靠「灰度裸帧字节数 ÷ 候选高度列表（416/352/704/1088/384/480/544/720/1080）」反推宽高。512×928 的灰度帧是 475136 字节，一个候选都匹配不上 → 返回 None → **T8 全部接缝打印「帧差 0.000 清晰 -1.00 测不到」，T9 照常出数**，看上去像「没有叠影」，实际是没测。现在改成 `probe_dims()`：先 `ffprobe -show_entries stream=width,height`，字节数对得上才用，对不上再退回猜（候选里补了 928/736）。**换任何新档位前，先看一眼 T8 是不是在报「测不到」。**

**坑二：T9 会把剪辑硬切当坏缝。** 整集是 31 个独立块拼的，故事转场就是硬切。同一批缝在 T8 里是「帧差 0.21–0.37、裁切干净」的正常跳切，在 T9 里却因为亮度台阶 3.9–55.9 码值被判不过（4.83 s Y×231.9、16.10 s Y×41.0、20.93 s Y×12.4、26.40 s Y×240.1）。**T9 是给 latent 续接写的，不是给剪辑点写的**：判据应联动——T8 已判「硬切/跳切（diff>0.15）」的缝，T9 只记录读数、不计失败。

**坑三（待办）**：`T1` 的 `17kn+5` 网格只对链式续拍成立。31 块各自独立渲染再拼时总帧数 3915，除不尽 17，必然判不过。需要给 `h3qc.py` 加 `--blocks` 模式（只核「总帧 ≈ 时长×fps」）。

### 整集 0.475 实跑账（V2.10.8）

| 项 | 数 |
|---|---|
| 规模 | 31 段 / 14 个配置批次 / 163.157 秒 / 512×928 |
| 墙钟 | 22:05:38 → 22:32:05，**26 分 27 秒**（含每次提交的校稿与质检） |
| 单批 `Prompt executed` | 78–190 s（1 段 41.98 s 含冷启 stage；多段批次按段线性涨） |
| 折每段 | **34–45 s**；对照 0.306 的 26 s/段，约 **+35–50%** |
| 失败 | 0 次（首轮曾遇 1 次 rank1 worker 猝死 + gloo 断连，重启实例 + 加重试后 13/13 一次过） |

**两条拼装规矩**（整集不是一条链，是 31 块拼的）：

- 块时长对不上时**拉慢不补帧**：目标 > 实际就 `setpts=(目标/实际)*PTS`，目标 ≤ 实际就截断——这是老 `norm31.py` 的规则，照抄才不会少 12 秒（我第一次直接 `-t` 截断，163 秒变 150.7 秒）。
- 只比画面时**音轨沿用上一版整轨**（`-map 0:v -map 1:a -shortest`），A/B 就只剩画面一个变量。

**一个必须记住的副作用**：同 seed、同分镜、只把 `mp` 从 0.30 提到 0.45，**构图会漂**（同镜头第 1 秒，人物进出画、机位微移）。所以「升清晰度」等于**重摇一次**，不能指望它复现 416 的那一版构图，也不能拿它去修某一帧的细节。

### 语义核对表（V2.4.3 · 技术检过了不算过）

技术检 11 项全是信号层：帧数、分辨率、响度、真峰、黑帧、定格、接缝差异、段界台阶、段界外断点、色度漂移。**画面里吉他只剩琴头、凭空多一只手，它一律给满分**——这两条都是语义错，不在它的量纲里。

所以成片后必须跑一次 `qc_semantic.py`（`run_ep.py` 已自动调用）：

```powershell
& $PY "$S\scripts\qc_semantic.py" 成片.mp4 --json 分镜.json --out 成片\_核对
```

它做两件事，不做第三件：

- 按段抽 **3 帧**（段首 / 段中 / 段尾），拼成 `semantic_sheet.jpg`，一张表看完
- 生成 `semantic_checklist.txt`，每段只问三件事：**① 该有的道具在不在、整件有没有出框 ② 画面里有几只手指几条手臂、每条手臂接不接在肩上 ③ 人数对不对**
- **它不做自动判定**：语义判断给不出可靠退出码，假装能判就是假绿灯

**这张表不看，就不许说成片过了。** 三问的来源写在清单末尾：13 秒缺琴身、47 秒第三只手，都是技术检满分、画面全错的例子。

响度 `loudnorm=I=-14:TP=-1:LRA=11`，单遍会超峰，**必须两遍**（第二遍 `linear=true`，必要时补 `alimiter=limit=0.891`）。

**出了问题回 P3 改 JSON，不回 P1 改剧本。** 只有"这场戏本身不成立"才回 P1。

---

### 抽帧自查：三类硬伤怎么归属（V2.9.0 · 首帧错 / 出片漂 / 后期救）

出片脚本报 success 不代表画面成立。每段抽 **3 帧**（0.3 秒 / 中点 / 末前 0.5 秒）拼一张长图逐镜过，
每一处不对先判它属于哪一类，**归属判错，后面全是白工**：

| 类别 | 判据 | 处理 |
|---|---|---|
| **首帧就错** | 定版首帧 PNG 本身画错（花型、结构、比例、多余的人/手） | 改 `desc` 救不回来，**必须重出首帧**，再整批重跑该镜所在批 |
| **首帧对、片中漂** | 首帧没问题，5 秒里主体被替换 / 挪位 / 变形 / 环境被补 | 改 `desc` 里的一个具体"许可"（见下「出片期漂移四型」），重跑单镜批 |
| **首帧对、只多细节** | 例如书页自己长出满屏汉字 | 无解，进**后期清单**：压暗 / 虚焦 / 蒙版 / 花字，别在提示词里死磕 |

**首帧三次法则**：同一镜改描述 **3 次仍不成立**，就判定为模型先验压制，**停手改字**，换手段——
① 换参考图（拿真实照片当 `reference` 走图生图）；② 换机位（正面怼不出来的就改侧面 / 俯拍）；
③ 换叙事（这个知识点不靠这一镜讲，交给旁白和后期图解）。第四次改字是纯浪费。

#### 首帧高频五坑

1. **植物形态**：H3 对"蒲公英黄花"必出重瓣菊形（向日葵/非洲菊），对花葶必加竹节；
   浆珠在 5 秒里会被拉成一根白柱（像挤奶油）。
   → 写"只有一层、数得清二十来片、整朵花的厚度只有一片花瓣那么薄"；写"这根茎通体没有节、粗细一致"；
   写"浆珠悬在断口**不动**，只有表面微颤"（别给"流下来"的许可）。
2. **印章 / 贴片**：写"朱印 / 印章"必出红色贴纸一块，浮在纸面上。
   → 弃掉"印"字，改成"一道毛笔画的朱红细线把一栏界出来"（朱丝栏），红在纤维里、同平面。
3. **容器比例**：碗 / 碟会出得比人大，角色被塞进碗里站着。
   → 写死尺寸对比（"碗身只有少年半个身高那么高"）+ 写死位置（"他站在碗旁边的桌面上、不在碗里"）。
4. **双段句式**：一句里写"先是手部特写……镜头拉开，露出他坐着……"，模型会**把两段都画进一张图**，
   那只手就变成画外伸进来的无主巨手（`P-04` 的变体）。
   → 一镜一状态，特写和全景分开成两镜；确实要手就挂 `<Subject n>`。
5. **手**：任何"一只手从右侧伸进来做某事"，出片后极易长成两只、或无躯干的手。
   → 直接删手，用物件动作代替（"木杵斜插在臼里、杵头裹着绿糊，麻布上有一片抹开的绿糊"）。

#### 出片期漂移四型

| 症状 | 成因 | 改法 |
|---|---|---|
| 桌面场景跑成户外草丛 | 首帧桌面留白太多，镜头一动模型就补环境 | 首帧把桌面/书页填满画框；desc 写"画面里看不到任何植物" |
| 主角被人顶替（历史人物镜里主角消失、背景挑担人成了主体） | 多人同框 + 半透明剪影 / 背影，模型自己换主角 | 删掉剪影和背影，**一镜一主角**；回忆叠化交给剪映 |
| 角色被挪进容器（碗、碟、筐） | 首帧在容器旁边，运镜给了"进去"的空间 | desc 写死"站在桌面、不在碗里"，容器往后推一档 |
| 物体流体化（浆珠、汁液、蒸汽拉成长条） | 这类名词自带"流动"先验 | 写"悬着不动""只有表面微颤"，必要时改成静态名词（浆珠→断口上的白芯） |

#### 交付前的抽帧动作

```
qc27.py   → 27 段各 3 帧，拼 qc_01-09 / qc_10-18 / qc_19-27 三张长图
mid11.py  → 只挑改过的镜，取中点 1 帧横排，一眼对比改前改后
```

抽帧图看完，把"改不动、只能后期"的项写成**后期清单**（字幕、花字、压暗、裁切、叠化），
和这一版的成片一起交，别让它们悄悄留在片子里当"没问题"。

## 十、项目目录

```
<作品根>\
├─ 剧本\             EP01.md、EP01-P1-琴行-v3.json、assets.json
├─ 资产卡\_refs\     C01-主角-H3.png、S01-琴行-H3.png
├─ _台账\            立项锁.md、runs\（提交存档）、assets\
│   └─ gate\         stage_ledger.json、host_profile.json、workflow/keyframe/batch 台账、ratio.json
└─ 成片\             EP01-P1-mix_00001_.mp4、_核对\（语义核对表 + 三问清单）
```

**存档目录不再是固定的 `h3_projects\ep01_v9`**（V2.4.2）：每次出片自动用 `<project_dir>_<时间戳>`，旧的不会被复用。

工具不知道任何作品的存在。作品根由 `--project` 传，或在配置里写 `project_root`。
目录不合这套约定时，用配置里 `refs_dir` / `storyboard_dir` / `ledger_dir` 覆盖。

**skill 真实路径（本机）**：

```
$env:LOCALAPPDATA\Doubao\User Data\Default\.doubao\agent_mode\workspace\.user_skills\winly-drama
```

---

## 十一、实战教训（换集前先读）

| 症状 | 真实原因 | 处理 |
|---|---|---|
| 模型自己加台词、加人 | 六段式字数低于下限 | 补到 146 词以上，长复合句少句号 |
| 一个镜头里两个人 | 不定指 `a student` / 全局挂人像 | 只用 `<Subject N>`；按 `appears` 分段挂图 |
| 人脸漂移 | `<Subject N>` 编号跨段变了，或 `retention` 没写具体特征 | 全链同一编号，retention 写脸型发型衣服 |
| 段缝叠影 | 末帧图像重画 | 换 B 引擎 |
| 对白被吞 | 台词粘成串、单段超 3 句、称呼词跑音 | 单段 ≤3 句，短句 ≤7 字 |
| 声音偏小 | 单遍 loudnorm 未达标 | 两遍，第二遍 `linear=true` |
| **整件道具在切镜后消失（吉他只剩琴头，学生空手还在被调弦）** | 道具从没立过卡：没有 `props`、没有 `appears`、没有参考图；cut 只写"弦钮 + 木纹"的细节句，模型自动推成极近特写，全尺寸道具必然出框 | 立 `props` 卡（desc 写死零件与颜色）+ 写 `hold`（谁持·用什么部位·在哪）+ 每段 `appears` 带上 + cut 写 `size` |
| **凭空长出一只不带躯干的手 / 六指 / 三只手** | 手部特写句和 `<Subject n>` 隔着一句台词，模型接不住那个 `His`，就自己造了一只属于"没人"的手 | `P-04`：`</d>` 之后换指代时必须重写 `<Subject n>`；summary 的 `cast_guard` 锁"每条手臂都接在肩上" |
| 道具结构错 | 没写死结构 | 正文写明构件数量，如"两侧各三钮、共六钮" |
| 提交报节点未注册 | ComfyUI 没重启 | 重启后等 60 秒再查 `/object_info` |
| 找不到成片 | B 节点没有输出节点 | 采样器 `output_node=False`，必须接 `CreateVideo`→`SaveVideo`；成片在 `output\video\` |
| 提交报 HTTP 400 `prompt_no_outputs` | API prompt 里没有 `output_node=True` 的节点 | 同上，补 228/191 输出链；加载器 + 采样器不算输出 |
| 出的片只有 1 帧 / 0.04 秒 | 把采样器的 IMAGE 输出当成成片序列接了 `CreateVideo` | 那只是封面。真成片在 `output\h3_projects\<project_dir>\finals\final_*.mp4` |
| 成片比设定短（58.3→57.1 秒） | 采样器按 170 帧/段落，不是 175；引导帧参与内部拼接 | Draft 阶段可接受；要精确时长按实测帧数回算 `seconds` |
| 脸和片子对不上 | 资产图用了别的模型 | 用 `gen_asset.py`，同一套 H3 权重 |
| 分镜稿和 JSON 不一致 | 手改了 md | md 是渲染产物，只改 JSON |
| 报 `W_BEAT_DENSE`，想拆段解决 | 以为"拆镜"等于"拆段" | 拆段必撞 `H-02` 下限（≥124 帧 / 5.167 秒），7.292 秒拆两段物理上不可能；改用段内 `cuts` |
| 报 `W_NEG_CN` 但正文找不到否定词 | 台词里有"怪不得 / 恨不得 / 巴不得 / 舍不得"，`不得` 命中官方正则 | 已知误报，可放行；要清零就把台词换成同义说法 |
| 提交后段内看不到切点 | 在 `desc` 里手写了 `[Shot 1]`，或把切点写成段落级 | `desc` 只写第 1 镜正文，切点全部放进 `cuts[]` |
| **琴房里出现卷闸和红招牌** | **场景卡自己就是街景**——提示词原文写着 `half-lowered corrugated metal roller shutter`、`the shop's faded metal sign`。分镜 `desc` 写得再内景，参考图是街景，模型就服从参考图 | 资产层改，不是改 prompt：给场景卡补 `place/view/must_have/must_not_have`，`check_scene.py` 过一遍，再走 `gen_asset.py` 重出。分镜 `desc` 里也别写禁物 |
| 场景卡用错模型（招牌中文镜像乱码） | 该卡走的是 `CheckpointLoaderSimpleMultiGPU` + SDXL 写实模型 + `STAssetSheet`，不是 H3 | 场景卡一律 `gen_asset.py` 出，别混别的管线 |
| 提示词写满了 `no text / no watermark` 还是出乱码 | H3 生图负向分支被 `ConditioningZeroOut` 清零，等于没有负向提示词 | 删掉否定句，用正面句写干净；禁物交给 `must_not_have` 拦 |
| **段 2 起站位/朝向整体漂** | 段 2 的方位是相对**本段画面**写的，不是相对房间；且没有 `blocking` 就没有共同参照 | 顶层写 `blocking` 五方位，段内只绑固定物；`H-07` 会拦 |
| **上一段结尾手里拿的东西下一段没了 / 换手了** | 只靠回忆上一段正文，`hands` 没落纸 | 段 2 起写 `handoff.hands`（左右手各拿什么，空手写空手）；`H-08` 会拦 |
| **同一件道具在桌上一个、手里又一个** | 两件道具共用一张卡，或一件道具建了两张卡 | 单实例锁：一物一卡一 key，`check_scene.py` 查 key/file 重复 |
| **反打镜头里房间像换了一间** | 单张场景卡只拍到一面墙，背面是盲区 | 需要反打的场景加 `reverse`（160°~180°，同焦段同光向），空镜、无人物 |
| 道具图上多出一只手（片里也跟着多手） | 道具提示词里写了 `held in his hand` / `fingers on the neck` | 道具图只写物件本身；`check_scene.py` 报人/手即 E |
| **`run_ep --dry-run` 报全绿，而稿子明明缺 `handoff`** | 校验 A 跑的是**作品目录里的旧副本**（`剧本\原著版\validate_storyboard.py`），不是 skill 的脚本 | 2.4.1 已固定用 `scripts\validate_storyboard.py`；作品目录里那份旧副本删掉，别再留 |
| 单跑 `validate_storyboard.py` 报「可以提交」，字数/声景/配乐其实没查 | v3 分支原来把官方 8 项甩给 `mk_prompt`，自己照样按 `errs==0` 报绿 | 2.4.1 已在同一进程里代跑官方 8 项；跑不起来时退出码 3，不算绿 |
| 图都出完了才发现"分镜挂了 4 张、配置只有 3 条" | 槽位一致性原先要到 `run_ep.prep_refs` 才查 | `check_scene.py` 的 L4（带 `--config`）在 P4 就拦 |
| **重跑只用 5 分钟就报 success，画面却是旧的** | 采样器认了同名存档目录里的 `seg_*.pt` / `finals\seg_*.mp4` 缓存，只重拼 final，段文件 mtime 没变 | 2.4.2 每次自动用 `<project_dir>_<时间戳>` 独占目录，出片后回读段文件 mtime，旧了报退出码 4；要续跑加 `--resume` |
| **参考图是干净内景，片里还是冒卷帘门/招牌** | `blocking` 只进了校验，没进提示词；房间只靠 subject 定义一句模糊描述，模型按"临街琴行"先验自搭 | 2.4.2 `build_room_anchor()` 把五方位编译成一句房间锚插进每段 `detailed_description`；同时把墙面写成"四面闭合、转角不断"的正面句 |
| **一个段里镜头推近了，主体就被裁掉一半（吉他只剩琴头）** | 段内从全身收到近景这件事提示词里一个字没有，模型自己决定裁到哪；也就是"只有静态画面，没有变化过程" | 2.5.0 给每段写 `size`（首镜景别），`build_framing_change()` 自动生成「The frame starts on … and tightens to …」整句；缺段级 `size` 报 `P-07` |
| **切镜第一句用 `His` / `He` 开头，人就长歪、手凭空出现** | 模型把每个 `Shot` 当冷启动，代词和"同一个人"它接不住 | 2.5.0 `P-06` 拦；每镜重挂 `<Subject n>`，或把该动作并回上一句带标签的话 |
| **一镜里又写窗光又写霓虹，出来只有一种光** | 冲突光照模型只取一个，另一条等于白写 | 2.5.0 `W-15`；一镜锁死一个光源 |
| **要求画面出现招牌字/门牌字，出来是糊块** | 横版模型烧不准可读文字 | 2.5.0 `W-16`；文字交给后期，画面只写形状与位置 |
| **该切到书房，画面还停在上一个场景；单人镜里老出现两个主角** | 链式引导帧强延续上一段空间与人数（`guide_frames=22`），科普片每 5 秒换构图根本接不住 | 2.8.0 按空间分块切批，换场景就换批；历史人物镜、图鉴镜单段成批 |
| **subject 已过滤，画面里还是有那个不该在的人** | `summary` 点了主体名，比 definition 更早生效 | summary 只写场景与事件，不点任何角色 |
| **`subject_definitions` 里躺着本段根本不出场的人** | `assemble_one` 全量列 subjects，只有 retention 按 `appears` 过滤 | 2.8.0 `_used_subjects()` 统一过滤（Audio 恒留） |
| **书页上自己长出满屏竖排汉字，STYLE 里写 blank 也压不住** | H3 对"书页"有强先验，空白纸面它必补字 | 无解，转后期：给书页镜头压暗/虚焦/加蒙版遮挡，或干脆不给书页大特写；可读文字一律剪映花字 |
| **成片总长比设定短一截，逐段 trim 越剪越乱** | 误以为 `seg_00N.mp4` 多了 5 帧；其实采样器裁帧只发生在它自己拼 final 时 | `seg_*.mp4` 直接 concat，整体 `setpts` 拉齐配音，别逐段切 |
| **`run_ep` 报 success 就跑来交片** | 脚本末尾那行 `× 上面那张语义表没看，不许说成片过了` 是真规矩 | 抽帧看语义表：人物在不在、人数对不对、道具结构对不对，再交 |
| **同一镜改描述第 4 次还是画错（黄花永远出成菊花）** | 不是描述不够细，是模型先验压过文字 | 三次法则：第 3 次仍不成，换参考图 / 换机位 / 换叙事，停止改字 |
| **一句 desc 里写"先特写、再拉开"** | 模型把两段当一个合成指令，画成"场景 + 一只画外巨手" | 一镜一状态；手要出现就挂 `<Subject n>` |
| **朱印出成红纸贴片** | "印"字自带实体块先验 | 改朱丝栏墨线，红渗在纸纤维里、与纸同平面 |
| **碗比人大，角色站进碗里** | 容器没给尺寸锚，且 desc 给了"进容器"的空间 | 写死尺寸对比 + 写死"站在桌面、不在碗里" |
| **主角被背景里的人物顶替** | 多人同框 + 剪影/背影，模型按"谁是主体"重排 | 删剪影，一镜一主角，回忆叠化交后期 |
| **首帧对、5 秒背景变成户外草地** | 首帧四周留白，运镜后模型补环境 | 首帧填满画框；desc 写"画面里看不到任何植物" |
| **浆珠被拉成一根白柱** | 流体名词自带"流下来"先验 | 写"悬在断口不动、只有表面微颤" |


---

## 十二、命令速查

`$S` = skill 根，`$P` = 作品根，`$PY` = ComfyUI 的 python。

```powershell
$S  = "$env:LOCALAPPDATA\Doubao\User Data\Default\.doubao\agent_mode\workspace\.user_skills\winly-drama"
$P  = '<作品根>'
$PY = 'D:\comfyui_V10.3_整合版（绘世）\python\python.exe'

# 门禁台（V2.10.0）：建账 → 环境自检 → 位置对账 → 推阶段
& $PY "$S\scripts\gate.py" init   --project $P
& $PY "$S\scripts\gate.py" probe  --project $P --config "$P\剧本\EP01-P1-配置.json"
& $PY "$S\scripts\gate.py" status --project $P
& $PY "$S\scripts\gate.py" stage  --project $P P4 approved --by 用户 --artifact "校验报告.json"

# 首帧定版 K1：先看数（色温自动算），再签字（结构/视线/i2v 三项）；签完图一改就作废
& $PY "$S\scripts\gate.py" keyframe --project $P "资产卡\_refs\S01-琴行-H3.png"
& $PY "$S\scripts\gate.py" keyframe --project $P "资产卡\_refs\S01-琴行-H3.png" --sign --structure ok --gaze ok --i2v ok --by 用户

# 批次放行：P4 过 + 本批首帧全签 + 工作流已锁 + 网关在线，缺一条不放行
& $PY "$S\scripts\gate.py" batch --project $P --batch f --refs "资产卡\_refs\a.png" "资产卡\_refs\b.png"

# 资产
& $PY "$S\scripts\gen_asset.py" --project $P --dry-run
& $PY "$S\scripts\gen_asset.py" --project $P

# 资产（场景四查 + 道具单实例锁 + 反打卡）
& $PY "$S\scripts\check_scene.py" --project $P
& $PY "$S\scripts\check_scene.py" --project $P --json "$P\剧本\EP01-P1-琴行-v4.json"

# 资产 + 分镜 + 槽位（L4 要 --config：分镜挂的图必须真在盘上）
& $PY "$S\scripts\check_scene.py" --project $P --json "$P\剧本\EP01-P1-琴行-v4.json" --config "$P\剧本\EP01-P1-配置.json"

# 分镜 → 人读稿
& $PY "$S\scripts\render_md.py" "$P\剧本\EP01-P1-琴行-v3.json"

# 一键前端校验（分镜硬规则 + 官方 8 项 + 六段式组装 + 资产卡 + 槽位 + 出片预演）
& $PY "$S\scripts\check_all.py" --project $P --json EP01-P1-琴行-v4.json --config "$P\剧本\EP01-P1-配置.json"

# 前端校验（逐道单独跑）
& $PY "$S\scripts\validate_storyboard.py" "$P\剧本\EP01-P1-琴行-v3.json"
& $PY "$S\scripts\mk_prompt.py" "$P\剧本\EP01-P1-琴行-v3.json"

# 出片
& $PY "$S\scripts\run_ep.py" --config "$P\剧本\EP01-P1-配置.json" --project $P --dry-run
& $PY "$S\scripts\run_ep.py" --config "$P\剧本\EP01-P1-配置.json" --project $P
& $PY "$S\scripts\run_ep.py" --config "$P\剧本\EP01-P1-配置.json" --project $P --resume   # 断点续跑，复用存档目录

# 后端质检：技术 8 项 / 语义核对表（run_ep 会自动跑；单独跑就这样）
& $PY "$S\scripts\h3qc.py" "$P\成片\EP01-P1-mix_00001_.mp4" --segments 8
& $PY "$S\scripts\qc_semantic.py" "$P\成片\EP01-P1-mix_00001_.mp4" --json "$P\剧本\EP01-P1-琴行-v4.json" --out "$P\成片\_核对"

# 真运动判定（帧差中位数 ≥5.0；<3.0 判废）与有效出片率（生成秒 ÷ 成片秒）
& $PY "$S\scripts\gate.py" motion "$P\成片\EP01-P1-mix_00001_.mp4"
& $PY "$S\scripts\gate.py" ratio  --project $P --final "$P\成片\EP01-P1-mix_00001_.mp4" --segs "$P\成片\segs"
```

---

## 十三、分工边界

| 要什么 | 去哪 |
|---|---|
| 写小说正文 | `novel-core` |
| 只要剧本不拍 | `novel-script` |
| 人物场景卡的美术设计 | `novel-characters` / `novel-art` |
| 成片连戏审查（跨集） | `short-drama-review` |
| 云端 Seedance 投喂 | `short-drama-director`（**字段不同，不要混用**） |
| 从小说到成片一条龙 | **本 skill** |

---

## 十四、分叉必弹（交互规范）

> **为什么要写这条**：分叉点靠"我觉得该怎么走"来定，等于替用户做决定。定了错，返工是几十分钟到几小时；问一句是十秒。

### 什么必须弹

三条**同时**成立才弹：

1. 有两个以上都说得通的选择
2. 不同选择导致**产物不同**，不是只影响措辞
3. 用户不表态就无法继续

### 什么不许弹

| 情形 | 处理 |
|---|---|
| 有唯一正确答案（E 级错误、帧数不在 17k+5、槽号错位、`<Subject N>` 编号断了） | 直接改，不问 |
| 低成本可回退（换 seed 重抽一张图、改一个词、调 md 排版） | 自己定，事后一句话说明 |
| 用户刚说过的（同一道锁不重复问） | 直接用，不确认第二次 |
| 纯流程确认（"要继续吗""可以吗""开始了"） | 禁问，直接推进 |

**弹得太多比不弹更糟**——问成骚扰，用户会开始一路点"推荐"，机制就废了。

### 怎么弹

用 `interaction_ask`。一次 **1–4 题**，每题 **2–4 个选项**，每项带一句 description 讲清后果。

**每题必须有推荐项，排第一，label 写明"推荐"，description 写清为什么推它。**

示例：

```
Q: 段 5 检测到中文否定词，实测会反向生成。怎么处理？

① 先修再跑（推荐）
   改一句描述重跑校验约 1 分钟。不修这一段手部动作大概率反着来，
   重跑一次要 15 分钟。

② 直接跑
   省 1 分钟。接受这一段可能整段作废。
```

**选项要是真实答案，不是操作动作。** 不许出现"上传图片""点这里""让我来"这类伪选项，也不许用"其他，请填写"变相开自由输入。

### 四个固定批次

| 批次 | 时机 | 问什么 | 题数 |
|---|---|---|---|
| **1 · 立项** | P0 | 素材来源 / 画幅 / 段缝 / 画风 | 4 |
| **2 · 剧本前** | P1 动笔前 | 原著保留度（照搬 / 精简 / 重写）/ 台词口语化程度 / 分集切法 | 2–3 |
| **3 · 分镜前** | P3 动笔前 | 切段粒度（少段长段 / 多段快切）/ 台词超 3 句怎么办 / 字数不足 146 怎么办 | 2–3 |
| **4 · 出片前** | P5 提交前 | 三个数确认 + 校验有警告时怎么处理 | 1–2 |

**一个阶段最多弹一次。** 需要问的攒进批次一次问完，⛔ 不许一问一停。

### 弹完要落纸

用户的选择写进 `_台账\立项锁.md`（P0）或该阶段台账：

```
[PICK] stage=P3 | q=切段粒度 | value=少段长段 | src=user | ev="按推荐" | ts=2026-12-07
```

- `src=user` 才算用户决定
- 自己定的写 `src=agent | reason=为什么自己定`，跟用户选择区分开，事后可追溯

### 不许把"继续"当选择

用户说"继续""跑吧""加速""按你的来"，只表示**推进流程**，不构成对任何分叉的选择。该问的还得问。

**唯一的例外**：用户明确说"以后都按你的推荐走"——此时推荐项即决定，但仍要落纸写 `src=user | ev="授权按推荐"`。

---

## 十五、版本与同步（改完必须做，不许跳过）

**规矩一：改就升版本。** frontmatter 的 `version` 必须递增，补一句话也算。

| 改动性质 | 怎么升 | 例子 |
|---|---|---|
| 补内容、修 bug、加脚本 | 第三位 +1 | 2.0.0 → 2.0.1 |
| 加阶段、改结构、换引擎契约 | 第二位 +1 | 2.0.1 → 2.1.0 |
| 推倒重写、不兼容 | 第一位 +1 | 1.2.1 → **2.0.0** |

**规矩二：改就推仓库。** 本机 skill 目录已是 git 仓库。

```powershell
git -C $S status
git -C $S add -A
git -C $S commit -m "chore: v2.0.1 改了什么"
git -C $S push
```

仓库：`https://github.com/nhwinlin/winly-drama-skill`（public，main）

**规矩三：推完核对远端。** commit 成功 ≠ 推上去了；`raw.githubusercontent.com` 有 CDN 缓存，要用 API 核。

**别推的东西**：`__pycache__`、`*.pyc`、任何作品产出（成片、资产卡、台账）都不属于这个仓库，已在 `.gitignore` 里挡住。

---

## 十六、版本记录

| 版本 | 改了什么 |
|---|---|
| 2.10.8 | **0.475 真出一整集，把判据自己的三个坑挖出来**（2026-12-20，古籍科普 E01 / 31 段 / 163.157 秒 / 512×928）。① 实跑账：14 个配置批次依次提交，墙钟 22:05:38→22:32:05 共 **26 分 27 秒**，单批 `Prompt executed` 78–190 s，折 **34–45 s/段**（0.306 为 26 s/段，约 +35–50%），13/13 一次过（首轮 1 次 rank1 猝死，重启实例后复现不出来）。② 修 `h3qc.py` 两个硬编码：`frame_stats()`/`frame_diff_at()` 原来按「灰度裸帧字节数 ÷ 候选高度」猜宽高，512×928（475136 字节）匹配不上任何候选 → 返回 None → **T8 全线「帧差 0.000 清晰 -1.00 测不到」，看着像通过其实没测**；现改 `probe_dims()` 走 ffprobe，候选表补 928/736。③ 记 T9 误报模式：整集是 31 块拼接、故事转场即硬切，同一批缝在 T8 是「帧差 0.21–0.37 裁切干净」，在 T9 却被判不过（4.83 s Y×231.9、16.10 s Y×41.0、20.93 s Y×12.4、26.40 s Y×240.1）——**T9 是给 latent 续接写的，T8 已判硬切的缝应只记录不判罚**。④ 记 T1 局限：`17kn+5` 只对链式成立，31 块独立渲染的总帧 3915 除不尽 17，必然假失败，待加 `--blocks`。⑤ 拼装规矩：整集按 `norm31.py` 的「目标>实际就 `setpts` 拉慢、不补帧」拼（直接 `-t` 截断会把 163 秒剪成 150.7 秒）；只比画面时音轨沿用上一版整轨。⑥ 记副作用：同 seed 同分镜只改 `mp`，**构图会漂**——升清晰度等于重摇一次，不能用来修某一帧 |
| 2.10.7 | **推翻 2.10.5 的「大口径台阶」：没有拐点，是一条直线**（2026-12-20，算力机同分镜同 seed 复测）。① 先查编译器：0.47.0 **默认就开着**（`comfy-aimdo 0.6.2` 已装，开关是 `--disable-comfy-compiler`），日志每轮 `Comfy model compiler graph breaks: 1, rogues: 0`。关掉对照：0.306 档 78.7 → 78.26、0.475 档 110.76 → 111.52 / 111.88，**±1% 内零收益**（它管显存分配与 CUDA 图捕获，我们瓶颈是权重换进换出 + 每轮 1 处 graph break）。② 复测把旧结论打翻：`mp 0.45`（512×928 / 0.475MP）热态 **110.76 s**（冷 120.46），不是 148.0——148 是单点异常；`mp 0.60`（608×1056 / 0.642MP）**149.05 s**，与旧测 149.3 一致。四点拟合 `t ≈ 4 + 226×MP`，`0.459MP` 起每 MP 恒定 233 s，**完全线性**。③ 产能策略改写：0.475 从「禁区」改回「可用」（+2.8% 时间换 +3.5% 像素），0.642 线性可预期，`1.032MP` 才是真墙（OOM 崩、sp_worker 猝死，不是变慢）；1080p 仍走 RealESRGAN 2×。④ 记方法论：拐点/台阶必须三连跑复现，单点异常先当毛刺——148 当初单跑就进结论，带偏了一版生产策略 |
| 2.10.6 | **质检补「段界台阶」：帧差法会漏的坏缝现在能判**（2026-12-20，`h3qc.py` 8 项 → 11 项）。起因：论坛 lcz.me/topic/3732 的 128 s / 10 段 latent 实测——53.4 s 接缝亮度一帧掉 6.09、边缘能量掉一半，**但帧差只有 3.70 < 全片均值 3.87**，只盯帧差必然漏。① 新增 **T9 段界台阶**：给定 `--seams`，段界 ±3 帧取最重帧，算「台阶 ÷ 邻域 36 帧台阶中位」，亮度/边缘（`sobel`+`signalstats` 的 YAVG）/色度（ΔU/ΔV 合成）三轴分算，任一轴 ≥3.0 倍且过绝对下限（Y 3.0 码值 / E 2.5 / C 1.5）判不过。② 新增 **T10 段界外硬断点**（提示项）：全片扫，需 ≥2 轴同时超 6 倍，单轴多半是运动；段界 ±0.5 s 内归 T9 不重复报。③ 新增 **T11 色度累积漂移**（提示项）：按 1 秒聚合 U/V 均值，找同方向连续偏离全片中位 ≥8 秒的段，对应「上一段什么颜色下一段更容易什么颜色」。④ 新增 `--fl2va`：FL2VA 到 `last_frame` 后末尾约 1 秒模型必静，片尾 1.6 s 内的定格记 T7b 提示、不再判 T7 失败（收尾镜老挂 T7 的真正原因）。⑤ 实测（`ab_pt` 362 帧 / 3 段）：干净片 5.16 s 段界 Y×7.0（台阶 2.07）/E×1.8（0.83）→ T9 过、T10 0 处；同片在 5.16–5.35 s 人为压暗 6% + `gblur sigma=2.5` 后 Y×48.8（14.07）/E×24.3（11.30）→ T9 不过。⑥ 记一条负结论：先用「段界前后各 18 帧中位差」当台阶，抓不到——4 帧短缝只占 18 帧窗口的 4/18,中位不动，短缝只能靠单帧台阶比。⑦ `run_ep.py` 段界改按实出帧累加（首段 17k+5、其余 17k），否则第二道缝起偏 0.21 s、判据看错帧 |
| 2.10.5 | ⚠️ **已被 2.10.7 推翻，原文留档备查**：~~大口径拐点实测：是一级台阶，不是曲线~~（2026-12-20，算力机同分镜同 seed 只改 `mp`）：0.30→78.7 s（基线）｜0.40（480×864）→98.7 s｜0.44（512×896）→107.7 / 108.0 s｜0.475（512×928）→148.0 s｜0.642→149.3 s｜1.032→崩（rank1 sp_worker 死、gloo 断）。**拐点落在 `512×896 → 512×928`**：高度只多 32 像素（+3.5%）却多付 37% 时间，跨的是显存换进换出那道门槛（19.5 GB 权重 / 24 GB 卡，s/it 3.7 → 10–11 不回头）。结论：清晰度上就锁 `mp 0.44`（+37% 时间换 +50% 像素），`mp ≥ 0.475` 别碰，1080p 走 RealESRGAN 2× 超分。另记：本轮第一次 0.4MP 跑撞上 rank1 worker 猝死（10.85 s、gloo Connection closed by peer，与 1.03MP 同形），重启实例后同一配置连跑 3 次全成功——worker 偶发猝死是真随机，不是尺寸触发 |
| 2.10.4 | **帧数账改正：链式只有首段带 +5**（2026-12-20）：用户问「15.50 秒口径为什么实出 362 帧不是 372」。查实是**判据算错、片子没错**。① 逐段数帧：`seg_000=124 / seg_001=119 / seg_002=119`，124+119+119=362=15.083 s。② 复核历史 run 全一致：`ea33_c/d/e/f`（提交 124 → 124·119×4）、`ea33_g`（141 → 141·136·136）、`ep01_p1_b/c`（175 → 175·170×4）、`jzs30`（192 → 192·187×187）——**每过一条接缝固定掉 5 帧**，接缝那 5 帧被上一段尾巴占掉不重复输出，与分辨率/步数/段数无关。③ 改 `h3qc.py` T1：旧判据「总帧/段数=17k+5」必然把每部片判死，新判据 **17kn+5**（`(帧−5)%17==0` 且 `(帧−5)/17` 能被段数整除、首段 ≥124）。④ `run_ep.py` 提交计划同时打印「请求帧 / 实出帧」。⑤ SKILL.md 第八节加「帧数账：链式只有首段带 +5」，并把产能折算改按实出 15.083 s 重算：每 1 秒成片约 **5.2** 秒算力（原 5.1 是按 15.50 s 算的） |
| 2.10.3 | （2026-12-20，算力机双 3090 实测）：新增第八节「产能基线：双卡实测」小节。① 3 段链式（A31-N，15.50 s / 372 帧 / 736×416 / beta×3）**连打 7 次零卡死**，热态 78.7–79.3 s（极差 0.63 s、抖动 0.8%），冷启 88.0 s；1 段口径热态 25.0–25.1 s、冷启 34.4 s。折算每 1 秒成片约 5.1 s 算力，一集 3 分钟约 16 分钟纯采样。② 结案 `--use-ck-attention`：同段同 seed 三连跑，pytorch 25.04 / 25.02 s 对 ck 25.05 / 25.07 s，差 <0.4%（冷启 34.41 对 34.34）——H3 走自研 SP 补丁（208 patches），ComfyUI 层注意力开关进不到采样核心，`--use-sage-attention` 同理，只有旁路节点 240 可能真生效（本机无 nvcc / 无 sudo / torch 2.13+cu130，节点 240 在 `_cuda_archs is None` 直接 raise，走不通）。③ **改写旧结论**：「3 段批次不稳」实为「加实验开关才不稳」——`--use-ck-attention` 与 `--vram-headroom 1` 两实例都出现第三段卡死（GPU0 100% / GPU1 0% / 日志零增长），换回生产脚本 7 连打零复现；卡死现场 rank0 卡 `ep_poll`、rank1 卡 `futex`、SP 套接字 0/0，是 Python 层等不到指令，不是 NCCL 死锁。④ 工具落纸：`hang_watch.sh`（日志 160 s 不涨即存现场 + `kill -ABRT` 双 rank 打栈，需 `PYTHONFAULTHANDLER=1` 起 ComfyUI）；`py-spy` 被 `ptrace_scope` 挡住不可用 |
| 2.10.2 | **探测顺序修一个自己挖的坑**（2026-12-20，算力机当场测出）：2.10.1 的 `/media` 浅扫先剪枝后认目录，而 `/media/<盘>/ComfyUI/custom_nodes` 正好卡在第 4 层——先剪就把这一层剪掉，`SF` 仍然是 `None`、`OFFICIAL` 仍是 `False`，等于没修。现改为**先认、后剪枝**（`if SF_DIRNAME in dirnames: return` 放在深度判断之前）。算力机实测：`SF = /media/winly/新加卷/ComfyUI/custom_nodes/ComfyUI-minimaxH3-SequenceForge`、`OFFICIAL = True`、探测耗时 0.032 s；`run_ep.py --dry-run` 跑同一份 A31-N 得到 **「全绿：0 条违规，8 条提示。物理 + 内容 + 官方六段式 8 项都过」**，三道锁全过，不再需要外部 `PYTHONPATH` 兜底 |
| 2.10.1 | **官方校验器路径改成可探测**（2026-12-20，算力机实跑被拦发现）：`scripts\mk_prompt.py` 里 SequenceForge 目录写死 `D:\comfyui_V10.3_整合版（绘世）\ComfyUI\custom_nodes\ComfyUI-minimaxH3-SequenceForge`，在算力机（Linux，`/media/winly/新加卷/ComfyUI`）上 `import prompts` 必失败 → `validate_storyboard` 记 `OFF-00` → `run_ep.py` 校验 A 返回码非 0 → 门禁 fail-closed 直接停跑。**门禁拦得对，但拦在路径上，不是拦在稿子上**：A31-N 三段的物理/内容检查其实全过。现改 `_find_sf()` 五级定位：`WINLY_SEQFORGE` → `WINLY_COMFYUI/custom_nodes` → 脚本同级 `../../ComfyUI/custom_nodes` → 绘世老路径 → `/media` `/mnt` `~` `/opt` 浅扫（深度 4）；失败提示改成列出候选顺序与 `export WINLY_SEQFORGE=...` 修法。实测：临时用 `PYTHONPATH` 指到算力机 SequenceForge 后，官方 8 项跑起来、三段 `E_*` 全清零，同配置同 seed 出片成功（冷启 134.96 s / 热态 90.26 s）。同轮记两条负结果：`--use-ck-attention` 进不到 H3 双卡 SP 采样（前两段速度与 pytorch 同级，第三段第 2 步卡死、GPU1 空转、GPU0 23.3 GB 打满）；本机单次耗时波动 33%（2.2–4.1 s/it），论坛那种 +20% 注意力收益单次对比读不出来 |
| 2.10.0 | **门禁台 `scripts\gate.py`**（2026-12-20，出处 GitHub `shawn86574-prog/One-Take` v2.27.0，MIT，只借判据不借环境）：七阶段升八阶段，新增 **K1 首帧定版**，六个台账落在 `_台账\gate\`。四道新门——① `probe` 环境自检（网关 / 工作流 md5 / ffmpeg / 台账可写），阻断项拦 P5、降级项退 3；② `keyframe` 首帧三门槛（色温门自动算 `R-B≥+10`、暖占比 `≥20%`、同批极差 `≤12`；结构 / 视线 / i2v 三项人工签字，签字绑 sha256，改图即作废）；③ `batch` 批次放行（P4 过 + 本批首帧全签 + 工作流已锁 + 网关在线，缺一不放）；④ `motion` 真运动判定（256×144 灰度 6fps 帧差中位数 ≥5.0，<3.0 判废）。另加 `workflow` 工作流指纹锁（file_sha256 + graph_sha256，图变了要 `--accept`）、`ratio` 有效出片率（生成秒 ÷ 成片秒）、`status` 位置对账（打断/换会话先跑）。`stage` 强制前置门禁：上一阶段未 approved 拒推进，跳过必须写理由，批准必须写人。新增 `references\gate-铁律.md`（G-01~G-12 + 不搬的四条）。实测：五张真实首帧色温门全过（R-B +17.6~+35.5）、阶段越级被拦、签字缺项被拦、图改后指纹被拦、网关离线放行被拦。修：命令速查里写死的 `C:\Users\nhwin` 改成 `$env:LOCALAPPDATA` |
| 2.7.0 | 两条用户拍板的规矩落地（2026-12-11）：① **提示词预算铁律 `F-14`**——正文每 7.292 秒硬上限 450 词，`validate_storyboard.py` 新增 ERROR 级检查，超一条即不通过；起因 EP01 二十二段里十四段 550–700 词，只报 `W_REF_LENGTH` 警告照样出片，成片动作被抹平、手部与持物细节最先丢。② **画风改锁 3D 国漫（仿三维国风动画）**，赛璐璐·二维国漫标记弃用；P0 画风选项与禁用词表同步，`gen_asset.py` 新增 `STYLE_TAIL`/`STYLE_NEG` 与清单 `style` 字段（默认 `3d_guoman`），资产图自动接三维质感尾句（次表面皮肤、织纹布料、三维发丝、景深体积光、接触阴影），并删掉旧 `DEFAULT_NEG` 里的 `3d render`/`cgi`。③ 顺手修两个默认项：`unet` 反斜杠改正斜杠（旧值必 HTTP 400）、`device_clip` 默认 `cuda:0`（`cuda:1` 跨卡搬运会 `cudaErrorIllegalAddress` 崩实例）。 |
| 2.8.0 | 链式引导的适用边界落地（2026-12-15，EP01 蒲公英 27 镜实跑）：① **批次按空间分，不按镜号分**——链式 `guide_frames=22` 会把上一段空间强拖进下一段，科普片每镜换构图，链式跑了三轮五遍全漂；改 20 批（1–3 段/批）一次全过，27 镜 17 分钟。新增「批次切分 vs 首帧驱动」整节，含切批判据表与拼接口径。② **`subject_definitions` 按 `appears` 过滤**（`_used_subjects()`，Audio 恒留）——以前只有 retention 过滤，不出现的角色照样被描述、照样被画进来。③ **summary 中性铁律**：summary 点主体名比 definition 更早生效，只写场景与事件。④ 更正拼接旧说法：`seg_00N.mp4` 是完整段，concat 后整体 `setpts` 拉齐配音即可，别逐段 trim。⑤ 实战教训补 6 行（书页自长汉字的后期打法、配音跨机交接、语义表必须看）。 |
| 2.6.9 | 把官方 `h3-prompt-writing` 与 T8 提示词库并进本 skill（2026-12-10）：① 新增 `references/H3接触与几何约束条例-v2.2.md`——接触句六要素（部位/承物面/方向/力与惯性/相对位置/可见后果）、参考槽职责分层（`<Subject>` 与 `<Picture>` 不许混）、道具参考图禁带手、结尾约束六类白名单、机位安全区；② 官方原文 `references/official/base-en.txt`+`ref-en.txt` 入库；③ `validate_storyboard.py` 新增 `W-19` 接触机检（正反例已回归）；④ 红线三扩四；⑤ 挂接 T8 机制库 282 例。起因是 EP01-P1 八段四处穿模：左手消失、吉他穿学生胸口、握琴颈手断开、手臂插琴身、指板末端断弦 |
| 2.6.8 | 把 buqi 最终口径固化进工作流文件本身，不再只靠 `run_ep.py` 运行时换头：`402` 改 `MiniMaxH3SPUNETLoader`（ref2va pruned int8 / world_size=2）、新增 `405 LoraLoaderModelOnly`（turbo 4step / 1.0）与 `406 BasicScheduler`（beta×3）→ `312.sigmas`，删 `403 HyperFlowSigmas`、`312.model` 与 `400.model` 改从 `405` 取，`135` 换 Sol int8 VAE、`344 cache_mode=Off`、`142` 钉 `cuda:0`。指纹 `3e03410b` → `cf205953`，旧图存为 `-hyperflow备份.json`；模板契约表与 `class_types` 同步。固化后 1 段冒烟 62.2 s（402 4.32 / 312 46.34 / 344 2.46 / 191 1.04），T1–T3、T5–T7 过，T4 因单段音频稀而不过（非回退）。同时把分组批量解码的第三方改动落成 `patches/h3-decode-cache-stack.patch` + `patches/README.md` |
| 2.6.7 | 解码侧再提速：打开 Continuum 自带的 `H3_DECODE_UNLOAD`（解码前把常驻权重请出显存，0.05 s，纯赚）与 `H3_DECODE_STACK`（按 latent 长度分组批量解码）。8 段真片阶梯：372.69 → 357.8 → **285.4 s**，344 解码 118.52 → 95.37 → **19.24 s**，每 1 秒视频 6.39 → 4.89 s；分组批量后 0.0127 s/帧已追平 2 段基准。修掉原 stack 实现的 padding 重分组错误（它按最长 latent 补齐、返回 1672 单帧行，装配器报 `decoded chunk counts do not match assembly_plan`），改为同长成组、按 `总帧数//段数` 切回。8 段成片 1400 帧、175.00 帧/段，T1–T8 全过（响度那次靠 +1.2 dB 补回 −14.52 LUFS） |
| 2.6.6 | 视频 VAE 再上 Sol-H3-VAE（蒸馏解码器）。配置项 `video_vae` 换成 `minimax_h3_sol_vae_int8_convrot.safetensors`，ComfyUI 0.43.1+ 核心直接支持普通 `VAELoader` 加载，帧数仍按 175/段 输出。实测：2×10 s 解码 14.91 → **6.58 s**（int8 的 2.3 倍），8 段解码 148.2 → **118.5 s**，整条 415.3 → **372.7 s**（每 1 秒视频 6.39 s），8 段真片 1400 帧 T1–T8 全过（−14.59 LUFS / −1.34 dBTP / 接缝 0.004–0.069）。同时记下一个负结果式观察：8 段每段解码 14.8 s 而 2 段只要 3.3 s/段，说明 8 段解码瓶颈在段间 VAE 换进换出（约 60 s），继续换解码器收益递减 |
| 2.6.5 | 视频 VAE 换 int8。ComfyUI 0.36.0+ 给 int8 权重换快解码核，只换 `135 VAELoader` 的文件（配置项 `video_vae`，留空沿用工作流里的文件），采样与图结构不动。实测 2×10 s 基准：解码 22.88 s → 14.91 s（−34.9%），整条 80.24 s → 72.0 s，每 1 秒视频 4.01 → 3.60 s；按 8 段折算解码 170 s → 约 113 s、整条 426.9 → 约 370 s。画质抽帧（3 s/15 s）肉眼一致；整片 PSNR 29.1 dB 是两次独立采样对比（SP 非确定），不作纯解码掉质依据 |
| 2.6.4 | 音频修正改「先量后修」。2.6.3 的固定 −2 dB 限幅在真生产 8 段复跑时踩坑：那一轮 raw I=−14.9 LUFS，限完 −15.21，T4（−14±1）挂、峰虽过（−1.92）。改成 ebur128 量积分响度 → 按 `audio_target_lufs`（默认 −14）补增益（钳 ±6 dB）→ `alimiter` 卡 `audio_peak_db`（默认 −1.5，留 aac 回弹余量）。真片实测 −14.45 LUFS / −1.37 dBTP 双过；对照 `loudnorm=I=-14:TP=-1.5` 一次动态归一化实测 −15.36 / −0.67，两项全挂，弃用。新增 `audio_target_lufs` / `audio_peak_db` / `audio_fix`。同轮验证：V2.6.3 代码在真 8 段跑通，限峰与质检全自动接上（限峰 2 s、整条 426.88 s） |
| 2.6.3 | 流程内限峰。先枚举算力机 ComfyUI 全部音频节点（87 个），确认**没有真峰限幅节点**可用（`AudioAdjustVolume` 只有增益会把响度一起压、`VeedCleanAudioNode` 是降噪、`ByteDanceSeedAudio15*` 会重生成音轨），故不引第三方节点，改为 `run_ep.py` 内置 `limit_peak()`：拿到产物后、质检前用 ffmpeg `alimiter` 限峰，视频流 `-c:v copy` 不重编码，音频 `aac 192k`，新配置项 `audio_limit_db`（默认 `-2.0`，`0` 关闭）。实测同一 58.33 s 8 段片：原片 +0.71 dBTP 超标 → `-1.5 dB` 限幅后 −1.03（余量仅 0.03，因 aac 重编码回弹 0.47）→ `-2.0 dB` 限幅后 −1.52 dBTP、−14.88 LUFS，T4/T5 同时过，T8 接缝帧差不变。质检从此对交付件跑，不再只查中间件 |
| 2.6.2 | 质检脚本跨平台。`h3qc.py` / `qc_semantic.py` 原来写死 `D:\...\.ext\Library\bin\ffprobe.exe`，算力机（Linux）一调就 `FileNotFoundError`，而 `run_ep.py` 用的是 `subprocess.run` 不检查返回码——于是「出片成功」掩盖了「质检没跑」。现改按 `WINLY_FFPROBE`/`WINLY_FFMPEG` → `PATH` → 绘世老路径解析，都没有就明确退出提示装 ffmpeg；算力机已装 ffmpeg 6.1.1（`/usr/bin/ffprobe`），无需环境变量。补 8 段实跑质检数字：T1/T2/T3/T4/T6/T7/T8 全过（响度 −14.33 LUFS、7 条接缝帧差 0.004–0.029），**T5 真峰 0.71 dBTP 超标**（限 −1），即 buqi 自生成音轨在 8 段缝合后峰位叠加，交付前必须限峰 |
| 2.6.1 | buqi 后端首轮 8 段真跑（58.33 s / 1400 帧）踩出两个必修项。① **142 强制 cuda:0**：双卡 SP 实例下 `cuda:0`/`cuda:1` 都合法，widget 里的 `cuda:1` 能过校验，但 14.9 GB 文本编码器 staged 在 cuda:1 后靠 CPU-staging DLPack 搬回 cuda:0，实测 `cudaErrorIllegalAddress` 直接 abort（同一天崩两次，均在采样前）。`fix_devices()` 改为对 `CLIPLoaderMultiGPU` 强制锁定 `cuda:0`（`WINLY_CLIP_DEVICE` 可覆盖），打印 `...→cuda:0(强制)`。② **产物识别**：`SaveVideo` 输出键是 `images`+`subfolder`（片子落 `output\video\`），旧代码只扫 `gifs`/`videos`，跑完报「产物 []」，`h3qc.py` 与语义核对表被静默跳过；现三个键都收、拼 `output\<subfolder>\<filename>`。同时补 8 段整跑耗时：312 采样 246.5 s（4.22 秒/秒视频）、344 解码 158.7 s（每段 19.8 s）、整条 421 s（7.2 秒/秒），定口径为「每 10 秒段 ≈ 50 s」——采样快 4 倍是真的，整条约 2.7 倍 |
| 2.6.0 | 出片后端双轨：`run_ep.py` 新增 `model_head()`，`backend=buqi` 时把模型头换成 `402 MiniMaxH3SPUNETLoader`（双 3090 Ulysses SP，world_size=2）→ `405 LoraLoaderModelOnly`（ref2v turbo 4 步蒸馏 LoRA）→ `406 BasicScheduler`(beta/3 步)，下游 400 导演台与 312 采样器统一吃 `405` 连线、`312.sigmas` 吃 `406`，B 引擎的「模型 / 一采自定义Sigmas」同源替换；默认 `hyperflow` 原口径不动，可 `--backend` 或配置 `backend` 切换。口径固化为 736×416 / 3 步 / `344 cache_mode=Off` / `--fp16-vae` / **10 秒一段**（实测 20 s 片 80.24 s、30 s 123.1 s、40 s 162.1 s；切 5 秒反而每段多 7.6 s 权重 stage）。首次接线冒烟（10 s 单段、真参考图 5 槽）整条 61.92 s（312 41.27 / 344 13.82 / 191 1.37），画面与参考主体一致。同时写明 SP 组按 `(world_size, unet, dtype, devices)` 锁定、换 unet 必重启、SP 卡死勿 `kill -9` |
| 2.5.5 | 补 `F-13` 正文密度，修 `F-12` 的量纲错位。`F-12` 量的是拼好的 `detailed_description`，模板自带房间锚/道具锚/变化句/肢体归属句一百多词，而 v3 稿没有 `text` 字段、那条分支跑不到——于是正文再薄也全绿。实测 v10 段 3 正文只有 48 词（合计 144 词）、段 4 合计 138 词，都过了门，成片里模型就把学生脸转正、自己编掉衬衫手印。`F-13` 只量 `desc` + 全部 `cuts[].desc`，阈值 `200×秒数/10`（7.292 秒 = 145 词），低于下限报提示并直接写明后果。回归：v10 命中段 3（144）/段 4（138）两条，v11（段 3 补到 268、段 4 补到 240）0 条 |
| 2.5.4 | 修 `check_script.py` 的 `S-06` 数漏：头版只扫主镜 `desc`，漏掉 `cuts[].desc`，台词全写在切镜上的段落会被数成 0 句（v8 段 4 的「怎么了？／弦松了。」全在 cut 上，被错报成「剧本 2 句、分镜 0 句」，据此还错判过一版「分镜只有 6 句台词」）。现改成主镜 + 全部切镜一起扫，`dialogue[]` 优先。修完 v5 剧本的 `S-06` 从 4 条降到 3 条（段 6/7/8 的分配差异），v6 剧本 0 条 |
| 2.5.3 | 把人工返工固化成两道自动门。① **分镜人物层**：`validate_storyboard.py` 新增 `check_ensemble`——`P-08`（本段声明 ≥2 人在场而半数以上镜是 close/insert，特写装不下第二个人，模型会把学生删掉）、`P-09`（衣物/身体印记句既无 `<Subject n>` 也无所有格，裸句按「最近的浅色衣服」挂，v4 手印就是这么贴到老师胸口的）、`W-18`（只有 his/her 没挂 `<Subject n>`）；场景挂在 subjects 里的（v4 tag 3 = the guitar classroom）按场景词表与 props 剔除，不占人数。② **剧本层新脚本** `check_script.py`——`S-01` 画面左右/方位词、`S-02` 正文台词与台词总表段号对不上、`S-03` 标题标称句数≠实际行数、`S-04` 单句超 7 字、`S-05` 段数与分镜不一致、`S-06` 逐段比台词数+逐句比文字（同时认 `dialogue[]` 与 v3 稿的 `<d>[Chinese] …</d>`，语言标签先剥掉）。③ `check_all.py` 加第 0 道剧本层（要 `--script`），编号改为 0/5…4/5，第七节「五道门」升「六道门」。实测：坏稿 v4 命中 `P-08` 4 条 + `P-09` 1 条（段2/3/6/7 特写装不下两人、段3 手印裸句），好稿 v8 仍 0 违规（多 1 条 `W-18` 提示）；剧本 v5 报 12 违规（S-01 6 / S-02 4 / S-03 2）+ 3 条 S-06 |
| 2.5.2 | 修「单卡实例一张都出不来」：`gen_asset.py` 的 `DEFAULTS` 与导演台工作流节点 142 都把 clip 写死 `cuda:1`（双卡分摊），只起 GPU0 一个实例时提交直接 `HTTP 400 value_not_in_list：device 'cuda:1' not in ['cpu','cuda:0']`，图和片全卡在提交阶段。新增 `gen_asset.resolve_devices(d)` 与 `run_ep.fix_devices(prompt)`，提交前查 `/object_info/CLIPLoaderMultiGPU` 的可选设备（在 `input.optional.device`，不是 `required`），不在列表就回退第一个 `cuda:*` 并打印回退提示；工作流文件受指纹锁保护，只在内存 prompt 上改。双卡双实例时不触发 |
| 2.5.1 | 补两处「新规则自己没接上」：① `check_scene.py` 的 L4 槽位校验只扫 subjects、不扫 props——道具占了第 4 槽而配置只有 3 条，L4 照样报绿，要等 `run_ep.prep_refs` 才炸（V2.4.3 道具升格时漏的）；② `validate_storyboard.py` 的 P-03 主镜永远取不到景别——它只从 `cuts[].size` 取，段级 `size` 不接进来，主镜一有细节词就无限报 P-03 |
| 2.5.0 | 评估 GitHub `OpenMontageInc/OpenMontage`（86k★，AGPL-3.0，**只借方法论不 vendor**）后融 A 档三件，全部落在提示词层与校验层：① **变化向量**——v3 稿新增段级 `shots[].size`（六档同 cut），`mk_prompt.build_framing_change()` 把「首镜 → 末镜」链路编译成一句变化句插入提示词（`The frame starts on a full shot … and tightens to a tight insert shot …the camera pushes in with small amplitude at slow speed, and whatever is being handled stays whole inside the frame while it happens.`），跳一档/反向/先收后回各有写法；出处是 OpenMontage 5-aspect 骨架 Spatial 槽的 `how those CHANGE across the beat`，治 13 秒琴身被裁。② **每镜重挂锚**——`P-06` 拦「切镜第一句以人称代词开头、同句没有 `<Subject n>`」，出处 Seedance 指南「模型把每个 Shot 当冷启动，代词接不住」，与 `P-04` 分工（肢体句归 P-04，不重复报），治 47 秒凭空长手。③ **视觉三条**——`P-07`（切镜有 size 段级没写，变化链路算不出）、`B-05`（v3 稿段内镜头数超 `max(2,秒/4)`，原来只有老格式的 `B-01` 管）、`W-15`（同镜光照冲突，模型只取一个）、`W-16`（正文要求画面出现可读文字，横版模型烧成糊块）。`W-17`（单句 and 链）实测误报太多，明确不启用。实测：正例 0 违规 4 提示、官方八项全绿；三负例分别命中 `P-06` / `W-15` / `W-16`；旧稿 v4 仍 14 条红（P-01 9 / P-04 1 / P-05 4），行为无回归 |
| 2.4.3 | 补两处「技术检满分、画面全错」：① **道具升格为主体**——v3 稿新增 `props`（tag/name/sid/pics/desc/hold/retention），`mk_prompt` 把 `hold` 编译成逐段下发的道具锚（"stays fully inside the frame from the first frame to the last… shown at its full size"），`build_retention` 对 Prop 换默认保留句；新增 `P-01`（用了道具没立卡 / 立了卡本段 `appears` 没带）、`P-02`（出场但没写谁持怎么持在哪）、`P-03`（极近细节句没配 insert/close）② **切镜景别进 schema**——`cuts[].size`（wide/full/medium/mcu/close/insert）编译成「术语 + 裁切线」，`cuts[].angle`（eye/low/high/ots/window/behind），新增 `P-05`（涉及道具或细节的 cut 没写 size）、`W-12`（没写 angle）③ **肢体归属**——`P-04` 按「片段」（句 + `</d>` 台词尾切开）查：肢体特写片段里没有 `<Subject n>` 就报，`W-13` 兜常驻特征（callus/knuckle/forearm）；`summary` 自动补 `cast_guard`（每条手臂都接在肩上）④ 新增 **`qc_semantic.py`** 语义核对表（每段首/中/尾 3 帧 + 三问清单），`run_ep` 成片后自动调用，且明说「这张表不看，不许说成片过了」 |
| 2.4.2 | 修两处「报成功但画面没变 / 参考图再好也白搭」：① `run_ep.py` 加**存档目录独占**（默认 `<project_dir>_<YYYYmmdd-HHMMSS>`，`--resume` 才复用老目录）+ **分段新产校验**（`seg_*.mp4` 有任一段 mtime 早于提交时刻、或段数不足，打「这次没有真正重渲」并退出码 4）——起因是 SequenceForge 复用同目录旧分段缓存（`seg_*.pt` / `finals\seg_*.mp4`）、只重拼 final 就回 success，整片"重跑"4 分 56 秒，分段全是上一轮的；② `mk_prompt.py` 新增 `build_room_anchor()`，把顶层 `blocking` 五方位编译成正向房间锚句、接在 `style` 后逐段下发——起因是 `blocking` 原来只喂校验器，提示词里房间只有一句模糊描述，模型按"临街琴行门面"先验自搭卷帘门＋红招牌，参考图顶不住 |
| 2.4.1 | 修四处「校验躲在假的绿灯后面」：① `validate_storyboard.py` 的 v3 分支改为**代跑官方六段式 8 项**（原来只甩一句"请跑 mk_prompt"，然后照样输出"可以提交"），跑不起来时退出码 3 不算绿；② `mk_prompt.py --check` 在官方校验器没载入时改报**退出码 2**（原来 `errs_total` 恒 0 会报"全部段落通过"）；③ `run_ep.py` 改成**稿子先校、环境后锁**，且校验 A 固定用 skill 自己的 `scripts\validate_storyboard.py`（原来用 `SCRIPTS` 变量指向作品目录，跑的是那里的旧副本）；④ `check_scene.py` 新增 **L4 槽位一致**（分镜 `<Picture k>` ↔ 配置 refs ↔ 图在盘上，含 `_refs`/`定稿` 双目录回落），`check_all.py` 增加第 4 道 `run_ep --dry-run`（带 `--config` 才跑）并改掉"全绿就可以进 P5"的话术 |
| 2.4.0 | 整包 vendor 漫剧老李 V8.2.0-SLIM（`vendor/manju-laoli/`，MIT，只读镜像）并新增第十七节：适用 13 条 / 不适用 6 条覆盖表 + 消化标准动作。他 5 条判据与我们物理冲突（七段式、C33 焦段、C1 30 秒、A 锁、M0 不持有图），所以是"镜像 + 逐条适配"，不是替换流程 |
| 2.3.0 | 融 A 档四条（出处漫剧老李 V8.2.0-SLIM，全部不依赖 Seedance）：① 分镜加顶层 `blocking` 房间基准 + 段 2 起 `handoff` 末态交接快照（`validate_storyboard.py` 新增 H-07 / H-08 / W-09）；② 禁罗盘角度与画面左右（新增 `COMPASS_BAN`，报 F-04）；③ `assets.json` 新增 `kind=prop` 与场景 `reverse`（道具单实例锁 + 反打盲区母版，`check_scene.py` 扩两支、`gen_asset.py` 自检同步）；④ 新增 `check_all.py` 一键跑三道门，P4 从四道门升为五道门；`render_md.py` 渲染房间基准与交接快照 |
| 2.2.0 | 加「场景卡四查」：`assets.json` 的场景必须写 `place/view/must_have/must_not_have`；新增 `check_scene.py` 三层校验（清单完整性 / 提示词自洽 / 分镜串景）；`gen_asset.py` 提交前先跑自检，不过就一张都不提交；写明"H3 无负向提示词，否定句没用"；P4 从三道门升为四道门 |
| 2.1.4 | 修 B 引擎输出链：补 `CreateVideo`→`SaveVideo`，成片改从 `finals\final_*.mp4` 取 |
| 2.1.2 | `render_md.py` 支持展开 `cuts`，逐镜列切点与句数 |
| 2.1.1 | 段内切镜：`cuts` 字段 + 单段上下限写死 + 三条教训 |
| 2.1.0 | 分叉必弹（第十四节交互规范） |
| 2.0.0 | 反向合并 `short-drama-director`，七阶段重写，v3 JSON 为唯一真相 |
| 1.2.1 | 恢复 README |
| 1.2.0 | 初版成型 |

---

## 十七、规则库（漫剧老李 V8.2.0-SLIM · 本地只读镜像）

`vendor/manju-laoli/` 是 `https://github.com/lixiaoxiao9888-create/manju-laoli-skill` 的原样镜像（HEAD `5b7befe`，2026-11-26，11 包 / 138 份 md / 4.6 MB / MIT）。**只读，不许改 vendor 里的任何文件**——改了就跟上游对不上，下次合并会冲突。

**三条使用规矩**：

1. **流程真相仍是本文件**。八阶段、六段式、v3 JSON、帧网格，一条都不改。vendor 只用来"查证为什么"——某个判据的出处、病灶、实测反例。
2. **vendor 的 `scripts/` 不许入口化**。他的 `validate_prompt.py` / `audit_contract.py` / `gate_check.py` / `check_locks.py` 全部按 Seedance 七段式写，跑我们的稿子会误报或直接 FAIL。我们的门只有 `validate_storyboard.py` / `mk_prompt.py` / `check_scene.py` / `check_all.py` / `h3qc.py` / `gate.py`。
3. **搬一条就要落地一条**：搬进来的规则必须改写成 H3 口径、进机检、记进第十六节版本记录。只在 vendor 里"看过了"不算融合。

### 17.1 适用（已在用或待适配）

| 他的条文 | 治什么病 | 我们的落点 |
|---|---|---|
| `sd-asset-engine/references/scene-grid-template.md` 五宫格母版 | 空间真实参照 + 1 槽 5 视角；反打盲区 | 待适配（B1，先实测一张） |
| 同上 §10.2 图1B 反打盲区母版 | 180° 反打的盲区墙 | **已落地**（`assets.json` 的 `reverse`，2.3.0） |
| `character-portrait-templates.md` 角色四格纯图板 | 唯一清晰脸 + 三格无脸全身，治脸漂与头身比失真 | 待适配（B1） |
| `prop-template.md` + `continuity-and-crowd.md §二` 道具单实例锁 | 一物两实例、道具图长手 | **已落地**（`kind=prop`，2.3.0） |
| `sd-qc-engine/references/continuity-ledger.md` 人物账/场景账/时间轴账 | 跨镜跨集穿帮（换装、换手、晴转暴雨） | 待适配（B2，单集口径先做） |
| `cross-segment-spatial-handoff.md §五` 段尾交接快照 | 段 2 起站位与手持漂 | **已落地**（`handoff`，2.3.0） |
| `blocking-direction.md` 镜内朝向四铁律 | 罗盘角度、画面左右 | **已落地**（`F-04` + 四铁律，2.3.0） |
| `machine-check-manual.md` C17 系列（摆位必入画 / C17d 跨段站位漂移 / C17e 新面孔首现） | "B 在下一镜不见了"、位置变了没交代 | 待适配（B3） |
| 同上 C32 画面段最低三要素（背景元素 + 光线方向） | 每镜背景空着，模型自配背景 → 跨镜背景不一致 | 待适配（B3，最高优先） |
| 同上 C38 段间缺桥接声明 / C7b·C7c 元检查 | 段间硬切；**脚本静默失效仍报绿灯** | 待适配（B3） |
| `sd-decision-engine` 情境映射 E01~E15 | 分镜选型没依据 | 备查（选镜头时翻） |
| `sd-combat-engine` / `sd-real-engine` / `sd-xuanhuan-engine` | 打戏分镜（我们暂无打戏集） | 备查 |
| `sd-recon-engine` | 对标采风与拆解 | 备查（开新书时翻） |

### 17.2 不适用（照抄会坏）

| 他的条文 | 为什么不能用 |
|---|---|
| 七段式投喂（`【画幅风格】【场景资产】【核心人物】【站位声明】【时间轴分镜】【音效】【强制禁止项】`） | 我们挂参考图就固定走 **Ref2VA 六段式**，加栏组装不上 |
| `C33` 每镜必须标 `\d+mm` 焦段 | 我们红线第 2 条**禁焦段**，H3 只认身体裁切线，写焦段会被拍成 1:1 微距 |
| `C1` 段时长 ≤30s、`duration-and-pacing-law.md` 25~30 秒满载 | 我们单段 ≤240 帧 / 10 秒，超了模型吞镜成定格 |
| `scripts/check_locks.py` 的 A 锁（模型版本） | 只认 Seedance 2.5 / 2.0，写 H3 直接 L6 FAIL |
| `M0/M1/M2` 素材形态承诺"不持有图" | 我们 `gen_asset.py` 自己出图，契约相反 |
| 时间轴账的 Seedance 整数秒口径 | 我们用 **17k+5 帧网格**（5.167 / 7.292 / 8.0），整数秒会撞 `H-02` |

### 17.3 消化的标准动作

搬一条 = 四个动作，缺一个就不算：

1. 从 vendor 对应的 md 里读**判据原文 + 病灶实测例**（别只看标题）；
2. 改写成 H3 口径（换字段、换单位、换阈值）；
3. 落进脚本（`validate_storyboard.py` / `check_scene.py`），并跑正例 + 负例各一次；
4. 记进 17.1 表格的状态列 + 第十六节版本记录。

---

## 十八、门禁台（V2.10.0 · 出处 OneTake v2.27.0，只借判据不借环境）

`scripts\gate.py`，纯标准库，一个命令管一件事。铁律全文与「不该搬的四条」见 `references\gate-铁律.md`。

**为什么加**：EP01 二十七镜连跑几轮，返工全出在同三个位置——首帧本身就错（花型、胡须笔、方块嘴）、批次放行前没人拦、出了问题靠人眼发现。这三个位置各有一道可机检的门，以前全靠记性。

### 18.1 九阶段与台账

```
P0 立项锁 → P1 剧本 → P2 资产卡 → P3 分镜 → P4 前端校验 → K1 首帧定版 → P5 出片 → P6 质检 → D1 交付
```

`gate.py init` 在 `<作品>\_台账\gate\` 建六个文件：`stage_ledger.json`（阶段/批准人/跳过理由/history）、`host_profile.json`（环境自检）、`workflow_ledger.jsonl`（工作流指纹）、`keyframe_ledger.jsonl`（首帧签字）、`batch_ledger.jsonl`（放行）、`ratio.json`（出片率）。

规矩只有一条：**上一阶段没 approved，下一阶段 `stage` 直接拒**。要跳必须 `--skip-reason`，要批必须 `--by`。

### 18.2 四道新门

| 门 | 命令 | 拦什么 | 判据 |
|---|---|---|---|
| 环境自检 | `probe --config 配置.json` | 网关离线、工作流 md5 不符、台账不可写 → **阻断 P5**；没 ffmpeg → 降级退 3 | 阻断与降级分开，降级项进交付清单 |
| 首帧定版 | `keyframe ... --sign` | 灰光冷光首帧、没签字、签字后图又被改 | 色温 `R-B ≥ +10` 且暖占比 `≥ 20%`，同批极差 `≤ 12`；结构/视线/i2v 三项都要显式 `ok` |
| 批次放行 | `batch --batch f --refs a.png b.png` | P4 没过、首帧没签、工作流未锁、网关离线 | 四条全过才写 `batch_ledger` |
| 真运动 | `motion 成片.mp4` | 站桩、慢镜、一张静图糊弄 | 256×144 灰度、6fps 帧差中位数 `≥5.0` 过，`<3.0` 判废 |

`ratio` 不算门，是交付必报项：生成素材总秒 ÷ 成片秒，超过 2.0 就在交付清单里写清返工浪费。

### 18.3 三条反假绿灯

1. **签字绑 sha256**：签完再改图，签字立刻作废，`batch` 会拦。防止「签的是上一版、跑的是这一版」。
2. **降级退 3，不是退 0**：没 ffmpeg 就说降级，不许报「色温全过」。
3. **只判可判的**：色温、帧差、字数、结构能算；「脸像不像、手在不在肩上、好看不好看」永远人看 `semantic_sheet.jpg`，脚本不替人下结论。

### 18.4 打断恢复

隔天回来、换对话、换机器，第一条命令：

```powershell
& $PY "$S\scripts\gate.py" status --project $P
```

它给三件事：哪几段过了、卡在哪一段、下一步做什么；顺带报自检状态、工作流记录数、已签首帧数、上次的有效出片率。**不凭记忆往下做**——这是 OneTake §0.0.3 唯一一条我原样搬过来的规矩。
