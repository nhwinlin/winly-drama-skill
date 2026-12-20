# 门禁台铁律（gate）· V2.10.0

出处：GitHub `shawn86574-prog/One-Take` v2.27.0（MIT）的 S0–S7 状态机与 P0 错误目录。
**不是照搬**：他那套绑 A2 网关 / 双 7900XTX 三车道 / `CZX_H3天阶` / Concat MCP，换到双 3090 + buqi 直接失效；本文只留与主机无关的判据，全部改写成 H3 口径。

## 一、九阶段一条链

```
P0 立项锁 → P1 剧本 → P2 资产卡 → P3 分镜 → P4 前端校验
          → K1 首帧定版 → P5 出片 → P6 质检 → D1 交付
```

原来的七阶段不动，只多一道 **K1 首帧定版**：首帧是成片的天花板（模型忠实继承首帧的光色、构图、姿态、视线），它不属于「分镜」也不属于「出片」，必须单独一道门、单独签字。

台账在 `<作品>\_台账\gate\`：

| 文件 | 内容 |
|---|---|
| `stage_ledger.json` | 九阶段状态、批准人、跳过理由、history（只追加） |
| `host_profile.json` | 环境自检：网关 / 可见设备 / 工作流 md5 / ffmpeg / 台账可写 / 降级项 |
| `workflow_ledger.jsonl` | 每次锁图：file_sha256 + graph_sha256 + 状态分级 |
| `keyframe_ledger.jsonl` | 每个首帧签字：sha256 + 色温实测 + 结构/视线/i2v 三项 |
| `batch_ledger.jsonl` | 每次放行：批次、首帧清单、时间 |
| `ratio.json` | 有效出片率（生成秒 ÷ 成片秒） |

## 二、十二条铁律

| 号 | 铁律 | 判据 | 出处 | 落点 |
|---|---|---|---|---|
| G-01 | **台账先行** | 没有 `stage_ledger.json` 不开工；上一阶段未 approved 不得进下一阶段；skipped 必须写 `skip_reason` | OneTake §0.0.2 / §4 | `gate.py init` / `stage` |
| G-02 | **打断先对账** | 换会话、换机器、隔天回来，第一条命令是 `gate.py status`，不凭记忆定位进度 | §0.0.3 | `gate.py status` |
| G-03 | **环境自检分阻断与降级** | 网关、工作流库、ffmpeg、台账可写四项；阻断项不解决不许进 P5，降级项写进交付清单 | §0.0.4 | `gate.py probe` |
| G-04 | **工作流指纹锁** | 每次记 `file_sha256` + `graph_sha256`；图被改过而没显式 `--accept` = 拒绝锁 | §0.2.1 | `gate.py workflow` |
| G-05 | **首帧三门槛** | 色温门自动判（R-B ≥ +10、暖占比 ≥ 20%、同批极差 ≤ 12）；结构门、视线门、i2v 预检三项人工签字，缺一项不许签字 | §4.8「首帧即成片」 | `gate.py keyframe --sign` |
| G-06 | **首帧错不许改字救** | 首帧本身错了（花型、比例、多手多人），改 `desc` 救不回来，必须重出首帧再整批重跑 | §4.8 + 本 skill 2.9.0 三类归属 | `keyframe` 重签 + `batch` 重放行 |
| G-07 | **未签不许进批** | 批次放行要 P4 approved + 该批每张首帧有签字且 sha256 未变 + 工作流已锁 + 网关在线 | §0.2.3 投递前三步验活 | `gate.py batch` |
| G-08 | **一镜一状态** | 一句里写两个动作 / 两个机位，模型会把两段都画进一张图（无主巨手、双人叠化就是这么来的） | §4.5 / P0-L | 已有 `F-13`/`F-14` + 教训 4 条 |
| G-09 | **真运动判定** | 像素帧差中位数 ≥ 5.0 才算动了；< 3.0 判废，快切救不了 | §4.6 | `gate.py motion` |
| G-10 | **有效出片率必报** | 生成素材总秒 ÷ 成片秒，每次交付都报；被替代素材的作废秒数一并写 | §6.1.1 第 2 条 | `gate.py ratio` |
| G-11 | **三试停手** | 同一镜改描述 3 次不成立 = 模型先验压制，停手换手段（换参考图 / 换机位 / 换叙事），第四次改字是浪费 | §6 / 本 skill 首帧三次法则 | 人工，`keyframe --note` 留痕 |
| G-12 | **不静默降级** | 任何降级（没 ffmpeg、跳过剧本层、用实验流程）必须落纸并在交付时说明；「没报错」不等于「过了」 | §0.0.4 规则 3 | `probe` 的 `degradations` |

## 三、工作流状态分级

| 状态 | 含义 | 能不能正式生产 |
|---|---|---|
| `verified` | 本项目有产物 + 实测 QC + 用户验收 | 可，限已验证范围 |
| `conditional` | 有产物，但语言 / 分辨率 / 时长没覆盖全 | 仅限已覆盖范围 |
| `experimental` | 只试跑过 | 否，需用户同意并标注 |
| `rejected` | 用户否决或连续失败 | 否 |
| `unsubmittable` | 未登记 / 哈希不符 / 网关拒绝 | 否 |

导演台接管版（`cf20595378d9055e9a19630ddf627467`）当前口径：**conditional**——736×416 / 3 步 / 10 秒段已验证；720P、1080P、单人长对白口型未覆盖。

## 四、不搬的四条（照抄会坏）

| 他的做法 | 为什么不能搬 |
|---|---|
| A2 网关 `card0/card2/tp2` 三车道（`comfyui-alloc.sh`、`:8187/a2/status`） | 我们是双 3090 Ulysses SP 单实例 8188，没有车道概念；照抄会去查一个不存在的端口 |
| 默认流程 `CZX_H3天阶遵循度仿生流` / `角色资产_Qwen21_三图参考` | 我们的唯一通道是 `run_ep.py` + 导演台接管版；换图必须重启 ComfyUI，不是一个 `workflow_id` 就能切 |
| 19 个子 Agent + 三重统一审核 | 单人产能，派活与回收的成本大于收益；留 8 问与 blocking 字段即可 |
| C++ 灰模预演（480 宽 / 12fps / `film.cpp`） | 要手写场景与运镜代码，31 镜的投入产出比不成立；复杂走位继续用「俯视演算 + 分段手绘」 |

另外两条只借概念不借实现：**效能分公式**（`(GPU0×0.5+GPU1×0.5)/T`）——我们瓶颈在排队不在利用率，报「每 10 秒段 ≈ 50 s」更有用；**`validate_h3_prompt.py`**——我们已有 `mk_prompt.py --check` 代跑官方 8 项，重复造轮子会两套口径打架。

## 五、六条命令

```powershell
& $PY "$S\scripts\gate.py" init     --project $P --mode supervised
& $PY "$S\scripts\gate.py" probe    --project $P --config "$P\剧本\配置.json"
& $PY "$S\scripts\gate.py" status   --project $P
& $PY "$S\scripts\gate.py" stage    --project $P P4 approved --by 用户 --artifact "校验报告.json"
& $PY "$S\scripts\gate.py" keyframe --project $P "资产卡\_refs\S01-琴行-H3.png" --sign --structure ok --gaze ok --i2v ok --by 用户
& $PY "$S\scripts\gate.py" batch    --project $P --batch f --refs "资产卡\_refs\a.png" "资产卡\_refs\b.png"
& $PY "$S\scripts\gate.py" motion   成片.mp4
& $PY "$S\scripts\gate.py" ratio    --project $P --final "成片\EP01-V11e.mp4" --segs "成片\segs"
```

退出码：**0 过 / 1 不过 / 2 用法或文件缺失 / 3 降级（降级不算绿）**。看到 3 就去补 ffmpeg，别当通过。

## 六、为什么不用它判断画质

`keyframe` 只算色温，`motion` 只算帧差，`qc_semantic.py` 只出三问清单——**都不给「画面好不好」的结论**。
语义判断给不出可靠退出码，假装能判就是假绿灯。脚本负责把「不可能对的东西」挡在门外（灰光、站桩、未签、图被改过），「对不对」永远是人看 `semantic_sheet.jpg`。
