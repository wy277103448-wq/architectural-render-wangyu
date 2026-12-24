"""Optional local GIMP 3 Script-Fu finishing. Python validates inputs and packages files."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from PIL import Image

sys.dont_write_bytecode = True
from verify_render import deliver, verify

PRESETS = {
    'natural': [
        dict(name='柔和反差', opacity=74, curves={'value': [0, .008, .2, .179, .52, .54, .83, .86, 1, .993]}),
        dict(name='冷影暖光', opacity=32, curves={'red': [0, 0, .3, .28, .75, .78, 1, 1],
                                              'blue': [0, .015, .25, .28, .75, .73, 1, .988]})],
    'bluehour': [
        dict(name='暮色层次', opacity=85, curves={'value': [0, .01, .22, .17, .56, .50, .82, .855, 1, 1]}),
        dict(name='蓝调与暖窗', opacity=60, curves={'red': [0, 0, .35, .27, .58, .52, .85, .90, 1, 1],
                'green': [0, .01, .3, .27, .72, .72, 1, .99], 'blue': [0, .035, .32, .385, .68, .755, .9, .88, 1, .97]})],
}


def executable(value=None):
    if value or os.getenv('WANGYU_GIMP'):
        return Path(value or os.environ['WANGYU_GIMP']).resolve(strict=True)
    for name in ('gimp-console-3.2', 'gimp-console-3.0', 'gimp-3.2', 'gimp-3.0'):
        path = shutil.which(name)
        if path:
            return Path(path)
    for base in (Path.home() / 'AppData/Local/CodexTools', Path(os.environ.get('ProgramFiles', 'C:/Program Files'))):
        for pattern in ('GIMP*/gimp/bin/gimp-console-3*.exe', 'GIMP*/bin/gimp-console-3*.exe'):
            for path in sorted(base.glob(pattern), reverse=True):
                if path.is_file():
                    return path
    raise FileNotFoundError('请用 --gimp 指定 GIMP 3 控制台路径')


def quote(value):
    text = value.as_posix() if isinstance(value, Path) else str(value)
    if any(ord(ch) < 32 for ch in text):
        raise ValueError('路径或图层名含控制字符')
    return json.dumps(text, ensure_ascii=False)


def decimal(v):
    if type(v) not in (float, int) or not 0 <= v <= 1:
        raise ValueError('曲线坐标应在 0 到 1 之间')
    return f'{v:.8f}'


def script(source, layers, folder):
    with Image.open(source) as im:
        if im.format not in {'PNG', 'JPEG'} or im.mode not in {'RGB', 'RGBA'} or im.getexif().get(274, 1) != 1:
            raise ValueError('请提供方向正常的 RGB PNG 或 JPEG 成图')
        size = im.size
    if not isinstance(layers, list) or not 1 <= len(layers) <= 24:
        raise ValueError('请提供 1 至 24 个图层')
    lines = ['(script-fu-use-v3)', f'(define im (gimp-file-load RUN-NONINTERACTIVE {quote(source)}))',
             '(gimp-image-undo-disable im)', '(define orig (vector-ref (gimp-image-get-layers im) 0))',
             '(gimp-item-set-name orig "原始成图")']
    for i, layer in enumerate(layers):
        key = f'grade{i}'
        curves = layer['curves']
        if not curves or set(curves) - {'red', 'green', 'blue', 'value'}:
            raise ValueError('曲线只支持 red / green / blue / value')
        opacity = layer.get('opacity', 100)
        if type(opacity) not in (float, int) or not 0 < opacity <= 100:
            raise ValueError('图层不透明度应大于 0 且不超过 100')
        lines += [f'(define {key} (gimp-layer-copy orig))', f'(gimp-image-insert-layer im {key} 0 0)',
                  f'(gimp-item-set-name {key} {quote(layer["name"])})',
                  f'(gimp-layer-set-mode {key} LAYER-MODE-NORMAL-LEGACY)',
                  f'(gimp-layer-set-opacity {key} {opacity:.4f})']
        for channel, values in curves.items():
            points = ' '.join(decimal(v) for v in values)
            if not 4 <= len(values) <= 36 or len(values) % 2 or any(
                    round(x, 8) >= round(y, 8) for x, y in zip(values[::2], values[2::2])):
                raise ValueError('曲线需要 2 至 18 对点，横坐标递增')
            lines.append(f'(gimp-drawable-curves-spline {key} HISTOGRAM-{channel.upper()} #({points}))')
        if layer.get('mask'):
            mask = (folder / layer['mask']).resolve(strict=True)
            with Image.open(mask) as alpha:
                if alpha.format != 'PNG' or alpha.size != size or 'A' not in alpha.getbands():
                    raise ValueError('蒙版必须为与成图等大的透明 PNG，使用 Alpha 通道')
            lines += [f'(define m{i} (gimp-file-load-layer RUN-NONINTERACTIVE im {quote(mask)}))',
                      f'(gimp-image-insert-layer im m{i} 0 0)', f'(gimp-image-select-item im CHANNEL-OP-REPLACE m{i})',
                      f'(gimp-image-remove-layer im m{i})',
                      f'(gimp-layer-add-mask {key} (gimp-layer-create-mask {key} ADD-MASK-SELECTION))',
                      '(gimp-selection-none im)']
    for ext in ('xcf', 'psd', 'png'):
        lines.append(f'(gimp-file-save RUN-NONINTERACTIVE im "result.{ext}" #f)')
    return '\n'.join(lines + ['(gimp-image-delete im)', '']), size


def finish(a):
    exe = executable(a.gimp)
    source = a.render.resolve(strict=True)
    layers = json.loads(a.recipe.read_text(encoding='utf-8-sig')) if a.recipe else PRESETS[a.preset]
    scm, size = script(source, layers, a.recipe.resolve().parent if a.recipe else source.parent)
    work = a.out_dir.resolve()
    if work.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError('请使用技能目录之外的新工作目录')
    if a.base:
        a.base.resolve(strict=True)
        (a.material_id or a.base.parent / 'passes/material_id.png').resolve(strict=True)
        if a.style:
            a.style.resolve(strict=True)
    elif a.style or a.material_id:
        raise ValueError('对比和四图交付需要 --base')
    work.mkdir(parents=True, exist_ok=False)
    (work / 'finish.scm').write_text(scm, encoding='utf-8')
    env = os.environ.copy()
    env.update(GEGL_USE_OPENCL='no', GEGL_THREADS='6', LC_ALL='C', LANG='en_US.UTF-8',
               PATH=str(exe.parent) + os.pathsep + env.get('PATH', ''))
    for name in ('GIMP3_DIRECTORY', 'GIMP3_CACHEDIR', 'GIMP3_TEMPDIR'):
        path = work / '.gimp' / name.lower()
        path.mkdir(parents=True)
        env[name] = str(path)
    with (work / 'gimp.log').open('xb') as log:
        result = subprocess.run([str(exe), '-n', '-d', '-f', '-c', '--quit',
            '--batch-interpreter=plug-in-script-fu-eval', '-b', '(load "finish.scm")'],
            cwd=work, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=1200,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    render = work / 'result.png'
    if result.returncode or not all((work / ('result.' + ext)).is_file() for ext in ('png', 'xcf', 'psd')):
        raise RuntimeError(f'GIMP 未完成，请查看 {work / "gimp.log"}')
    with (work / 'result.xcf').open('rb') as f:
        if not f.read(14).startswith(b'gimp xcf'):
            raise RuntimeError('XCF 文件头错误')
    for image in (render, work / 'result.psd'):
        with Image.open(image) as im:
            if im.size != size or (image.suffix == '.psd' and im.n_frames < len(layers)+1):
                raise ValueError('成图尺寸或 PSD 分层检查失败')
            im.verify()
    dest = work / '最终交付'
    if a.base:
        report = verify(a.base, render, work / 'verify', a.style)
        deliver(report, dest, a.material_id)
    else:
        dest.mkdir()
        shutil.copyfile(render, dest / '02_最终成图.png')
    for n, ext in ((5, 'xcf'), (6, 'psd')):
        (work / ('result.' + ext)).rename(dest / f'0{n}_精修分层.{ext}')
    with Image.open(source) as im:
        name = '07_精修前.' + ('png' if im.format == 'PNG' else 'jpg')
    shutil.copyfile(source, dest / name)
    template = Path(__file__).resolve().parents[1] / 'assets/compare.html'
    (dest / '08_滑动对比.html').write_text(template.read_text('utf-8').replace('BEFORE_FILE', name),
                                            encoding='utf-8')
    return {'gimp': str(exe), 'size': size, 'layers': len(layers)+1, 'delivery': str(dest)}


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ('render', 'out-dir', 'base', 'style', 'material-id', 'gimp'):
        p.add_argument('--'+name, type=Path, required=name in ('render', 'out-dir'))
    opts = p.add_mutually_exclusive_group()
    opts.add_argument('--preset', choices=sorted(PRESETS), default='natural')
    opts.add_argument('--recipe', type=Path)
    try:
        print(json.dumps(finish(p.parse_args()), ensure_ascii=False))
    except (KeyError, ValueError, TypeError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        p.error(str(exc))


if __name__ == '__main__':
    main()
