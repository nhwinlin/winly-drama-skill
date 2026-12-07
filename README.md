# winly-drama-skill

Winly Drama — 本地 MiniMax H3 短剧出片生产线（剧本 → 分镜 → 资产图 → 成片 → 质检）

当前版本 **V2.2.0**，七阶段：P0 立项锁 → P1 剧本 → P2 资产 → P3 分镜 → P4 前端校验 → P5 出片 → P6 后端质检。

## 脚本

| 脚本 | 干什么 |
|---|---|
| `scripts/run_ep.py` | 一集跑完：三道锁 + 组装 + 双校验 + 提交 ComfyUI |
| `scripts/mk_prompt.py` | 分镜 JSON → 六段式提示词，走官方格式校验 |
| `scripts/validate_storyboard.py` | 分镜硬规则（帧数网格、单段上下限、槽号、主体一致性） |
| `scripts/render_md.py` | JSON → 人读稿 md，展开段内 `cuts` |
| `scripts/gen_asset.py` | 出角色卡 / 场景卡（H3 生图权重，提交前跑场景自检） |
| `scripts/check_scene.py` | **场景四查**：清单完整性 / 提示词自洽 / 分镜串景 |
| `scripts/h3qc.py` | 成片抽帧质检（段缝、黑帧、清晰度） |

## 场景四查（V2.2.0）

`剧本/assets.json` 里 `kind=scene` 的资产必须写全四项：

```json
{
  "key": "S01", "kind": "scene", "file": "S01-琴行-H3.png",
  "place": "a small guitar teaching room, interior only",
  "view": "interior",
  "must_have": ["wooden stool", "music stand", "tall window"],
  "must_not_have": ["roller shutter", "shop sign", "lettering", "street", "corridor"]
}
```

`must_not_have` 是这个空间的免疫清单。这些词出现在正向提示词里就报错——写了就等于点菜。
起因是一次实拍：琴房场景卡自己就是街景，提示词原文写着 `half-lowered corrugated metal roller shutter`，分镜写得再内景，模型照样服从参考图。

```powershell
& $PY "scripts\check_scene.py" --project <作品根>
& $PY "scripts\check_scene.py" --project <作品根> --json <分镜.json>
```

另外：**H3 生图没有负向提示词**（负向分支被 `ConditioningZeroOut` 清零），写 `no text, no watermark` 排除不掉任何东西。要排除的写进 `must_not_have`，提示词用正面句写干净。

## 用法

把 skill 当通用出片机，作品目录用 `--project` 指过去。完整流程见 `SKILL.md`。
