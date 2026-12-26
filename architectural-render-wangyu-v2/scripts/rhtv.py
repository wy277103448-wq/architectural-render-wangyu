"""RunningHub CLI: prepare a V3 node, submit once, download and compare images locally."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

sys.dont_write_bytecode = True
from prepare_node import LEGACY_MODEL, MODEL, build_node, prompt_text
from rh_download import download


def uuid7():
    return str(uuid.UUID(int=((time.time_ns() // 1_000_000) << 80) | (7 << 76)
                         | (secrets.randbits(12) << 64) | (2 << 62) | secrets.randbits(62)))


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, data):
    # Never replace run IDs. A second submit must fail before executing a command.
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        ready = Path(tmp) / "record"
        ready.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        if os.name == "nt":
            ready.rename(path)  # atomic and refuses existing destinations on Windows
        else:
            os.link(ready, path)


def cli(*args):
    root = Path.home() / ".runninghub-canvas"
    env = os.environ.copy()
    for key in ("NODE_PATH", "NODE_OPTIONS", "NODE_DEBUG", "NODE_DEBUG_NATIVE"):
        env.pop(key, None)
    if os.name == "nt":
        # Use the installed CLI launcher with its registered runtime, avoiding cmd.exe
        # argument expansion and PowerShell 7 module paths inherited by Windows PS 5.
        env.pop("PSMODULEPATH", None)  # os.environ.copy() uppercases keys on Windows.
        exe = read(root / "installations.json")["entries"]["cli:default"]["node"]
        command = [exe, str(root / "bin/rhtvcli.mjs")]
    else:
        command = [shutil.which("rhtvcli") or str(root / "bin/rhtvcli")]
    proc = subprocess.run([*command, *args], capture_output=True, env=env,
                          encoding="utf-8", errors="replace", timeout=660,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    # The CLI may print a pending receipt and a final result on separate lines.
    rows = []
    for line in proc.stdout.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    result = rows[-1] if rows else {}
    if proc.returncode or not result or result.get("error") or result.get("ok") is False:
        code = (result.get("error") or {}).get("code")
        if not code:
            match = re.search(r"(?m)^([A-Z][A-Z_]{3,}):", proc.stderr)
            code = match[1] if match else f"CLI_EXIT_{proc.returncode}"
        raise RuntimeError(str(code))
    return result["data"] if result.get("ok") is True else result


def node_data(project, node):
    result = cli("node", node, "-p", project, "--include", "params,inputs")
    items = result["items"]
    if len(items) != 1 or items[0]["nodeKey"] != node:
        raise RuntimeError("未找到唯一的目标节点")
    return items[0]["data"]


def check(plan, *, recovering=False):
    cfg = plan["draft"]["generator"]
    allowed = (MODEL, LEGACY_MODEL) if recovering else (MODEL,)
    if cfg["count"] not in (1, 2, 4) or cfg["model"] not in allowed:
        raise RuntimeError("本地计划的模型或张数有误，新任务默认使用全能图片 V3 经济版")
    node = node_data(plan["project"], plan["node"])
    actual = node["params"]
    if (node["model"]["modelCode"] != cfg["model"] or node["model"]["mode"] != "image-image"
            or node.get("count", cfg["count"]) != cfg["count"]
            or actual.get("aspectRatio") not in (None, "")
            or any(actual.get(k) != v for k, v in cfg["params"].items())
            or [i["sourceNodeKey"] for i in node["inputs"]] != plan["inputs"]):
        raise RuntimeError("模型、参数或底图与参考图的顺序发生变化，请核对该节点")
    return node["status"]


def quote(plan):
    est = cli("node", "estimate", plan["node"], "-p", plan["project"], *plan["billing"])
    items = est.get("details", [])
    if (not est.get("canRun") or est.get("status") != "AVAILABLE"
            or not est.get("billingContext", {}).get("quoteMatchesExecutionScope")
            or len(items) != 1 or items[0].get("nodeId") != plan["node"]
            or items[0].get("executionCount") != plan["draft"]["generator"]["count"]
            or items[0].get("modelCode") != MODEL or not est.get("inputHash")):
        raise RuntimeError("报价、运行次数或计费范围未能核实，未提交")
    return dict(executionCount=items[0]["executionCount"], **{
        k: est[k] for k in ("inputHash", "billingContext", "totals", "billingMode")})


def prepare(a):
    draft = build_node(prompt_text(a.prompt), a.name, a.base_id, a.style_id, a.count)
    model = cli("model", MODEL, "--type", "image")
    props = model["schema"]["properties"]
    if (not model.get("available") or model.get("modelCode") != MODEL
            or a.count not in model["generateNum"] or model.get("unsupportedFields")
            or props["aspectRatio"].get("default") is not None):
        raise RuntimeError("请核对全能图片 V3 经济版是否可用，以及当前自适应画幅设置")
    gen = draft["generator"]
    argv = ["node", "create", draft["name"], "--type", "image", "-p", a.project,
            "--model", MODEL, "--x", str(a.x), "--y", str(a.y), "-s", f"count={a.count}"]
    for key, value in gen["params"].items():
        spec = props[key]
        if spec.get("readOnly") or (spec.get("options") and
                                    value not in [o["value"] for o in spec["options"]]):
            raise RuntimeError(f"该模型不支持参数 {key}")
        argv += ["--prompt", value] if key == "prompt" else ["-s", f"{key}={value}"]
    ids = [item["id"] for item in draft["inputs"]["add"]]
    for source in ids:
        argv += ["--left", source]
    if a.preview:
        return {"status": cli(*argv, "--preview")["status"], "inputs": ids}
    billing = ["--billing-scope", "personal"]
    if a.team_id and a.team_id != "0":
        billing = ["--billing-scope", "team", "--team-id", a.team_id]
    cmd = uuid7()
    save(a.work / "edit.json", {"project": a.project, "commandId": cmd, "count": a.count,
                               "billing": billing, "inputs": ids})
    result = cli(*argv, "--command-id", cmd)
    if result.get("status") != "APPLIED":
        raise RuntimeError(f"请先核对原命令 {cmd} 的结果")
    plan = dict(project=a.project, node=result["nodeKey"], inputs=ids, draft=draft, billing=billing)
    if a.base_image:
        # Local verification inputs only. Do not append paths to the prompt or CLI arguments.
        plan["verificationInputs"] = {"base": str(a.base_image),
                                      "style": str(a.style_image) if a.style_image else None}
        if a.material_id:
            plan["verificationInputs"]["material_id"] = str(a.material_id)
    save(a.work / "node.json", plan)
    if check(plan) != "idle":
        raise RuntimeError("新节点状态异常")
    est = {}
    if a.quote:
        est = quote(plan)
        save(a.work / "quote.json", est)
    return {"project": a.project, "node": plan["node"], "count": a.count, **est}


def submit(work, plan):
    if (work / "request.json").exists():
        raise RuntimeError("已有请求号，请用 resume 查询原任务")
    edit = read(work / "edit.json")
    if "count" in edit and (edit["count"] != plan["draft"]["generator"]["count"]
                            or any(edit[k] != plan[k] for k in ("project", "billing", "inputs"))):
        raise RuntimeError("项目、账户、素材或张数与建节点记录不同，未提交")
    if check(plan) != "idle" or ((work / "quote.json").exists() and quote(plan) != read(work / "quote.json")):
        raise RuntimeError("节点状态或报价已变化，未提交")
    rid = uuid7()
    save(work / "request.json", {"runRequestId": rid, "project": plan["project"],
                                 "node": plan["node"], "billing": plan["billing"]})
    print("runRequestId", rid, flush=True)
    try:
        result = cli("node", "run", plan["node"], "-p", plan["project"], *plan["billing"],
                     "--run-request-id", rid, "--no-wait")
    except (subprocess.TimeoutExpired, RuntimeError) as exc:
        if isinstance(exc, RuntimeError) and str(exc) not in {"RUN_REQUEST_IN_PROGRESS", "OUTCOME_UNKNOWN"}:
            raise
        return  # collect() only queries this request ID
    if result.get("taskId"):
        remember_task(work, rid, result)


def remember_task(work, rid, result):
    if result.get("runRequestId", rid) != rid or not result.get("taskId"):
        raise RuntimeError(f"请求 {rid} 尚未确认受理，仅可用 resume 继续查原请求")
    if (work / "quote.json").exists() and result.get("inputHash") and result["inputHash"] != read(work / "quote.json")["inputHash"]:
        raise RuntimeError(f"已受理任务 {result['taskId']} 与报价输入不一致，请核对，勿重新提交")
    save(work / "task.json", {"taskId": result["taskId"], "runRequestId": rid})


def collect(work, plan, timeout):
    req = read(work / "request.json")
    if any(req[k] != plan[k] for k in ("project", "node", "billing")):
        raise RuntimeError("任务与画布信息不一致")
    rid = req["runRequestId"]
    deadline = time.monotonic() + timeout
    while not (work / "task.json").exists():
        response = cli("run-request", rid, "--json")
        if response.get("taskId"):
            remember_task(work, rid, response)
            break
        if (response.get("status") not in {"NOT_ACCEPTED", "PENDING", "IN_PROGRESS", "UNKNOWN"}
                or time.monotonic() >= deadline):
            raise RuntimeError(f"请求 {rid} 状态为 {response.get('status')}，未获得任务号，勿重新提交")
        time.sleep(15)
    task = read(work / "task.json")
    if task["runRequestId"] != rid:
        raise RuntimeError("任务回执不匹配")
    print("taskId", task["taskId"], flush=True)
    while True:
        response = cli("results", task["taskId"], "--json")
        if response.get("taskId") != task["taskId"] or response.get("canvasId") != plan["project"]:
            raise RuntimeError("返回了其他任务或画布")
        if response["status"] not in {"RUNNING", "PENDING", "QUEUED", "ACCEPTED"}:
            break
        if time.monotonic() >= deadline:
            raise RuntimeError("等待超时，原任务仍在执行，请用 resume 继续")
        time.sleep(15)
    plans = response.get("plans", [])
    outputs = [o for p in plans for o in p.get("outputs", [])]
    if response["status"] != "SUCCESS":
        codes = [o.get("code") for o in outputs if o.get("code")]
        raise RuntimeError(f"{response.get('code') or codes} {response.get('errorMessage') or response['status']}")
    if (not plans or response.get("hasMore")
            or any(p["nodeId"] != plan["node"] or p["status"] != "SUCCESS" for p in plans)
            or any(o.get("code") != 0 for o in outputs) or check(plan, recovering=True) != "finished"):
        raise RuntimeError("该任务与当前节点结果尚未对齐，请复查，勿重新生成")
    result = fetch(work, plan["project"], plan["node"], plan["draft"]["generator"]["count"],
                   task, [o.get("url") for o in outputs])
    return verify_downloads(work, result, **plan.get("verificationInputs", {}))


def fetch(work, project, node, count, task=None, urls=None):
    receipt = work / "download.json"
    if receipt.exists():
        previous = read(receipt)
        if (previous["project"] == project and previous["node"] == node
                and previous.get("task") == task and len(previous["files"]) == count
                and all(Path(f[k]).is_file() for f in previous["files"] for k in ("original", "png"))):
            return previous
        raise RuntimeError("目录中已有其他或不完整的下载记录，请在新目录单独下载")
    result = download(cli, project, node, work / "成图", expected_count=count, expected_urls=urls)
    result.update(project=project, node=node, task=task)
    save(receipt, result)
    return result


def verify_downloads(work, result, base=None, style=None, material_id=None):
    """Keep the download receipt independent of local verification and its optional files."""
    if not base:  # Compatibility with work directories prepared without local image paths.
        return result
    checks = []
    for i, item in enumerate(result["files"], 1):
        out_dir = work / "verify" / f"result-{i:02d}"
        check_result = {"index": i, "directory": str(out_dir)}
        try:
            from verify_render import deliver, verify
            report = verify(Path(base), Path(item["original"]), out_dir,
                            style=Path(style) if style else None)
            check_result.update(status="ready", report=report)
            if report.get("ratio_warning"):
                check_result.update(status="warning", warning="成图宽高比与底图不一致，请核对画面范围。")
        except Exception as exc:
            # Never lose paid results or abandon the other images because QA failed.
            detail = re.sub(r'https?://\S+', '[URL]', str(exc))[:500]
            check_result.update(status="failed", warning=(
                f"第 {i} 张已下载，文件检查失败。保留成图，只需补做本地检查，勿重新生成。"
                f" {type(exc).__name__}: {detail}"))
        else:
            folder = "最终交付" if len(result["files"]) == 1 else f"最终交付_{i:02d}"
            try:
                check_result["delivery"] = deliver(report, work / folder, material_id)
            except Exception as exc:
                # Packaging can be retried offline without affecting verification or billing.
                detail = re.sub(r'https?://\S+', '[URL]', str(exc))[:500]
                check_result["delivery"] = dict(status="failed", warning=(
                    f"第 {i} 张已下载，四图整理失败。请在本地补齐，勿重新生成。{detail}"))
        checks.append(check_result)
    return {**result, "verification": checks}


def delivery_summary(result):
    """Short local receipt for chat. Full records remain available on disk."""
    files = result["files"]
    checks = {item["index"]: item for item in result.get("verification", [])}
    items = []
    for n, record in enumerate(files, 1):
        check = checks.get(n, {})
        report = check.get("report", {})
        delivery = check.get("delivery", {})
        info = report.get("render", {})
        item = dict(index=n, format=info.get("format", record.get("format")),
                    size=info.get("display_size", [record.get("width"), record.get("height")]),
                    status=delivery.get("status", check.get("status", "downloaded")))
        if delivery.get("directory"):
            item["directory"] = delivery["directory"]
        else:
            item["original"] = record["original"]
        if report.get("ratio_warning"):
            item["ratio_warning"] = True
            if delivery.get("layer_box"):
                item["layer_box"] = delivery["layer_box"]
        warnings = [r["warning"] for r in (check, delivery) if r.get("warning")]
        if warnings:
            item["warnings"] = warnings
        items.append(item)
    return {"count": len(files), "results": items}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    subs = parser.add_subparsers(dest="action", required=True)
    for action in ("prepare", "run", "resume", "download"):
        p = subs.add_parser(action, allow_abbrev=False)
        p.add_argument("--work", required=True, type=Path, help="项目内本次出图的独立目录")
        if action in ("run", "resume", "download"):
            p.add_argument("--brief", action="store_true", help="仅返回技术状态、格式、尺寸和交付位置")
        if action in ("prepare", "download"):
            p.add_argument("--project", required=True, help="画布 ID")
            p.add_argument("--count", type=int, choices=(1, 2, 4), default=1)
            p.add_argument("--base-image", type=Path, help="用于下载后本地检查的底图路径")
            p.add_argument("--style-image", type=Path, help="用于三联对比的本地参考图路径")
            p.add_argument("--material-id", type=Path, help="交付用本地材质颜色通道，默认取底图旁的 passes/material_id.png")
        if action == "prepare":
            p.add_argument("--prompt", required=True, type=Path)
            p.add_argument("--name", required=True)
            p.add_argument("--base-id", required=True)
            p.add_argument("--style-id")
            p.add_argument("--team-id")
            mode = p.add_mutually_exclusive_group()
            mode.add_argument("--preview", action="store_true", help="仅预览建节点指令，不生成")
            mode.add_argument("--quote", action="store_true", help="仅在需要预估费用时查询并保存报价")
            p.add_argument("--x", type=int, default=800)
            p.add_argument("--y", type=int, default=200)
        if action in ("run", "resume"):
            p.add_argument("--timeout", type=int, default=1200)
        if action == "download":
            p.add_argument("--node", required=True)
    a = parser.parse_args()
    a.work = a.work.resolve()
    if a.work.is_relative_to(Path(__file__).resolve().parents[1]):
        parser.error("请选择技能目录之外的项目工作目录")
    if a.action == "prepare":
        a.prompt = a.prompt.resolve()
    if a.action in ("prepare", "download"):
        if a.style_image and (not a.base_image or (a.action == "prepare" and not a.style_id)):
            parser.error("--style-image 需要 --base-image，prepare 时还需 --style-id")
        if a.material_id and not a.base_image:
            parser.error("--material-id 需要 --base-image")
        # Resolve relative paths in the caller's directory before switching to the work folder.
        for option in ("base_image", "style_image", "material_id"):
            path = getattr(a, option)
            if path is not None:
                if a.action == "prepare" and not path.is_file():
                    parser.error(f"找不到本地检查图片 {path}")
                setattr(a, option, path.resolve())
        a.work.mkdir(parents=True, exist_ok=True)
    os.chdir(a.work)
    if a.action == "prepare":
        return prepare(a)
    if a.action == "download":
        result = fetch(a.work, a.project, a.node, a.count)
        result = verify_downloads(a.work, result, a.base_image, a.style_image, a.material_id)
    else:
        plan = read(a.work / "node.json")
        if a.action == "run":
            submit(a.work, plan)
        result = collect(a.work, plan, a.timeout)
    return delivery_summary(result) if a.brief else result


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        print(json.dumps(main(), ensure_ascii=False, indent=2))
    except subprocess.TimeoutExpired:
        sys.exit("CLI 超时，保留原请求号，仅查询状态。")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        sys.exit(re.sub(r'https?://\S+', '[URL]', str(exc)))
