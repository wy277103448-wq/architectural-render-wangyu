"""Shared read-only SketchUp camera access, cache checks and safe JSON writes."""
import ctypes as c
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ref, num, dbl, boolean, addr = c.c_void_p, c.c_size_t, c.c_double, c.c_bool, c.byref
vec = dbl * 3


def check_saved(model, strict):
    # Only inspect titles for the matching model. Never interact with the SketchUp UI.
    cmd = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
           "Get-Process -Name SketchUp -ErrorAction SilentlyContinue | "
           "ForEach-Object { $_.MainWindowTitle }; exit 0")
    try:
        exe = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        titles = subprocess.check_output([str(exe), '-NoProfile', '-NonInteractive', '-Command', cmd],
                                         encoding='utf-8-sig', timeout=10,
                                         creationflags=subprocess.CREATE_NO_WINDOW)
    except (KeyError, UnicodeError, OSError, subprocess.SubprocessError) as exc:
        message = '无法检查 SketchUp 未保存标记，请确认磁盘文件已保存。'
        if strict:
            raise SystemExit(message) from exc
        print(message, file=sys.stderr)
        return
    if any(model.stem.casefold() in line.casefold() and '*' in line for line in titles.splitlines()):
        print('SketchUp 同名窗口有未保存标记 *，当前只能读取磁盘版本，请先保存。', file=sys.stderr)
        if strict:
            raise SystemExit(3)


def required(fn, obj, typ=ref):
    value = typ()
    code = fn(obj, addr(value))
    if code or (typ is ref and not value.value):
        raise ValueError(f'{fn.__name__} failed (SDK status {code})')
    return value.value


def refs(su, obj, kind, prop):
    n = required(getattr(su, kind + 'GetNum' + prop), obj, num)
    if not n:
        return []
    out, got = (ref * n)(), num()
    if getattr(su, kind + 'Get' + prop)(obj, num(n), out, addr(got)) or got.value != n:
        raise ValueError(f'Cannot read all {prop}')
    return [ref(p) for p in out]


def scene_name(su, scene):
    value = ref()
    if su.SUStringCreate(addr(value)):
        raise ValueError('SUStringCreate failed')
    try:
        if su.SUSceneGetName(scene, addr(value)):
            raise ValueError('Cannot read scene name')
        n = required(su.SUStringGetUTF8Length, value, num) + 1
        buf = c.create_string_buffer(n)
        if su.SUStringGetUTF8(value, num(n), buf, addr(num())):
            raise ValueError('Cannot decode scene name')
        return buf.value.decode('utf-8')
    finally:
        su.SUStringRelease(addr(value))


def camera_info(su, camera):
    p, t, u = vec(), vec(), vec()
    if su.SUCameraGetOrientation(camera, p, t, u) or not all(map(math.isfinite, (*p, *t, *u))):
        raise ValueError('Cannot read valid SketchUp camera orientation')
    perspective = required(su.SUCameraGetPerspective, camera, boolean)
    twopt = required(su.SUCameraGet2D, camera, boolean)
    aspect = dbl()
    # The API returns NO_DATA for a free viewport.
    code = su.SUCameraGetAspectRatio(camera, addr(aspect))
    if code not in (0, 9) or not math.isfinite(aspect.value) or aspect.value < 0:
        raise ValueError(f'Cannot read camera aspect (SDK status {code})')
    result = dict(eye=[x * .0254 for x in p], target=[x * .0254 for x in t], up=list(u),
                  perspective=perspective, twopt=twopt, aspect=aspect.value or None,
                  isheight=None, fov=None, h=0.0)
    if perspective:
        result['isheight'] = required(su.SUCameraGetFOVIsHeight, camera, boolean)
        result['fov'] = required(su.SUCameraGetPerspectiveFrustumFOV, camera, dbl)
        if not 0 < result['fov'] < 180:
            raise ValueError('Invalid perspective field of view')
    else:
        h = required(su.SUCameraGetOrthographicFrustumHeight, camera, dbl)
        if not math.isfinite(h) or h <= 0:
            raise ValueError('Invalid orthographic height')
        result['h'] = h * .0254
    if twopt:
        if not perspective:
            raise ValueError('Unsupported two-point orthographic camera')
        center = vec()
        if su.SUCameraGetCenter2D(camera, center) or not all(map(math.isfinite, center[:2])):
            raise ValueError('Two-point camera: could not read center2d')
        scale = required(su.SUCameraGetScale2D, camera, dbl)
        if not math.isfinite(scale) or scale <= 0:
            raise ValueError('Two-point camera: invalid scale2d')
        result.update(center2d=center[:2], scale2d=scale)
    return result


def read_frame(su, holder, model=False):
    """Read scene-local overlays. An explicit zero clears an older HyLan frame."""
    if model:
        getter = su.SUModelGetAttributeDictionary
    else:
        su.SUSceneToEntity.restype = ref
        holder = ref(su.SUSceneToEntity(holder))
        getter = su.SUEntityGetAttributeDictionary
    if not holder.value:
        return {}
    for namespace in (b'WangyuSafeFrame', b'HyLanSafeFrame'):
        attributes = ref()
        if getter(holder, namespace, addr(attributes)) or not attributes.value:
            continue

        def number(key):
            tv = ref()
            if su.SUTypedValueCreate(addr(tv)):
                raise ValueError('Cannot read saved safe frame')
            try:
                if su.SUAttributeDictionaryGetValue(attributes, key, addr(tv)):
                    return None
                for kind, ctype in [('Double', dbl), ('Int32', c.c_int32), ('Float', c.c_float)]:
                    value = ctype()
                    if not getattr(su, 'SUTypedValueGet' + kind)(tv, addr(value)):
                        return float(value.value)
                return None
            finally:
                su.SUTypedValueRelease(addr(tv))
        ratio = number(b'aspect')
        if ratio is None:
            continue
        viewport = number(b'viewport_aspect')
        if ratio != 0 and not 0.05 <= ratio <= 20:
            raise ValueError('Invalid saved safe-frame ratio')
        if viewport is not None and not 0.01 <= viewport <= 100:
            raise ValueError('Invalid saved viewport ratio')
        return dict(source=namespace.decode(), aspect=ratio, viewport=viewport)
    return {}


def apply_frame(info, frame):
    if not frame:
        return
    native = info['aspect']
    source = native or frame['viewport']
    target = frame['aspect'] or source
    if target:
        info.update(native_aspect=native, aspect=target, frame_source_aspect=source,
                    frame_owner=frame['source'])
        if not source:
            info['frame_warning'] = 'Missing original viewport. Check framing against SketchUp.'


def read_cameras(su, model):
    cameras = {}
    def add(name, obj, fn, saved):
        if not saved:
            cameras[name] = {'saved': False, 'error': 'Scene does not save a camera'}
            return
        try:
            info = camera_info(su, ref(required(fn, obj)))
            apply_frame(info, read_frame(su, obj, model=name == 'active'))
            if name != 'active':
                info['saved'] = True
            cameras[name] = info
        except (AttributeError, ValueError) as exc:
            cameras[name] = {'saved': False, 'error': str(exc)}
            print(f'Camera {name!r} blocked: {exc}', file=sys.stderr)
    add('active', model, su.SUModelGetCamera, True)
    for i, page in enumerate(refs(su, model, 'SUModel', 'Scenes')):
        name = scene_name(su, page) or f'scene_{i}'
        while name in cameras:
            name = f'{name}_{i}'
        add(name, page, su.SUSceneGetCamera, required(su.SUSceneGetUseCamera, page, boolean))
    if not any(v.get('saved', True) for v in cameras.values()):
        raise ValueError('No usable camera. Check SDK support and saved camera metadata.')
    return cameras


def identity(su, model, path):
    """Screen for stale caches without triangulating faces. Not proof of unchanged geometry."""
    root = ref(required(su.SUModelGetEntities, model))
    box = (dbl * 6)()
    if su.SUEntitiesGetBoundingBox(root, addr(box)):
        raise ValueError('Cannot verify model bounds')
    counts = {k: required(getattr(su, 'SUEntitiesGetNum' + k), root, num)
              for k in ['Faces', 'Groups', 'Instances']}
    counts.update({k: required(getattr(su, 'SUModelGetNum' + k), model, num)
                   for k in ['Layers', 'Materials', 'ComponentDefinitions', 'GroupDefinitions']})
    evidence = []
    for prop, kind in [('Groups', 'SUGroup'), ('Instances', 'SUComponentInstance')]:
        to_entity = getattr(su, kind + 'ToEntity')
        to_entity.restype = ref
        for obj in refs(su, root, 'SUEntities', prop):
            transform = (dbl * 16)()
            if getattr(su, kind + 'GetTransform')(obj, transform):
                raise ValueError('Cannot verify root component transforms')
            pid = required(su.SUEntityGetPersistentID, ref(to_entity(obj)), c.c_int64)
            evidence.append((kind, pid, [round(v, 8) for v in transform]))
    visibility = [required(su.SULayerGetVisibility, layer, boolean)
                  for layer in refs(su, model, 'SUModel', 'Layers')]
    signature = json.dumps([sorted(evidence), visibility], allow_nan=False).encode()
    return dict(version=1, path_sha256=hashlib.sha256(os.fsencode(os.path.normcase(str(path.resolve())))).hexdigest(),
                counts=counts, bounds_inches=[round(x, 6) for x in box],
                instances_layers_sha256=hashlib.sha256(signature).hexdigest())


def file_version(path):
    s = path.stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns


def atomic_json(path, value, indent=2):
    tmp = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as f:
            tmp = Path(f.name)
            json.dump(value, f, ensure_ascii=False, allow_nan=False, indent=indent)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
