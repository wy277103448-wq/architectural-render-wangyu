"""Offline RunningHub regression checks. No real CLI, account, uploads or payments."""
from concurrent.futures import ThreadPoolExecutor
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

from PIL import Image

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
if not (SKILL / "scripts" / "rhtv.py").exists():
    SKILL = SKILL / "architectural-render-wangyu-v2"
sys.path.insert(0, str(SKILL / "scripts"))
import rhtv
from validate_prompt import FIELDS, load_prompt_fields


class TestCanvas(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.work = self.root / "第一版"
        self.base = self.root / "底图.png"
        self.style = self.root / "风格图.jpg"
        Image.new("RGB", (80, 60), "blue").save(self.base)
        Image.new("RGB", (50, 60), "green").save(self.style)
        self.prompt = self.root / "提示词.json"
        self.prompt.write_text(json.dumps(json.loads((SKILL / "examples/exterior_golden.json").read_text("utf-8"))), encoding="utf-8")
        self.amount = "0.75"
        self.node_model = rhtv.MODEL
        self.runs = 0
        self.lost_receipt = False
        self.fail_download = False
        self.start_patch("cli", self.fake_cli)
        self.download = self.start_patch("download", self.fake_download)

    def start_patch(self, name, fn):
        mock = patch.object(rhtv, name, side_effect=fn)
        self.addCleanup(mock.stop)
        return mock.start()

    def fake_cli(self, *args):
        if args[0] == "model":
            return dict(available=True, modelCode=rhtv.MODEL, generateNum=[1, 2, 4],
                        schema={"properties": {key: {} for key in
                                ("aspectRatio", "prompt", "resolution", "thinkingLevel",
                                 "outputFormat", "background")}})
        if args[:2] == ("node", "create"):
            self.assertEqual([args[i + 1] for i, k in enumerate(args) if k == "--left"],
                             ["base", "style"])
            self.assertNotIn(str(self.root), " ".join(args))
            return dict(status="APPLIED", nodeKey="out")
        plan = rhtv.read(self.work / "node.json")
        cfg = plan["draft"]["generator"]
        if args[:2] == ("node", "out"):
            return {"items": [{"nodeKey": "out", "data": {
                "model": {"mode": "image-image", "modelCode": self.node_model},
                "status": "finished" if (self.work / "task.json").exists() else "idle", "params": cfg["params"],
                "inputs": [{"sourceNodeKey": k} for k in ("base", "style")]}}]}
        if args[:2] == ("node", "estimate"):
            return dict(canRun=True, status="AVAILABLE", inputHash="original",
                        details=[dict(nodeId="out", executionCount=cfg["count"], modelCode=rhtv.MODEL)],
                        billingContext={"quoteMatchesExecutionScope": True},
                        totals=[{"currency": "CNY", "amount": self.amount}], billingMode="ACTUAL_USAGE")
        if args[:2] == ("node", "run"):
            self.runs += 1
            self.assertTrue((self.work / "request.json").exists())
            self.assertEqual(args[args.index("--run-request-id") + 1],
                             rhtv.read(self.work / "request.json")["runRequestId"])
            if self.lost_receipt:
                raise RuntimeError("OUTCOME_UNKNOWN")
            return dict(taskId="task", inputHash="original")
        if args[0] == "run-request":
            self.assertEqual(args[1], rhtv.read(self.work / "request.json")["runRequestId"])
            return dict(taskId="task", runRequestId=args[1], inputHash="original")
        if args[0] == "results":
            return dict(taskId="task", canvasId="canvas", status="SUCCESS", plans=[
                dict(nodeId="out", status="SUCCESS", outputs=[{"code": 0, "url": str(i)}
                                                            for i in range(cfg["count"])])])
        self.fail(f"Unexpected mock CLI call: {args}")

    def fake_download(self, cli, project, node, folder, *, expected_count, expected_urls):
        if self.fail_download:
            raise OSError("download interrupted")
        folder.mkdir(parents=True)
        items = []
        for i in range(expected_count):
            path = folder / f"result-{i+1:02d}.png"
            Image.new("RGB", (80 + i, 60), "red").save(path)
            items.append(dict(original=str(path), png=str(path)))
        return {"files": items}

    def invoke(self, action, *args):
        argv = ["rhtv.py", action, "--work", self.work.name, *args]
        with patch.object(sys, "argv", argv), contextlib.chdir(self.root):
            return rhtv.main()

    def prepare(self, with_paths=True, count=1, quote=False):
        paths = ["--base-image", self.base.name, "--style-image", self.style.name] if with_paths else []
        if quote:
            paths.append("--quote")
        self.invoke("prepare", "--project", "canvas", "--name", "node", "--base-id", "base",
                    "--style-id", "style", "--prompt", self.prompt.name, "--count", str(count), *paths)
        return rhtv.read(self.work / "node.json")

    def test_economy_model_in_plan_and_cli(self):
        economy = "image-image-google-nano-banana-3-economy"
        plan = self.prepare()
        self.assertEqual(plan["draft"]["generator"]["model"], economy)
        rhtv.cli.assert_any_call("model", economy, "--type", "image")
        args = next(c.args for c in rhtv.cli.call_args_list if c.args[:2] == ("node", "create"))
        self.assertEqual(args[args.index("--model") + 1], economy)

    def test_remote_model_drift_blocks_submit_and_resume(self):
        plan = self.prepare()
        self.node_model = "image-image-google-nano-banana-3-edit"
        with self.assertRaisesRegex(RuntimeError, "模型"):
            self.invoke("run")
        self.assertFalse((self.work / "request.json").exists())
        self.node_model = plan["draft"]["generator"]["model"]
        rhtv.submit(self.work, plan)
        self.node_model = "image-image-google-nano-banana-3-edit"
        with self.assertRaises(RuntimeError):
            self.invoke("resume")
        self.download.assert_not_called()
        self.assertEqual(self.runs, 1)

    def test_pre_upgrade_standard_job_is_resume_only(self):
        plan = self.prepare(with_paths=False)
        self.node_model = "image-image-google-nano-banana-3-edit"
        plan["draft"]["generator"]["model"] = self.node_model
        (self.work / "node.json").write_text(json.dumps(plan), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "模型"):
            self.invoke("run")
        rhtv.save(self.work / "request.json", dict(runRequestId="original", project=plan["project"],
                                                  node=plan["node"], billing=plan["billing"]))
        self.assertEqual(len(self.invoke("resume")["files"]), 1)
        self.assertEqual(self.runs, 0)
        self.download.assert_called_once()

    def test_default_direct_run_no_estimate(self):
        self.prepare()
        self.assertEqual(self.runs, 0)
        self.invoke("run")
        self.assertEqual(self.runs, 1)
        self.assertFalse((self.work / "quote.json").exists())
        self.assertFalse(any(c.args[:2] == ("node", "estimate") for c in rhtv.cli.call_args_list))

    def test_optional_quote_and_changed_price(self):
        self.prepare(quote=True)
        self.assertEqual(self.runs, 0)
        self.amount = "1.00"
        with self.assertRaisesRegex(RuntimeError, "报价"):
            self.invoke("run")
        self.assertEqual(self.runs, 0)
        self.assertFalse((self.work / "request.json").exists())

    def test_drift_without_quote(self):
        plan = self.prepare()
        plan['draft']['generator']['count'] = 2
        with self.assertRaisesRegex(RuntimeError, '张数'):
            rhtv.submit(self.work, plan)
        self.assertEqual(self.runs, 0)

    def test_canvas_gets_original_compact_json(self):
        expected = load_prompt_fields(self.prompt)[1]
        plan = self.prepare()
        self.assertEqual(plan['draft']['generator']['params']['prompt'], expected)
        args = next(c.args for c in rhtv.cli.call_args_list if c.args[:2] == ('node', 'create'))
        self.assertEqual(args[args.index('--prompt') + 1], expected)
        self.assertEqual(self.runs, 0)

    def test_invalid_prompt_is_offline(self):
        self.prompt.write_text(json.dumps(dict.fromkeys(FIELDS, "bad")), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "质检"):
            self.prepare()
        rhtv.cli.assert_not_called()

    def test_concurrent_submit_exclusive_lock(self):
        plan = self.prepare(quote=True)
        barrier = Barrier(2)
        def concurrent_quote(plan):
            barrier.wait(timeout=10)
            return rhtv.read(self.work / "quote.json")
        with patch.object(rhtv, "quote", concurrent_quote), ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(rhtv.submit, self.work, plan) for _ in range(2)]
        self.assertEqual(sum(isinstance(job.exception(), FileExistsError) for job in jobs), 1)
        self.assertEqual(sum(job.exception() is None for job in jobs), 1)
        self.assertEqual(self.runs, 1)

    def test_missing_task_id_resume_two_images_and_reuse(self):
        (self.root / "passes").mkdir()
        Image.new("RGB", (80, 60), "green").save(self.root / "passes" / "material_id.png")
        plan = self.prepare(count=2)
        self.assertEqual(plan["verificationInputs"], dict(base=str(self.base), style=str(self.style)))
        self.lost_receipt = True
        rhtv.submit(self.work, plan)
        self.assertFalse((self.work / "task.json").exists())
        result = self.invoke("resume")
        self.assertEqual([r["status"] for r in result["verification"]], ["ready", "warning"])
        for i in (1, 2):
            bundle = result["verification"][i-1]["delivery"]
            self.assertEqual(bundle["status"], "ready")
            self.assertEqual(Path(bundle["directory"]), self.work / f"最终交付_{i:02d}")
            self.assertEqual(Path(bundle["files"][1]).read_bytes(),
                             Path(result["files"][i-1]["png"]).read_bytes())
            self.assertEqual(bundle["ratio_warning"], i == 2)
            for path in bundle["files"][1:]:
                with Image.open(path) as layer:
                    self.assertEqual(layer.size, (79 + i, 60))
            self.assertFalse((self.work / "verify" / f"result-{i:02d}" / "verify_overlay.png").exists())
            for name in ("verify.json", "compare_triptych.jpg"):
                self.assertTrue((self.work / "verify" / f"result-{i:02d}" / name).is_file())
        self.assertEqual(self.invoke("resume"), result)
        self.assertEqual(self.download.call_count, 1)
        with self.assertRaisesRegex(RuntimeError, "请求号"):
            self.invoke("run")
        self.assertEqual(self.runs, 1)

    def test_missing_channel_recover_locally_with_no_new_run(self):
        self.prepare()
        checked = self.invoke("run")["verification"][0]
        self.assertEqual(checked["status"], "ready")
        self.assertEqual(checked["delivery"]["status"], "failed")
        self.assertFalse((self.work / "最终交付").exists())
        (self.root / "passes").mkdir()
        Image.new("RGB", (80, 60), "green").save(self.root / "passes" / "material_id.png")
        recovered = self.invoke("resume")["verification"][0]
        self.assertEqual(recovered["delivery"]["status"], "ready")
        self.assertEqual(len(list((self.work / "最终交付").iterdir())), 4)
        self.assertEqual(self.download.call_count, 1)
        self.assertEqual(self.runs, 1)

    def test_failed_download_resume_and_nonfatal_verification(self):
        self.prepare(count=2)
        self.fail_download = True
        with self.assertRaisesRegex(OSError, "download interrupted"):
            self.invoke("run")
        self.assertTrue((self.work / "task.json").exists())
        self.fail_download = False
        conflict = self.work / "verify" / "result-01"
        conflict.mkdir(parents=True)
        (conflict / "other.txt").write_text("keep")
        result = self.invoke("resume")
        self.assertEqual([r["status"] for r in result["verification"]], ["failed", "warning"])
        self.assertIn("勿重新生成", result["verification"][0]["warning"])
        self.assertEqual((conflict / "other.txt").read_text(), "keep")
        self.assertTrue((self.work / "download.json").is_file())
        self.assertTrue(all(Path(i["original"]).is_file() for i in result["files"]))
        self.assertEqual(self.runs, 1)

    def test_legacy_run_without_paths(self):
        self.prepare(with_paths=False)
        result = self.invoke("run")
        self.assertNotIn("verification", result)
        self.assertEqual(self.invoke("resume"), result)
        self.assertEqual(self.runs, 1)

    def test_download_only_add_review_without_generation(self):
        args = ("--project", "canvas", "--node", "out")
        self.assertNotIn("verification", self.invoke("download", *args))
        color_map = self.root / "材质.png"
        Image.new("RGB", (80, 60), "green").save(color_map)
        result = self.invoke("download", *args, "--base-image", self.base.name,
                             "--material-id", color_map.name)
        report = result["verification"][0]["report"]
        delivery = result["verification"][0]["delivery"]
        self.assertEqual(delivery["status"], "ready")
        self.assertEqual(Path(delivery["files"][2]).read_bytes(), color_map.read_bytes())
        self.assertEqual(Path(report["comparison_path"]).name, "compare_diptych.jpg")
        self.assertEqual(self.download.call_count, 1)
        self.assertEqual(self.runs, 0)
        rhtv.cli.assert_not_called()


if __name__ == "__main__":
    unittest.main()
