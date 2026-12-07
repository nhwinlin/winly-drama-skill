# vendor/manju-laoli · 来源与使用规矩

| 项 | 值 |
|---|---|
| 上游 | `https://github.com/lixiaoxiao9888-create/manju-laoli-skill` |
| 镜像版本 | **V8.2.0-SLIM** |
| 上游 HEAD | `5b7befe`（2026-11-26，`docs: 赞助商版块上移至适用场景之后`） |
| 许可 | **MIT**（`Copyright (c) 2026 Short-Drama Director Suite contributors`，见 `manju-laoli/LICENSE`） |
| 体量 | 11 个包 / 约 138 份 md / 4.6 MB |
| 镜像时间 | 2026-12-07 |

## 这是什么

漫剧老李是一套**面向云端 Seedance 七段式**的短剧工业化套装（总控 `short-drama-director` + 10 个子引擎）。我们在 V2.0.0 就把它降级成只读规则库；2.4.0 把它整包镜像进 `vendor/`，为的是**查得到出处、对得上病灶、做得了比对**。

## 三条硬规矩

1. **只读**。不要改 `vendor/manju-laoli/` 下任何文件。要适配，改我们的 `scripts/` 和 `SKILL.md`，并在 `SKILL.md` 第十七节记状态。改了 vendor 就与上游不可比对，下次合并必冲突。
2. **不入口化**。`vendor/manju-laoli/**/scripts/` 里的脚本是 Seedance 口径（`validate_prompt.py` / `audit_contract.py` / `gate_check.py` / `check_locks.py`），跑我们的 H3 稿会误报或直接 FAIL。我们的门只有 `validate_storyboard.py` / `mk_prompt.py` / `check_scene.py` / `check_all.py` / `h3qc.py`。
3. **不抢路由**。整个 vendor 嵌在 `winly-drama/` 内部，不作为独立 skill 注册。任何情况下都不要把 `vendor/manju-laoli/` 整个拷进 skill 根目录——那会变成 11 个可触发技能跟 winly 抢活。

## 哪些能用、哪些不能用

见 `../SKILL.md` 第十七节（17.1 适用 / 17.2 不适用）。一句话：他的**资产层、台账、机检思路**能用；他的**投喂格式、焦段、时长、模型锁**不能用。

## 上游更新怎么办

```powershell
git clone --depth 1 https://github.com/lixiaoxiao9888-create/manju-laoli-skill <临时目录>
# 比对本机与上游（必须加 --strip-trailing-cr，否则会因 CRLF 报上百个假差异）
diff -r --strip-trailing-cr <临时目录> vendor/manju-laoli
```

真差异逐项过一遍：凡改动了我们已适配的条文（见 17.1 状态列），必须重跑对应用例。
