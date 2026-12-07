# B 路改造与回滚说明

2026-12-07

## 一、改了什么

采样链从 **A 路（H3-Continuum 导演台接管）** 换成 **B 路（SequenceForge / H3SeamlessChainSampler）**。

改动只落在 `_tools` 里，**没动 ComfyUI 的任何文件、没改工作流 JSON、没重搭图**。

- `run_ep.py` 新增 `build_api_b()`，与原有 `build_api()`（A 路）并存
- 新增配置 `_tools\configs\EP01-P1-B.json`（A 路配置 `EP01-P1.json` 原样保留）
- 选择哪条路由配置里的 `"engine"` 字段决定：`"A"` 或 `"B"`

B 路**不需要新建 UI 工作流**。`/prompt` 接口收的是 API 格式，`build_api_b()` 直接读
`H3-Continuum-导演台接管版.json` 里的 135/136/142/402/403 五个节点取模型、VAE、CLIP 配置，
再拼出 B 节点的输入。所以模型权重选择和 A 路完全一致，指纹锁对 B 同样有效。

## 二、B 路的实际差异

| 项 | A 路 Continuum | B 路 SequenceForge |
|---|---|---|
| 段缝承接 | 上段**末帧图像**喂下段首帧（视觉重画一遍） | 上段**尾帧 latent** 直切钉入下段头（潜空间接上） |
| 引导帧数 | 无此概念 | 5 / 22 / 39 / 56 可选 |
| 坏尾处理 | 无 | 桥帧门控（拉普拉斯清晰度 + 曝光打分），坏尾自动回退 17/34 帧 |
| 接缝重摇 | 无 | 帧差 > 阈值自动换种子重采 |
| 段首响度 | `audio_continuity` | 每段对齐 ±6dB 钳制 |
| 提示词通道 | `global_prompt` + timeline | 导演台状态 JSON，六段式可直通 |

真正的差别只有**段缝机制**这一条，其余是便利性。六段式格式修正是两条路共用的。

## 三、怎么回滚到 A 路

改一个字段，改回来即可：

```
_tools\configs\EP01-P1-B.json   →  "engine": "B"  改成  "engine": "A"
```

或者干脆用回 `_tools\configs\EP01-P1.json`（那份一直是 A 路，从没被改过）：

```powershell
& "D:\comfyui_V10.3_整合版（绘世）\python\python.exe" `
  "D:\音乐小道童\新故事-我是眼睛有病的道士\_tools\run_ep.py" `
  --config "D:\音乐小道童\新故事-我是眼睛有病的道士\_tools\configs\EP01-P1.json"
```

A 路的代码、配置、三道锁、ComfyUI 工作流**全部完好未动**，回滚是零成本的。

## 四、B 路的风险点（实跑前要知道）

1. **`<Picture k>` 编号对齐**：B 路走"手写完整六段式直通"，不写 `@标签`，后端不会做替换。
   所以正文里的 `<Picture 1/2/3>` 必须与该段 `refs` 数组顺序严格一致，否则图片接错人。
   这条**尚未实跑验证**，第一次出片必须先抽帧核对每个人是谁。

2. **每段只挂本段出场的人**：`build_director_state()` 按分镜 `appears` 字段决定该段挂哪几张图。
   某段的 `appears` 如果对不上任何参考图槽位，会直接报错退出（不裸跑），这是故意的。

3. **SequenceForge 节点需要重启 ComfyUI 才加载**。装是装好了，当前进程没读到。
   没重启时提交会卡在锁三并明确提示，不会静默跑错。

4. **每段时长 ≤ 10 秒**：10.8 秒段长模型撑不住（会把后两个 cut 吞成定格），沿用 A 路结论。

## 五、冒烟验证记录

`_tools\_selftest\test_b_api.py` 用 2 段样例跑通 `build_api_b()`：

- 生成 6 个节点：`10 H3SeamlessChainSampler` + 135/136/142/402/403
- 输入项 34 个（29 个 widget + 5 个连线槽），无空值
- 导演台状态：`mode=多参视频`、`prompts=2`、`segments=2`、`ref_assets=3`
- 每段 `refs` 按 `appears` 正确收缩，`<Picture>` 编号可用

未做：真实提交（等 ComfyUI 重启后）。
