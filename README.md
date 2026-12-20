# winly-drama-skill

Winly Drama — 本地 MiniMax H3 短剧出片生产线（剧本 → 分镜 → 资产图 → 成片 → 质检）

当前版本 **V2.10.8**，八阶段：P0 立项锁 → P1 剧本 → P2 资产 → P3 分镜 → P4 前端校验 → **K1 首帧定版** → P5 出片 → P6 后端质检。

## 脚本

| 脚本 | 干什么 |
|---|---|
| `scripts/run_ep.py` | 一集跑完：三道锁 + 组装 + 双校验 + 提交 ComfyUI |
| `scripts/mk_prompt.py` | 分镜 JSON → 六段式提示词，走官方格式校验 |
| `scripts/validate_storyboard.py` | 分镜硬规则（帧数网格、单段上下限、槽号、主体一致性、**房间基准 / 末态交接 / 方位禁令 / 道具锁 P-01~P-05 / 肢体归属 / 变化向量 P-06~P-07 / B-05 / W-15 / W-16**） |
| `scripts/render_md.py` | JSON → 人读稿 md，展开段内 `cuts`，渲染房间基准与交接快照 |
| `scripts/gen_asset.py` | 出角色卡 / 场景卡 / 道具卡（H3 生图权重，提交前跑资产自检） |
| `scripts/check_scene.py` | **资产卡校验**：场景四查 / 道具单实例锁 / 反打卡 / 分镜串景 |
| `scripts/check_all.py` | **一键前端校验**：分镜硬规则 + 六段式组装 + 资产卡 |
| `scripts/h3qc.py` | 成片抽帧质检 11 项（帧数、画幅、音轨、响度、真峰、黑帧、定格、段缝帧差、段界台阶 T9、段界外断点 T10、色度漂移 T11）—— 只看信号层；宽高走 ffprobe（V2.10.8，512×928 不再「测不到」） |
| `scripts/qc_semantic.py` | **语义核对表**：每段首/中/尾 3 帧 + 三问清单（道具在不在、几只手、几个人）—— 不自动判定 |
| `scripts/gate.py` | **门禁台**（V2.10.0）：九阶段台账、环境自检、首帧三门槛签字、批次放行、工作流指纹锁、真运动判定、有效出片率 |

## 门禁台（V2.10.0）

七个阶段之外多一道 **K1 首帧定版**。台账落在 `<作品>\_台账\gate\`，铁律见 `references\gate-铁律.md`。

```powershell
& $PY "scripts\gate.py" init     --project <作品根>
& $PY "scripts\gate.py" probe    --project <作品根> --config <配置.json>
& $PY "scripts\gate.py" status   --project <作品根>          # 打断/换会话先跑这个
& $PY "scripts\gate.py" keyframe --project <作品根> "资产卡\_refs\S01.png" --sign --structure ok --gaze ok --i2v ok --by 用户
& $PY "scripts\gate.py" batch    --project <作品根> --batch f --refs "资产卡\_refs\a.png"
& $PY "scripts\gate.py" motion   <成片.mp4>
```

退出码 **0 过 / 1 不过 / 2 用法或文件缺失 / 3 降级（降级不算绿）**。只判色温、帧差、字数、结构这些能算的；画面好不好看永远人看 `semantic_sheet.jpg`。

## 资产卡（V2.3.0）

`剧本/assets.json` 里 scene 必须写全四项，prop 必须写全三项：

```json
{
  "key": "S01", "kind": "scene", "file": "S01-琴行-H3.png",
  "place": "a small guitar teaching room, interior only",
  "view": "interior",
  "must_have": ["wooden stool", "music stand", "tall window"],
  "must_not_have": ["roller shutter", "shop sign", "lettering", "street", "corridor"],
  "reverse": { "file": "S01-琴行-反打.png", "prompt": "the opposite wall of the same room ..." }
},
{
  "key": "P01", "kind": "prop", "file": "P01-木吉他.png",
  "state": "no state change",
  "prompt": "A single acoustic guitar standing upright on a flat grey background ..."
}
```

- `must_not_have` 是这个空间的免疫清单。这些词出现在正向提示词里就报错——写了就等于点菜。起因是一次实拍：琴房场景卡自己就是街景，提示词原文写着 `half-lowered corrugated metal roller shutter`，分镜写得再内景，模型照样服从参考图。
- `kind=prop` 走**单实例锁**：一物一卡一 key，不许两件道具共用一张图；提示词必须纯静物（写了人或手就 E），必须写 `state`。
- `reverse` 是**反打盲区母版**：单张卡只拍一面墙，有 180° 反打或推门进出的场景要补一张（同焦段同光向、空镜）。

```powershell
& $PY "scripts\check_scene.py" --project <作品根>
& $PY "scripts\check_scene.py" --project <作品根> --json <分镜.json>
& $PY "scripts\check_all.py" --project <作品根> --json <分镜.json>
```

另外：**H3 生图没有负向提示词**（负向分支被 `ConditioningZeroOut` 清零），写 `no text, no watermark` 排除不掉任何东西。要排除的写进 `must_not_have`，提示词用正面句写干净。

## 分镜的跨段交接（V2.3.0）

多段稿顶层写 `blocking`（五方位各绑一个固定物），段 2 起每段写 `handoff`（camera / anchors / positions / hands，空手也写空手）。下一段开头照抄上一段的快照，不要回头猜。写 `40 degrees`、`frame left`、`画面右侧` 一律报 F-04。

## 用法

把 skill 当通用出片机，作品目录用 `--project` 指过去。完整流程见 `SKILL.md`。

## 规则库（vendor/manju-laoli）

`vendor/manju-laoli/` 是 `lixiaoxiao9888-create/manju-laoli-skill`（V8.2.0-SLIM，HEAD `5b7befe`，MIT）的原样镜像，11 包 / 138 份 md / 3.8 MB，**只读**。

它是"查证为什么"的资料库，不是流程主体：八阶段、六段式、v3 JSON、帧网格仍以本仓库为准。他的 5 条判据与我们物理冲突（七段式投喂、每镜标焦段、单段 30 秒、Seedance 模型锁、M0 不持有图），照抄会坏片——适用与不适用清单见 `SKILL.md` 第十七节，使用规矩见 `vendor/SOURCE.md`。


