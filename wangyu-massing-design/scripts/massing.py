"""Offline massing prompt compiler and process-local adapter to Wangyu's RunningHub CLI."""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.with_name("architectural-render-wangyu-v2")
TOOLS = SHARED / "scripts"
for tool in ("validate_prompt.py", "prepare_node.py", "rhtv.py"):
    if not (TOOLS / tool).is_file():
        sys.exit(f"缺少共用工具 {TOOLS / tool}，请检查同级 Wangyu 2.7.1 安装。")
sys.path.insert(0, str(TOOLS))
from validate_prompt import unique, has_frame_spec
from prepare_node import build_node

FIELDS = ("keep", "facade", "materials", "look")


def compile_prompt(path):
    obj = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    if not isinstance(obj, dict) or set(obj) != set(FIELDS):
        raise ValueError("体块版需要四项 keep、facade、materials、look")
    values = {}
    for key in FIELDS:
        value = obj[key]
        if not isinstance(value, str) or not value.strip(" \t\n\r。；，"):
            raise ValueError(f"{key} 需要具体描述")
        if re.search(r"[@＠]\s*image\s*\d*", value, re.I):
            raise ValueError(f"{key} 无需写图号，脚本按底图、参考图顺序自动加入")
        if has_frame_spec(value):
            raise ValueError(f"{key} 请去掉画幅参数，构件比例可用文字表述")
        values[key] = " ".join(value.split()).rstrip("。；，")
    prompt = (
        "以 @Image 1 为唯一空间依据。保持机位、透视、构图、场地布局、建筑数量、"
        f"轮廓、高度、退台与已知层数。{values['keep']}。\n"
        "从 @Image 2 提取立面构成、材质表现和摄影风格，按底图的尺度与功能重新排布，"
        f"不移植参考建筑的体量、层数或场景。仅设计未确定的部位。{values['facade']}。\n"
        f"{values['materials']}。\n{values['look']}。"
    )
    if len(prompt) > 100000:
        raise ValueError("提示词超过节点长度限制")
    return prompt


def check(argv):
    parser = argparse.ArgumentParser(description="离线检查四项设计并试建内存草稿，不访问画布")
    parser.add_argument("design", type=Path)
    parser.add_argument("--show", action="store_true", help="显示完整提示词")
    args = parser.parse_args(argv)
    prompt = compile_prompt(args.design)
    draft = build_node(prompt, "体块立面", "base", "reference")
    return prompt if args.show else f"OK · {len(prompt)} 字 · {len(draft['inputs']['add'])} 个输入位 · 离线"


def canvas():
    # Leave the original parser, node checks, receipts and submission code in charge.
    argv = sys.argv[1:]
    guard = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    guard.add_argument("--work", type=Path)
    guard.add_argument("--style-id")
    guard.add_argument("--base-image", type=Path)
    guard.add_argument("--style-image", type=Path)
    guard.add_argument("--material-id", type=Path)
    args, _ = guard.parse_known_args(argv[1:])
    if args.work and args.work.resolve().is_relative_to(ROOT.parent):
        raise ValueError("工作目录应在项目内，不能放在技能库")
    if argv[0] == "prepare" and not set(argv[1:]).intersection({"--help", "-h"}):
        if not args.style_id:
            raise ValueError("体块版需要参考图节点 --style-id")
        if bool(args.base_image) != bool(args.style_image):
            raise ValueError("自动交付时请同时提供 --base-image 和 --style-image")
        if args.base_image and args.base_image.samefile(args.style_image):
            raise ValueError("底图和参考图不能是同一文件")
        if args.base_image:
            channel = args.material_id or args.base_image.parent / "passes" / "material_id.png"
            if not channel.is_file():
                raise ValueError("未找到原始材质通道。纯截图只传两个节点 ID，下载后本地做三联图。")
    import rhtv
    # V2.7.1 imports its compiler by name. Limit substitution to this interpreter and call.
    original = rhtv.prompt_text
    try:
        if argv[0] == "prepare":
            rhtv.prompt_text = compile_prompt
        return json.dumps(rhtv.main(), ensure_ascii=False, indent=2)
    finally:
        rhtv.prompt_text = original


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    argv = sys.argv[1:]
    try:
        if not argv or argv[0] in ("-h", "--help"):
            print("massing.py check design.json [--show] | prepare/run/resume/download --help")
        elif argv[0] == "check":
            print(check(argv[1:]))
        elif argv[0] in ("prepare", "run", "resume", "download"):
            print(canvas())
        else:
            sys.exit("请使用 check、prepare、run、resume 或 download")
    except subprocess.TimeoutExpired:
        sys.exit("CLI 超时。核对原命令或用原目录 resume，勿重提。")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        sys.exit(re.sub(r"https?://\S+", "[URL]", str(exc)))
