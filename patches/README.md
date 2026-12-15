# patches

这里放**对第三方节点包的手工改动**。它们不属于本项目代码，但生产线依赖它们；插件被升级、重装、换机器后，按这里补回去。

## h3-decode-cache-stack.patch

| 项 | 内容 |
|---|---|
| 目标文件 | `custom_nodes/ComfyUI-H3-Continuum/decode_cache/nodes.py`（`H3DecodeCacheHelper`，即工作流 344 节点） |
| 改的是 | `_stack_video()`：把「所有段 padding 到最长 latent 再拼一个 batch」改成「**按 latent 长度分组，同长才拼**，每组按 `总帧数 // 段数` 切回各段，不做任何 padding」 |
| 为什么要改 | 原实现 padding 回来的行数对不上装配计划（8 段解出 1672 个单帧行 + padding 帧），装配器直接抛 `ValueError: decoded chunk counts do not match assembly_plan`。分组后 8 段（1400 帧）解码 **118.52 → 19.24 s** |
| 基准文件 | 原文件 11,444 B（`/tmp/nodes.py.bak_stackpad`）；打完后 11,801 B，md5 `5b6d80d24c200c5d6232fd2524f7fc72`。补丁是对这个版本生成的，插件自身版本一变就不一定干净合入 |

### 用法

在 **实际在跑的那个 ComfyUI 实例**的 `custom_nodes` 目录里（不是整合包里的静态副本）：

```bash
cd <ComfyUI 运行目录>/custom_nodes
git apply -p1 /path/to/patches/h3-decode-cache-stack.patch
# 没有 git 时：
patch -p1 < /path/to/patches/h3-decode-cache-stack.patch
```

补丁头的路径是 `a/ComfyUI-H3-Continuum/decode_cache/nodes.py`，所以 `-p1` 恰好剩下 `ComfyUI-H3-Continuum/decode_cache/nodes.py`。

**改完必须重启 ComfyUI**（`H3_DECODE_UNLOAD` / `H3_DECODE_STACK` 都是启动时读的环境变量）。SP 卡死切勿 `kill -9`，只重启整机。

### 验证

启动时带 `H3_DECODE_STACK=1`，跑一条 8 段片，日志里应该看到：

```
[STACK] T=52 chunks=3 frames/chunk=175 decode ...
[STACK] T=57 chunks=3 frames/chunk=192 decode ...
[STACK] T=62 chunks=2 frames/chunk=209 decode ...
[STACK] done 8 chunks in 19.24s
```

装配后仍是 175.00 帧/段、1400 帧、58.336 s，`h3qc.py` 的 T1–T8 全过。

### 回滚

```bash
git apply -R -p1 < .../patches/h3-decode-cache-stack.patch
# 或直接拿插件原版覆盖
git -C <ComfyUI-H3-Continuum> checkout -- decode_cache/nodes.py
```

回滚后 `H3_DECODE_STACK=1` 会重新爆装配器那个 `ValueError`——不开这个开关则一切正常（只是解码慢）。
