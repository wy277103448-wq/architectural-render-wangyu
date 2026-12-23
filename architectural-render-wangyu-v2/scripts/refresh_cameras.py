"""Read saved cameras or update a matching export after a camera-only change."""
import argparse
import ctypes as c
import json
import os
from pathlib import Path
import sys
sys.dont_write_bytecode = True
from camera_utils import atomic_json, check_saved, file_version, identity, read_cameras


def sync(cache, signature, cameras, model):
    scene_path, camera_path = cache / 'scene.json', cache / 'cameras.json'
    lock = cache / '.refresh.lock'
    with open(lock, 'x', opener=lambda p, flags: os.open(p, flags | os.O_TEMPORARY)):
        if scene_path.is_symlink() or camera_path.is_symlink():
            raise ValueError('Unsafe cache link')
        scene = json.loads(scene_path.read_text(encoding='utf-8-sig'))
        if scene.get('version') != 1 or not scene.get('identity'):
            raise ValueError('Old or incomplete cache. Run a full export into a new directory.')
        if scene['identity'] != signature or scene['source'].casefold() != model.name.casefold():
            raise ValueError('Model identity, geometry or visibility changed. Full export required.')
        if not scene.get('transforms') or not all((cache / f'{int(t["key"])}.npz').is_file()
                                                  for t in scene['transforms']):
            raise ValueError('Geometry cache incomplete. Full export required.')
        previous = scene['cameras']
        if json.loads(camera_path.read_text(encoding='utf-8-sig')) != previous:
            raise ValueError('Camera files disagree. Full export required.')
        scene['cameras'] = cameras
        # scene.json is the authoritative snapshot. Commit it last.
        atomic_json(camera_path, cameras)
        try:
            atomic_json(scene_path, scene, indent=None)
        except BaseException:
            atomic_json(camera_path, previous)
            raise



def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('model', type=Path)
    ap.add_argument('--dll', type=Path, required=True)
    ap.add_argument('--sync-cache', type=Path)
    ap.add_argument('--strict-saved', action='store_true')
    ap.add_argument('--camera-only-confirmed', action='store_true',
                    help='Confirm only cameras changed; no geometry, materials or visibility edits')
    a = ap.parse_args()
    if a.sync_cache and not a.camera_only_confirmed:
        ap.error('Sync requires --camera-only-confirmed. If unsure, run a full export.')
    source = a.model.resolve(strict=True)
    dll = a.dll.resolve(strict=True)
    if os.name != 'nt' or c.sizeof(c.c_void_p) != 8 or source.suffix.lower() != '.skp':
        ap.error('Expected Windows x64 and a SketchUp .skp model')
    check_saved(source, a.strict_saved)
    before = file_version(source)
    with os.add_dll_directory(str(dll.parent)):
        su = c.CDLL(str(dll))
        su.SUInitialize()
        model = c.c_void_p()
        try:
            code = su.SUModelCreateFromFile(c.byref(model), str(source).encode('utf8'))
            if code:
                raise ValueError(f'Cannot read model. SDK status {code}')
            cameras = read_cameras(su, model)
            if a.sync_cache:
                signature = identity(su, model, source)
        finally:
            if model.value:
                su.SUModelRelease(c.byref(model))
            su.SUTerminate()
    if before != file_version(source):
        raise ValueError('Model changed while reading. Check saved file and retry.')
    if a.sync_cache:
        sync(a.sync_cache.resolve(strict=True), signature, cameras, source)
        print(f'Updated {len(cameras)} camera records; geometry reused.')
    else:
        print(json.dumps(cameras, ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (OSError, KeyError, ValueError, AttributeError) as exc:
        sys.exit(str(exc))
