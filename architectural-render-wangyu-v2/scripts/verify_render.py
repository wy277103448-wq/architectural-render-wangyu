"""Create full-frame architectural comparison images and an aspect-ratio report."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFont, ImageOps
from PIL.PngImagePlugin import PngInfo


def _digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _read(path, panel_only=False):
    path = Path(path).resolve(strict=True)
    with Image.open(path) as im:
        info = dict(path=str(path), format=im.format, width=im.width, height=im.height)
        im.load()
        ImageOps.exif_transpose(im, in_place=True)
        info.update(display_size=list(im.size), ratio=im.width / im.height, sha256=_digest(path))
        if panel_only:
            im.thumbnail((1600, 900), Image.Resampling.LANCZOS)
        if 'A' in im.getbands() or 'transparency' in im.info:
            rgba = im.convert('RGBA')
            rgb = Image.new('RGB', im.size, 'white')
            rgb.paste(rgba, mask=rgba.getchannel('A'))
        else:
            rgb = im.convert('RGB')
    return info, rgb


def _comparison(panels):
    margin, header = 18, 52
    thumbs = [(name, ImageOps.contain(im, (1600, 900), Image.Resampling.LANCZOS))
              for name, im in panels]
    width = sum(max(240, im.width) + margin for _, im in thumbs) + margin
    height = max(im.height for _, im in thumbs)
    sheet = Image.new('RGB', (width, height + 2 * margin + header), (24, 29, 35))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype('arial.ttf', 25)
    except OSError:
        font = ImageFont.load_default()
    x = margin
    for name, im in thumbs:
        w = max(240, im.width)
        draw.text((x, margin + 6), name, fill=(238, 242, 245), font=font)
        sheet.paste(im, (x + (w - im.width) // 2, margin + header + (height - im.height) // 2))
        x += w + margin
    return sheet


def verify(base, render, out_dir, style=None, *, overlay=False):
    """Inspect file metadata and build a comparison. Only an explicit request needs an overlay."""
    out_dir = Path(out_dir).resolve()
    report_path = out_dir / 'verify.json'
    overlay_path = out_dir / 'verify_overlay.png'
    sheet_path = out_dir / ('compare_triptych.jpg' if style else 'compare_diptych.jpg')
    base_info, base_im = _read(base, panel_only=not overlay)
    render_info, render_im = _read(render, panel_only=not overlay)
    style_info, style_im = _read(style, panel_only=True) if style else (None, None)
    bw, bh = base_info['display_size']
    rw, rh = render_info['display_size']
    delta = abs(rw * bh - bw * rh)
    report = dict(schema=2, base=base_info, render=render_info, style=style_info,
                  ratio_diff_pct=100 * delta / (rh * bw), ratio_warning=bool(delta),
                  note='本地文件与画布检查，未评估建筑几何或画面效果。',
                  comparison_path=str(sheet_path), report_path=str(report_path))
    out_dir.mkdir(parents=True, exist_ok=True)
    if any(out_dir.iterdir()):
        if report_path.is_file():
            previous = json.loads(report_path.read_text(encoding='utf-8'))
            # Old work directories may contain a V2.5 overlay. Normal resume only needs the sheet.
            same = ('base', 'render', 'style', 'comparison_path', 'report_path')
            if (isinstance(previous, dict) and previous.get('schema') in (1, 2)
                    and all(previous.get(k) == report[k] for k in same)
                    and sheet_path.is_file() and previous.get('comparison_sha256') == _digest(sheet_path)
                    and previous.get('comparison_size')
                    and (not overlay or (previous.get('overlay_path') == str(overlay_path)
                                         and overlay_path.is_file()
                                         and previous.get('overlay_sha256') == _digest(overlay_path)
                                         and previous.get('overlay_size') and previous.get('render_box')))):
                fields = ['comparison_size', 'comparison_sha256']
                if overlay:
                    fields += ['overlay_path', 'overlay_size', 'render_box', 'overlay_sha256']
                report.update({k: previous[k] for k in fields})
                return report
        raise ValueError(f'检查目录已有其他版本、缺少所需文件或内容变化，请改用独立新目录。{out_dir}')

    if overlay:
        # Keep the base visible outside the centered, uncropped region.
        fitted = ImageOps.contain(render_im, base_im.size, Image.Resampling.LANCZOS)
        x, y = (bw - fitted.width) // 2, (bh - fitted.height) // 2
        box = (x, y, x + fitted.width, y + fitted.height)
        blended = base_im.copy()
        blended.paste(Image.blend(base_im.crop(box), fitted, 0.5), (x, y))
        with overlay_path.open('xb') as stream:
            blended.save(stream, format='PNG')
        report.update(overlay_path=str(overlay_path), overlay_size=[bw, bh],
                      render_box=list(box), overlay_sha256=_digest(overlay_path))
    panels = [('BASE', base_im)]
    if style_im is not None:
        panels.append(('STYLE', style_im))
    panels.append(('RESULT', render_im))
    sheet = _comparison(panels)
    with sheet_path.open('xb') as stream:
        sheet.save(stream, format='JPEG', quality=94, subsampling=0)
    report.update(comparison_size=list(sheet.size),
                  comparison_sha256=_digest(sheet_path))
    with report_path.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    return report


def _write_png(image, path, dpi, metadata):
    """Give Photoshop the render's pixel density, not the source layer's EXIF resolution."""
    options = {'dpi': dpi} if dpi else {}
    if metadata.get('icc_profile'):
        options['icc_profile'] = metadata['icc_profile']
    elif 'srgb' in metadata:
        tags = PngInfo()
        tags.add(b'sRGB', bytes([metadata['srgb']]))
        options['pnginfo'] = tags
    image.info.pop('exif', None)
    image.save(path, format='PNG', **options)


def _deliver_layer(source, dest, base_size, target, dpi, resample):
    """Fit both local layers to the same centered box, without cropping the model."""
    with Image.open(source) as im:
        im.load()
        orientation = im.getexif().get(274, 1)
        ImageOps.exif_transpose(im, in_place=True)
        if im.size != base_size:
            raise ValueError('材质颜色通道与 Base 底图尺寸不一致，请核对机位和裁切范围。')
        if (im.format == 'PNG' and orientation == 1 and im.size == target
                and im.info.get('dpi') == dpi):
            shutil.copyfile(source, dest)
            return [0, 0, *target]
        if im.mode not in ('RGB', 'RGBA'):
            im = im.convert('RGBA' if 'A' in im.getbands() or 'transparency' in im.info else 'RGB')
        fitted = ImageOps.contain(im, target, resample) if im.size != target else im
        x, y = (target[0] - fitted.width) // 2, (target[1] - fitted.height) // 2
        if fitted.size != target:
            layer = Image.new('RGBA', target, (0, 0, 0, 0))
            layer.paste(fitted, (x, y))
        else:
            layer = fitted
        _write_png(layer, dest, dpi, im.info)
        return [x, y, x + fitted.width, y + fitted.height]


def deliver(report, directory, material_id=None):
    """Publish one verified version together, never overwriting an earlier delivery."""
    dest = Path(directory).resolve()
    base, render = report['base'], report['render']
    material = (Path(material_id) if material_id else
                Path(base['path']).parent / 'passes' / 'material_id.png').resolve()
    if not material.is_file():
        raise FileNotFoundError(f'缺少对应的材质颜色通道，请补做或指定 --material-id。{material}')
    with Image.open(material, formats=['PNG']) as im:
        im.verify()
    base_size = tuple(base['display_size'])
    target = tuple(render['display_size'])

    comparison = '01_三联对比.jpg' if report['style'] else '01_双联对比.jpg'
    names = [comparison, '02_最终成图.png', '03_材质颜色通道.png', '04_Base底图.png']
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / 'delivery'
        stage.mkdir()
        shutil.copyfile(report['comparison_path'], stage / comparison)
        if _digest(stage / comparison) != report['comparison_sha256']:
            raise ValueError('对比图已变化，请重新验收。')
        for info in (render, base):
            source = Path(info['path'])
            if _digest(source) != info['sha256']:
                raise ValueError(f'验收后图片已变化，请按最终版本重新验收。{source}')
        with Image.open(render['path']) as im:
            im.load()
            dpi = im.info.get('dpi')
            if im.format == 'PNG' and im.getexif().get(274, 1) == 1:
                shutil.copyfile(render['path'], stage / names[1])
            else:
                ImageOps.exif_transpose(im, in_place=True)
                image = im.convert('RGB') if im.mode == 'CMYK' else im
                _write_png(image, stage / names[1], dpi, im.info)
        box = _deliver_layer(material, stage / names[2], base_size, target, dpi,
                             Image.Resampling.NEAREST)
        base_box = _deliver_layer(base['path'], stage / names[3], base_size, target, dpi,
                                  Image.Resampling.LANCZOS)
        if base_box != box:
            raise ValueError('材质通道与底图的有效范围不同，请检查原始文件。')
        for name in names[1:]:
            with Image.open(stage / name, formats=['PNG']) as check:
                if check.size != target:
                    raise ValueError(f'交付尺寸不符。{name} {check.size} / {target}')
                check.verify()
        if dest.exists():
            if (not dest.is_dir() or {p.name for p in dest.iterdir()} != set(names)
                    or any(not (dest / n).is_file() or _digest(dest / n) != _digest(stage / n)
                           for n in names)):
                raise ValueError(f'保留已有文件，请为本版指定新的交付目录。{dest}')
        else:
            stage.rename(dest)
    return dict(status='ready', directory=str(dest), files=[str(dest / n) for n in names],
                canvas_size=list(target), layer_box=box, ratio_warning=report['ratio_warning'])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base', type=Path, required=True)
    p.add_argument('--render', type=Path, required=True)
    p.add_argument('--out-dir', type=Path, required=True)
    p.add_argument('--style', type=Path)
    p.add_argument('--overlay', action='store_true', help='仅按需在检查目录额外制作几何叠图')
    p.add_argument('--delivery-dir', type=Path, help='将这一版的四张图集中到新目录')
    p.add_argument('--material-id', type=Path, help='默认使用底图旁的 passes/material_id.png')
    args = p.parse_args()
    if args.material_id and not args.delivery_dir:
        p.error('--material-id 需要 --delivery-dir')
    try:
        report = verify(args.base, args.render, args.out_dir, args.style, overlay=args.overlay)
        if args.delivery_dir:
            report['delivery'] = deliver(report, args.delivery_dir, args.material_id)
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
