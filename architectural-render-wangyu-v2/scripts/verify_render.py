"""Create full-frame architectural comparison images and an aspect-ratio report."""
import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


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


def verify(base, render, out_dir, style=None):
    """Write one review set. Reuse only matching, intact outputs and never overwrite files."""
    out_dir = Path(out_dir).resolve()
    report_path = out_dir / 'verify.json'
    overlay_path = out_dir / 'verify_overlay.png'
    sheet_path = out_dir / ('compare_triptych.jpg' if style else 'compare_diptych.jpg')
    base_info, base_im = _read(base)
    render_info, render_im = _read(render)
    style_info, style_im = _read(style, panel_only=True) if style else (None, None)
    bw, bh = base_im.size
    rw, rh = render_im.size
    delta = abs(rw * bh - bw * rh)
    report = dict(schema=1, base=base_info, render=render_info, style=style_info,
                  ratio_diff_pct=100 * delta / (rh * bw), ratio_warning=bool(delta),
                  note='仅比较显示宽高比。机位、轮廓、楼层和开口位置需人工查看叠图。',
                  overlay_path=str(overlay_path), comparison_path=str(sheet_path),
                  report_path=str(report_path))
    out_dir.mkdir(parents=True, exist_ok=True)
    if any(out_dir.iterdir()):
        if report_path.is_file():
            previous = json.loads(report_path.read_text(encoding='utf-8'))
            if (isinstance(previous, dict) and all(previous.get(k) == v for k, v in report.items())
                    and overlay_path.is_file() and sheet_path.is_file()
                    and previous.get('overlay_sha256') == _digest(overlay_path)
                    and previous.get('comparison_sha256') == _digest(sheet_path)):
                return previous
        raise ValueError(f'验收目录已有其他版本或文件不完整，请改用独立新目录。{out_dir}')

    # Neither crop nor stretch. Leave unmatched pixels showing the unblended base.
    fitted = ImageOps.contain(render_im, base_im.size, Image.Resampling.LANCZOS)
    x, y = (bw - fitted.width) // 2, (bh - fitted.height) // 2
    box = (x, y, x + fitted.width, y + fitted.height)
    overlay = base_im.copy()
    overlay.paste(Image.blend(base_im.crop(box), fitted, 0.5), (x, y))
    report.update(overlay_size=[bw, bh], render_box=list(box))
    panels = [('BASE', base_im)]
    if style_im is not None:
        panels.append(('STYLE', style_im))
    panels.append(('RESULT', render_im))
    sheet = _comparison(panels)
    with overlay_path.open('xb') as stream:
        overlay.save(stream, format='PNG')
    with sheet_path.open('xb') as stream:
        sheet.save(stream, format='JPEG', quality=94, subsampling=0)
    report.update(comparison_size=list(sheet.size), overlay_sha256=_digest(overlay_path),
                  comparison_sha256=_digest(sheet_path))
    with report_path.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base', type=Path, required=True)
    p.add_argument('--render', type=Path, required=True)
    p.add_argument('--out-dir', type=Path, required=True)
    p.add_argument('--style', type=Path)
    try:
        report = verify(**vars(p.parse_args()))
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
