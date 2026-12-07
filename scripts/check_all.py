# -*- coding: utf-8 -*-
"""
check_all.py —— 一键前端校验（V2.3.0 新增）

把 P4 的几道门收成一个命令，省得每次记四串参数：

  1) 分镜硬规则        validate_storyboard.py
  2) 六段式组装 + 官方校验  mk_prompt.py --check
  3) 资产卡（场景四查 + 道具单实例锁 + 分镜串景）  check_scene.py

用法：
    python check_all.py --project <作品根> --json <分镜.json>
    python check_all.py --project <作品根> --json EP01-P1-琴行-v4.json
    python check_all.py --project <作品根> --json <分镜.json> --no-assets

全部产物的退出码：任意一道门不过 = 1；全绿 = 0。
`--no-assets` 用于还没建 assets.json 的早期稿（只跑前两道）。

注意：本脚本只做「稿子对不对」，不做「画面好不好看」。
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def run(label, argv):
    print("\n" + "=" * 74)
    print("  >> %s" % label)
    print("=" * 74)
    p = subprocess.run([PY] + argv, cwd=HERE)
    return p.returncode


def resolve_storyboard(root, arg):
    if os.path.isabs(arg) and os.path.exists(arg):
        return arg
    for base in ("剧本\\原著版", "剧本/原著版", "剧本", "."):
        p = os.path.join(root, base, arg)
        if os.path.exists(p):
            return p
    p = os.path.join(root, arg)
    return p if os.path.exists(p) else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--json", required=True, help="分镜 json（可给相对名，脚本自动在 剧本/原著版 下找）")
    ap.add_argument("--no-assets", action="store_true", help="跳过资产卡校验")
    a = ap.parse_args()

    root = os.path.abspath(a.project)
    sb = resolve_storyboard(root, a.json)
    if not sb:
        print("× 找不到分镜：%s" % a.json)
        return 2

    print("作品 %s" % root)
    print("分镜 %s" % sb)

    results = []
    results.append(("分镜硬规则", run("1/3 分镜硬规则", ["validate_storyboard.py", sb])))
    results.append(("六段式组装", run("2/3 六段式组装 + 官方校验",
                                      ["mk_prompt.py", sb, "--check"])))
    if a.no_assets:
        print("\n! 跳过资产卡校验（--no-assets）")
    else:
        results.append(("资产卡", run("3/3 资产卡（场景四查 + 道具单实例锁 + 分镜串景）",
                                      ["check_scene.py", "--project", root, "--json", sb])))

    print("\n" + "=" * 74)
    print("  汇总")
    print("=" * 74)
    bad = 0
    for name, rc in results:
        print("  %-10s %s" % (name, "通过" if rc == 0 else "不过（退出码 %d）" % rc))
        if rc != 0:
            bad += 1
    if bad:
        print("\n  有 %d 道门没过。改稿 → 重跑本命令，别直接提交。" % bad)
        return 1
    print("\n  全绿，可以进 P5 报三个数给用户确认。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
