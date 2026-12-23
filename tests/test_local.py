"""Local V2 regression tests. Run with Python 3.12 and Pillow."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "architectural-render-wangyu-v2"
sys.path.insert(0, str(SKILL / "scripts"))
from prepare_node import FIELDS, build_node, has_frame_spec, prompt_text
from verify_render import verify


class TestLocal(unittest.TestCase):
    def test_skill_assets(self):
        with zipfile.ZipFile(SKILL / 'extras/WangyuSafeFrame.rbz') as rbz:
            self.assertEqual(set(rbz.namelist()), {
                'wangyu_safe_frame.rb', 'wangyu_safe_frame/controller.rb'})
            for f in rbz.namelist():
                self.assertEqual(rbz.read(f), (ROOT / 'sketchup' / f).read_bytes())

    def test_image_roles_and_parameters(self):
        prompt = prompt_text(ROOT / 'examples/daylight.json')
        self.assertEqual(set(json.loads(prompt)), set(FIELDS))
        draft = build_node(prompt, 'day', 'base', 'style')
        self.assertEqual(draft['inputs']['add'], [{'id': 'base'}, {'id': 'style'}])
        self.assertEqual(draft['generator']['count'], 1)
        self.assertEqual(draft['generator']['params'], {
            'prompt': prompt, 'resolution': '4K', 'thinkingLevel': 'high',
            'outputFormat': 'png', 'background': 'auto'})
        self.assertEqual(build_node(prompt, 'day', 'base')['inputs']['add'], [{'id': 'base'}])
        with self.assertRaises(ValueError):
            build_node(prompt, 'day', 'base', 'base')

    def test_prompt_scope(self):
        for text in ('输出 4K', '画面比例 4:3', '16：9', '横版', '重新取景', '4096×3072'):
            self.assertTrue(has_frame_spec(text), text)
        for text in ('3000K 照明', '600×1200 mm 石材', '横向百叶', '竖向窗框', '下午 16:10'):
            self.assertFalse(has_frame_spec(text), text)

    def test_overlay_retains_whole_image_and_preserves_prior_work(self):
        with tempfile.TemporaryDirectory() as d:
            base, render, out = (Path(d) / x for x in ('底图.png', '成图.png', '复核'))
            Image.new('RGB', (80, 60), 'blue').save(base)
            Image.new('RGB', (40, 60), 'red').save(render)
            report = verify(base, render, out)
            self.assertEqual(report['ratio_diff_pct'], 50)
            self.assertEqual(report['render_box'], [20, 0, 60, 60])
            with Image.open(report['overlay_path']) as overlay:
                self.assertEqual(overlay.getpixel((0, 20)), (0, 0, 255))
                self.assertEqual(overlay.getpixel((30, 20)), (127, 0, 127))
            self.assertEqual(verify(base, render, out), report)
            Image.new('RGB', (40, 60), 'white').save(render)
            with self.assertRaises(ValueError):
                verify(base, render, out)
            self.assertEqual(json.loads(Path(report['report_path']).read_text('utf8')), report)


if __name__ == '__main__':
    unittest.main()
