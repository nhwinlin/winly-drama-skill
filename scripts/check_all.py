# -*- coding: utf-8 -*-
"""
check_all.py —— 一键前端校验（V2.3.0 新增，V2.4.1 加第 4 道，V2.5.3 加剧本层）

把 P4 的几道门收成一个命令，省得每次记一串参数：

  0) 剧本层            check_script.py（画面左右 / 台词段归属 / 标称句数 / 剧本↔分镜）
                       ↑ 只在给了 --script 时跑；剧本自相矛盾，分镜必抄错
  1) 分镜硬规则        validate_storyboard.py（v3 稿的代跑官方 8 项也在这里，
                       人物层 P-08/P-09 也在这一步）
  2) 六段式组装 + 官方校验  mk_prompt.py --check
  3) 资产卡（场景四查 + 道具单实例锁 + 分镜串景 + 槽位一致）  check_scene.py
  4) 出片预演           run_ep.py --dry-run（三道锁 + 组装 + 双校验，不提交）
                        ↑ 只在给了 --config 时跑；没给就不许据此直接提交

用法：
    python check_all.py --project <作品根> --json <分镜.json> --script <剧本.md>
    python check_all.py --project <作品根> --json EP01-P1-琴行-v4.json --config <配置.json>
    python check_all.py --project <作品根> --json <分镜.json> --no-assets

全部产物的退出码：任意一道门不过 = 1；全绿 = 0。
`--no-assets` 用于还没建 assets.json 的早期稿（只跑前两道）。

注意：本脚本只做「稿子对不对」，不做「画面好不好看」；最后那道「人眼」
（.md 交接快照、左右手持物、悬崖边之类的实拍可行性）它替不了。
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
    ap.add_argument("--config", default="",
                    help="出片配置；给了才跑第 4 道 run_ep --dry-run（只预演，不提交）")
    ap.add_argument("--script", default="",
                    help="剧本 md；给了就跑剧本层检查（V2.5.3 起的第 0 道门）")
    a = ap.parse_args()

    root = os.path.abspath(a.project)
    sb = resolve_storyboard(root, a.json)
    if not sb:
        print("× 找不到分镜：%s" % a.json)
        return 2

    print("作品 %s" % root)
    print("分镜 %s" % sb)

    results = []
    if a.script:
        sc = resolve_storyboard(root, a.script)
        if not sc:
            print("× 找不到剧本：%s" % a.script)
            return 2
        print("剧本 %s" % sc)
        results.append(("0 剧本层", run("0/5 剧本层（画面左右 / 台词段归属 / 标称句数 / 剧本↔分镜）",
                                      ["check_script.py", sc, "--storyboard", sb])))
    else:
        print("\n! 没给 --script：剧本层没查。剧本一旦自相矛盾，分镜怎么改都是把同一处错抄下去。")
    results.append(("1 分镜硬规则", run("1/5 分镜硬规则（含官方 8 项代跑）",
                                      ["validate_storyboard.py", sb])))
    results.append(("2 六段式组装", run("2/5 六段式组装 + 官方校验",
                                      ["mk_prompt.py", sb, "--check"])))
    if a.no_assets:
        print("\n! 跳过资产卡校验（--no-assets）")
    else:
        results.append(("3 资产卡", run("3/5 资产卡（场景四查 + 道具单实例锁 + 分镜串景 + 槽位一致）",
                                      ["check_scene.py", "--project", root, "--json", sb,
                                       "--storyboard-dir", os.path.dirname(sb)]
                                      + (["--config", a.config] if a.config else []))))
    if a.config:
        results.append(("4 出片预演", run("4/5 出片预演（三道锁 + 组装 + 双校验，不提交）",
                                        ["run_ep.py", "--config", a.config,
                                         "--project", root, "--dry-run"])))
    else:
        print("\n! 第 5 道 run_ep --dry-run 没跑（没给 --config）：校验通过也不许直接提交")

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
    print("\n  已跑的几道全绿。")
    if a.config:
        print("  还剩第 5 道人眼：过一遍 .md 的交接快照与左右手持物，再报三个数给用户确认。")
    else:
        print("  但第 4 道没跑，结论还不是「可提交」：")
        print("    python run_ep.py --config <配置.json> --project <作品根> --dry-run")
    return 0


if __name__ == "__main__":
    sys.exit(main())
