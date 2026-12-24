"""Local V2 regression tests. Run with Python 3.12 and Pillow."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from xml.etree import ElementTree
import zipfile

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "architectural-render-wangyu-v2"
sys.path.insert(0, str(SKILL / "scripts"))
from prepare_node import build_node, prompt_text
from validate_prompt import FIELDS, has_frame_spec
from verify_render import deliver, verify


class TestLocal(unittest.TestCase):
    def test_skill_assets(self):
        with zipfile.ZipFile(SKILL / 'extras/WangyuSafeFrame.rbz') as rbz:
            names = {'wangyu_safe_frame.rb', 'wangyu_safe_frame/controller.rb',
                     'wangyu_safe_frame/toolbar.rb', 'wangyu_safe_frame/features.rb'}
            icons = ['guides', 'export', 'lock', 'custom', 'previous', 'clear', 'scene', 'ratio_4_3', 'ratio_16_9',
                     'ratio_21_9', 'ratio_3_2', 'ratio_1_1', 'ratio_3_4', 'ratio_2_3', 'ratio_9_16']
            names.update(f'wangyu_safe_frame/icons/{icon}.svg' for icon in icons)
            self.assertCountEqual(rbz.namelist(), names)
            for f in rbz.namelist():
                self.assertEqual(rbz.read(f), (ROOT / 'sketchup' / f).read_bytes())
                if f.endswith('.svg'):
                    ElementTree.fromstring(rbz.read(f))

    def test_four_file_delivery_tracks_revision_and_keeps_old_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base, render, style, mask = [root / f'{s}.png' for s in ('底图', '修订', '日景', '分色')]
            for path, color in zip((base, render, style, mask), ('blue', 'red', 'green', '#25ab89')):
                Image.new('RGB', (160, 90), color).save(path)
            folder = root / '最终交付'
            report = verify(base, render, root / '验收', style)
            bundle = deliver(report, folder, mask)
            self.assertEqual(bundle, deliver(report, folder, mask))
            self.assertEqual({p.name for p in folder.iterdir()},
                             {'01_三联对比.jpg', '02_最终成图.png', '03_材质颜色通道.png', '04_Base底图.png'})
            for output, source in zip(bundle['files'], (Path(report['comparison_path']), render, mask, base)):
                self.assertEqual(Path(output).read_bytes(), source.read_bytes())
            Image.new('RGB', (160, 90), 'white').save(render)
            with self.assertRaisesRegex(ValueError, '变化'):
                deliver(report, root / '错误版本', mask)
            self.assertFalse((root / '错误版本').exists())
            revised = verify(base, render, root / '二次验收', style)
            with self.assertRaisesRegex(ValueError, '保留已有文件'):
                deliver(revised, folder, mask)
            second = deliver(revised, root / '第二版', mask)
            for key in (0, 1):
                self.assertNotEqual(Path(bundle['files'][key]).read_bytes(),
                                    Path(second['files'][key]).read_bytes())

    def test_require_matching_material_and_support_jpeg_without_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base, render = root / 'base.png', root / 'photo.jpg'
            Image.new('RGB', (80, 60), 'blue').save(base)
            Image.new('RGB', (160, 120), 'red').save(render)
            report = verify(base, render, root / 'verify')
            folder = root / '最终交付'
            with self.assertRaises(FileNotFoundError):
                deliver(report, folder)
            mask = root / 'passes' / 'material_id.png'
            mask.parent.mkdir()
            Image.new('RGB', (40, 30), 'green').save(mask)
            with self.assertRaisesRegex(ValueError, '尺寸'):
                deliver(report, folder)
            self.assertFalse(folder.exists())
            Image.new('RGB', (80, 60), 'green').save(mask)
            files = deliver(report, folder)['files']
            self.assertEqual(Path(files[0]).name, '01_双联对比.jpg')
            with Image.open(files[1]) as png, Image.open(render) as jpeg:
                self.assertEqual(png.format, 'PNG')
                self.assertEqual(png.size, jpeg.size)
                self.assertEqual(png.tobytes(), jpeg.tobytes())
            for path in files[2:]:
                with Image.open(path) as layer:
                    self.assertEqual(layer.size, (160, 120))

    def test_ps_layers_keep_ids_and_follow_render_pixels_and_density(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base, mask, render = [root / n for n in ('base.png', 'id.png', 'render.png')]
            original = Image.new('RGB', (32, 18), '#202020')
            original.paste('#db8021', (16, 0, 32, 18))
            for path in (base, mask):
                original.save(path, dpi=(72, 72))
            before = mask.read_bytes()
            for size in ((64, 36), (32, 18), (16, 9)):
                width = size[0]
                with self.subTest(size=size):
                    Image.new('RGB', size, 'white').save(render, dpi=(96, 96))
                    report = verify(base, render, root / f'qa-{width}')
                    bundle = deliver(report, root / f'交付-{width}', mask)
                    self.assertEqual(bundle['canvas_size'], list(size))
                    self.assertEqual(bundle['layer_box'], [0, 0, *size])
                    self.assertFalse(bundle['ratio_warning'])
                    _, final, ids, layer = bundle['files']
                    self.assertEqual(Path(final).read_bytes(), render.read_bytes())
                    with Image.open(final) as f, Image.open(ids) as m, Image.open(layer) as b:
                        for img in (m, b):
                            self.assertEqual(img.size, f.size)
                            self.assertEqual(img.info['dpi'], f.info['dpi'])
                        self.assertEqual(m.tobytes(), original.resize(size, Image.Resampling.NEAREST).tobytes())
                        self.assertEqual(b.tobytes(), original.resize(size, Image.Resampling.LANCZOS).tobytes())
                    self.assertEqual(mask.read_bytes(), before)
                    self.assertEqual(base.read_bytes(), before)

    def test_ps_layers_share_transparent_padding_and_respect_exif_orientation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base, mask, render = [root / n for n in ('base.png', 'id.png', 'render.png')]
            Image.new('RGB', (80, 60), 'blue').save(base)
            Image.new('RGB', (80, 60), 'red').save(mask)
            exif = Image.Exif()
            exif[274] = 6
            Image.new('RGB', (100, 60), 'white').save(render, exif=exif)
            report = verify(base, render, root / 'qa')
            bundle = deliver(report, root / 'delivery', mask)
            self.assertTrue(bundle['ratio_warning'])
            self.assertEqual(bundle['canvas_size'], [60, 100])
            self.assertEqual(bundle['layer_box'], [0, 27, 60, 72])
            for i, path in enumerate(bundle['files'][1:]):
                with Image.open(path) as im:
                    self.assertEqual(im.size, (60, 100))
                    if i:
                        self.assertEqual(im.getbbox(), (0, 27, 60, 72))
                        self.assertEqual(im.getpixel((0, 0))[3], 0)
                        self.assertEqual(im.getpixel((59, 99))[3], 0)

    def test_image_roles_and_parameters(self):
        prompt = prompt_text(SKILL / 'examples/exterior_golden.json')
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
        for text in ('输出 4096×3072', '画面比例 4:3', '16：9', '宽高比 2:3', '输出尺寸 2048×2048', '4096×3072 px'):
            self.assertTrue(has_frame_spec(text), text)
        for text in ('3000K 照明', '600×1200 mm 石材', '横向百叶', '竖向窗框', '下午 16:20'):
            self.assertFalse(has_frame_spec(text), text)

    def test_overlay_retains_whole_image_and_preserves_prior_work(self):
        with tempfile.TemporaryDirectory() as d:
            base, render, out = (Path(d) / x for x in ('底图.png', '成图.png', '复核'))
            Image.new('RGB', (80, 60), 'blue').save(base)
            Image.new('RGB', (40, 60), 'red').save(render)
            report = verify(base, render, out, overlay=True)
            self.assertEqual(report['ratio_diff_pct'], 50)
            self.assertEqual(report['render_box'], [20, 0, 60, 60])
            with Image.open(report['overlay_path']) as overlay:
                self.assertEqual(overlay.getpixel((0, 20)), (0, 0, 255))
                self.assertEqual(overlay.getpixel((30, 20)), (127, 0, 127))
            self.assertEqual(verify(base, render, out, overlay=True), report)
            Image.new('RGB', (40, 60), 'white').save(render)
            with self.assertRaises(ValueError):
                verify(base, render, out, overlay=True)
            self.assertEqual(json.loads(Path(report['report_path']).read_text('utf8')), report)


if __name__ == '__main__':
    unittest.main()
