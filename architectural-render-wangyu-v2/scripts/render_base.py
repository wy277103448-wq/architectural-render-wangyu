"""Wangyu V2 · Cycles base and local passes, incorporating HyLan v2.4 rendering work."""
import argparse, json, math, sys
from pathlib import Path
import bpy
from mathutils import Matrix, Vector
import numpy as np


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def default_bundled_hdri():
    hdri_dir = Path(__file__).resolve().parents[1] / 'assets' / 'hdri'
    if hdri_dir.is_dir():
        for ext in ('*.hdr', '*.exr'):
            hits = sorted(hdri_dir.glob(ext))
            if hits:
                return hits[0]
    return None


ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('cache', type=Path)
ap.add_argument('output', type=Path, help='NEW directory for this view')
ap.add_argument('--scene', default='active', help='Use camera from the named saved SU scene, default active')
ap.add_argument('--size', type=int, nargs=2, metavar=('W', 'H'))
ap.add_argument('--long-edge', type=int, help='Target long-edge pixels when aspect is locked (default final=3840, preview=1600)')
ap.add_argument('--2k', dest='is_2k', action='store_true', help='Shortcut for 2560px long-edge base render')
ap.add_argument('--4k', dest='is_4k', action='store_true', help='Explicit 3840px long-edge base render (now default for final)')
ap.add_argument('--materials', type=Path, help='Optional JSON keyed by material number')
ap.add_argument('--mode', default='auto', choices=('auto', 'exterior', 'interior'),
                help='Render mode: auto (detect from names/bounds/camera), exterior, or interior')
ap.add_argument('--interior-fill', action='store_true',
                help='Add very soft shadowless fill for windowless dark interiors')
ap.add_argument('--hdri', type=Path, help='Custom overcast panoramic .hdr or .exr')
ap.add_argument('--procedural', action='store_true', help='Force procedural CIE overcast EXR instead of bundled HDRI')
ap.add_argument('--hdri-saturation', type=float, default=0.18, help='Desaturate HDRI to avoid color cast (0..1)')
ap.add_argument('--ao-strength', type=float, default=None, help='Subtle shader AO blend (default: exterior=0.14, interior=0.10)')
ap.add_argument('--ao-distance', type=float, default=None, help='Shader AO radius in meters (default: exterior=2.5, interior=0.55)')
ap.add_argument('--ao-samples', type=int, default=4, help='Shader AO sample count (default: 4 to prevent diagonal triangle noise)')
ap.add_argument('--ao-only-local', action='store_true', help='Restrict shader AO to the same object only (avoids cross-object overlap darkening)')
ap.add_argument('--smooth-angle', type=float, default=0.0, help='Edge-split smooth angle in degrees (default: 0 = crisp flat shading for SU models)')
ap.add_argument('--no-coplanar-fix', action='store_true', help='Disable automatic duplicate face/instance removal and coplanar micro-offset')
offset_mode = ap.add_mutually_exclusive_group()
offset_mode.add_argument('--auto-coplanar', dest='coplanar_step', action='store_const', const=0.002,
                         help='Opt in to a 2 mm automatic offset for overlapping objects')
offset_mode.add_argument('--coplanar-step', type=float, default=0.0,
                help='Opt in to moving overlapping objects in metres. Zero preserves positions.')
ap.add_argument('--coplanar-max-offset', type=float, default=0.015, help='Maximum cumulative micro-offset in meters (default: 0.015 = 15mm)')
ap.add_argument('--passes', default='material_id', help='Comma-separated control passes: ao,depth,normal,material_id (default: material_id; empty or "none" disables)')
ap.add_argument('--strength', type=float, default=1.0)
ap.add_argument('--exposure', type=float, default=None, help='Exposure value (default: exterior=0.35, interior=1.9)')
ap.add_argument('--samples', type=int)
ap.add_argument('--cpu', action='store_true')
ap.add_argument('--preview', action='store_true', help='Faster preview render (1600px long edge, no .blend file)')
ap.set_defaults(coplanar_step=0.0)
args = ap.parse_args(sys.argv[sys.argv.index('--') + 1:])

base = args.cache.resolve()
geo = read(base / 'scene.json')
if not geo.get('transforms') or geo.get('version') != 1:
    ap.error('Invalid or empty scene')

final = not args.preview
folder = args.output.resolve()
overrides = read(args.materials) if args.materials else {}
cams = geo['cameras']
if args.scene not in cams:
    ap.error(f'Available cameras: {list(cams)}')
camdata = cams[args.scene]
if camdata.get('error'):
    ap.error(str(camdata['error']))
if not camdata.get('saved', True):
    ap.error('The named scene does not save a camera. Choose the saved view or another scene.')
if not isinstance(camdata.get('twopt'), bool) or not isinstance(camdata.get('perspective'), bool):
    ap.error('Missing SU projection type. Re-export the current model.')
twopt = camdata['twopt']
center2d, scale2d = [0.0, 0.0], 1.0
if twopt:
    try:
        c = camdata['center2d']
        if not camdata['perspective'] or len(c) != 2:
            raise ValueError
        center2d = [float(x) for x in c]
        scale2d = float(camdata['scale2d'])
        if not np.isfinite(center2d + [scale2d]).all() or scale2d <= 0:
            raise ValueError
    except (TypeError, ValueError, KeyError, OverflowError):
        ap.error('Two-point perspective needs valid center2d and scale2d. Re-export with V2.')
    print('Two-point view: verify alignment against the native SU frame before generation.', flush=True)

if camdata['perspective']:
    fov = camdata.get('fov')
    if not isinstance(fov, (float, int)) or not 0 < fov < 180 or not isinstance(camdata.get('isheight'), bool):
        ap.error('Missing SU perspective field of view or axis.')
elif not (camdata.get('h') and math.isfinite(camdata['h']) and camdata['h'] > 0):
    ap.error('Missing SU orthographic height.')
if args.is_2k and args.is_4k:
    ap.error('Choose either --2k or --4k.')
if args.long_edge is not None and args.long_edge < 16:
    ap.error('--long-edge must be at least 16 px.')
if not (0 <= args.coplanar_step <= 0.015 and 0 <= args.coplanar_max_offset <= 0.015):
    ap.error('Choose coplanar distances between 0 and 0.015 metres.')
if args.no_coplanar_fix and args.coplanar_step:
    ap.error('Cannot enable offsets with --no-coplanar-fix.')
if not 0 <= args.smooth_angle <= 180:
    ap.error('--smooth-angle must be in [0, 180].')
aspect = camdata.get('aspect') or 0
if not math.isfinite(aspect) or aspect < 0:
    ap.error('Invalid SU frame aspect ratio.')
target_long = args.long_edge or (2560 if args.is_2k else 3840)
if args.size:
    w, h = args.size
    if min(w, h) < 16:
        ap.error('Invalid raster dimensions')
    if aspect > 0 and abs(w - h * aspect) > max(1, aspect) * 0.501:
        ap.error('Requested aspect conflicts with the saved SU safe frame.')
elif aspect > 0:
    w, h = (target_long, round(target_long / aspect)) if aspect >= 1 else (round(target_long * aspect), target_long)
else:
    ap.error('No fixed SU aspect ratio. Supply --size W H using the intended viewport proportions.')

if args.preview:
    limit = min(1600, args.long_edge or 1600)
    k = min(1.0, limit / max(w, h))
    w, h = round(w * k), round(h * k)
if min(w, h) < 16:
    ap.error('Invalid raster dimensions')
eye = np.asarray(camdata['eye'])
bounds = np.array([t['bounds'] for t in geo['transforms']])
scene_min = bounds[:, :3].min(axis=0)
scene_max = bounds[:, 3:].max(axis=0)
scene_span = float(np.max(scene_max - scene_min))
cam_inside = bool(np.all(eye >= scene_min - 0.5) and np.all(eye <= scene_max + 0.5))


def detect_mode(requested):
    if requested != 'auto':
        return requested, 'explicit --mode'
    text = f"{geo.get('source', '')} {base.parent.name} {args.scene}".lower()
    int_kw = ('室内', '客厅', '卧室', '主卧', '次卧', '餐厅', '厨房', '卫生间', '浴室',
              '书房', '办公室', '办公空间', '办公区', '会议室', '大堂', '前台', '展厅室内', '茶室', '样板间',
              '玄关', '阳台内', '酒吧', '咖啡厅', '包厢', '中庭', '会客厅', 'interior', 'living', 'bedroom',
              'kitchen', 'bathroom', 'lobby', 'dining', 'indoor', 'room')
    ext_kw = ('鸟瞰', '总平', '综合体', '办公楼', '写字楼', '外立面', '沿街', '建筑外观', '室外', '街区', '航拍',
              '广场', '园区', '住宅楼', '商业街', 'exterior', 'aerial', 'facade', 'outdoor',
              'masterplan', 'site')
    int_hits = [k for k in int_kw if k in text]
    ext_hits = [k for k in ext_kw if k in text]
    if int_hits and not ext_hits:
        return 'interior', f'keyword match: {int_hits[:3]}'
    if ext_hits and not int_hits:
        return 'exterior', f'keyword match: {ext_hits[:3]}'

    # 几何尺度与材质辅助判断
    mat_names = ' '.join((m.get('name') or '') for m in geo.get('materials', [])).lower()
    mat_int_score = sum(1 for k in ('乳胶漆', '地板', '吊顶', '沙发', '地毯', '床', '窗帘', '纱帘', '灯带', '护墙', 'sofa', 'carpet', 'curtain', 'parquet', 'ceiling') if k in mat_names)
    if scene_span <= 65.0 and cam_inside and mat_int_score >= 2:
        return 'interior', f'small span ({scene_span:.1f}m), camera inside bounds, {mat_int_score} interior materials'
    if scene_span <= 35.0 and cam_inside:
        return 'interior', f'compact span ({scene_span:.1f}m) and camera inside bounds'
    return 'exterior', f'default exterior (span={scene_span:.1f}m, cam_inside={cam_inside})'


render_mode, mode_reason = detect_mode(args.mode)
is_interior = (render_mode == 'interior')
ao_strength_val = (0.10 if is_interior else 0.14) if args.ao_strength is None else args.ao_strength
ao_distance_val = (0.55 if is_interior else 2.5) if args.ao_distance is None else args.ao_distance
exposure_val = (1.9 if is_interior else 0.35) if args.exposure is None else args.exposure
print(f'[Mode] {args.mode} -> {render_mode} ({mode_reason})', flush=True)

front = Vector(np.asarray(camdata['target']) - eye)
front.normalize()
right = front.cross(Vector(camdata['up'])).normalized()
R = np.array([right, right.cross(front), front], dtype=float)
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
from frame_math import projection
if camdata.get('frame_warning'):
    print('[Safe frame]', camdata['frame_warning'], flush=True)
ortho, lens, shift_x, shift_y = projection(camdata, w, h, scale2d, center2d)
if not camdata['perspective'] and not ortho:
    ap.error('Missing orthographic camera height')

if not (np.isfinite(eye).all() and np.allclose(R @ R.T, np.eye(3), atol=1e-4) and np.linalg.det(R) < 0 and 1 <= lens <= 5000):
    ap.error('Invalid camera orientation or focal length')

selected_hdri = None
if args.hdri:
    if not args.hdri.is_file() or args.hdri.suffix.lower() not in ('.hdr', '.exr'):
        ap.error('Supply an overcast .hdr or .exr panorama')
    selected_hdri = args.hdri.resolve()
elif not args.procedural:
    selected_hdri = default_bundled_hdri()

wanted_passes = [p.strip().lower() for p in (args.passes or '').split(',') if p.strip() and p.strip().lower() != 'none']
unknown = set(wanted_passes) - {'ao', 'depth', 'normal', 'material_id'}
if unknown:
    ap.error('Unknown pass: ' + ', '.join(sorted(unknown)))
valid_passes = list(dict.fromkeys(p for p in wanted_passes if p != 'material_id'))
want_mat_id = 'material_id' in wanted_passes

folder.mkdir(parents=True, exist_ok=False)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.name = '阴天底图_v2'
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
if not args.cpu:
    prefs = bpy.context.preferences.addons['cycles'].preferences
    for backend in ['OPTIX', 'CUDA', 'HIP', 'METAL', 'ONEAPI']:
        try:
            prefs.compute_device_type = backend
            prefs.refresh_devices()
            if any(d.type == backend for d in prefs.devices):
                for d in prefs.devices:
                    d.use = d.type == backend
                sc.cycles.device = 'GPU'
                print('Cycles backend:', backend, flush=True)
                break
        except (TypeError, ValueError, RuntimeError):
            continue

sc.cycles.samples = args.samples or ((64 if final else 16) if is_interior else (48 if final else 12))
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.015 if final else 0.04
sc.cycles.adaptive_min_samples = (24 if final else 8) if is_interior else (20 if final else 6)
sc.cycles.use_denoising = True
sc.cycles.denoiser = 'OPENIMAGEDENOISE'
sc.cycles.max_bounces = 8 if is_interior else 4
sc.cycles.diffuse_bounces = 6 if is_interior else 3
sc.cycles.glossy_bounces = 4 if is_interior else 2
sc.cycles.transmission_bounces = 6 if is_interior else 2
sc.cycles.transparent_max_bounces = 12 if is_interior else 8
sc.cycles.sample_clamp_indirect = 6 if is_interior else 4
sc.cycles.use_light_tree = False
sc.cycles.seed = 17
sc.render.resolution_x = w
sc.render.resolution_y = h
sc.render.resolution_percentage = 100
sc.render.film_transparent = False
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_mode = 'RGB'
sc.render.image_settings.color_depth = '8'
sc.render.image_settings.compression = 20
sc.render.filter_size = 1.22
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = 'AgX - Medium Low Contrast'
sc.view_settings.gamma = 1.025
sc.unit_settings.system = 'METRIC'
sc.view_settings.exposure = exposure_val

ORI = np.round(np.median((bounds[:, :3] + bounds[:, 3:]) / 2, axis=0))
radius = np.linalg.norm(np.maximum(abs(bounds[:, :3] - eye), abs(bounds[:, 3:] - eye)), axis=1).max()

dcam = bpy.data.cameras.new('机位')
cam = bpy.data.objects.new(dcam.name, dcam)
sc.collection.objects.link(cam)
sc.camera = cam
dcam.sensor_fit = 'HORIZONTAL'
dcam.sensor_width = 36
dcam.lens = lens
dcam.shift_x = shift_x
dcam.shift_y = shift_y
if ortho:
    dcam.type = 'ORTHO'
    dcam.ortho_scale = ortho
dcam.clip_start = 0.025
dcam.clip_end = max(2000, 2 * radius)
dcam.passepartout_alpha = 1
dcam.dof.use_dof = False
cam.location = eye - ORI
cam.rotation_euler = Matrix((R[0], R[1], -R[2])).transposed().to_euler()

world = bpy.data.worlds.new('柔和阴天_v2')
sc.world = world
if bpy.app.version < (5, 0, 0):
    world.use_nodes = True
wnodes = world.node_tree.nodes
wlinks = world.node_tree.links
bg = wnodes.get('Background')
env = wnodes.new('ShaderNodeTexEnvironment')
env.location = (-600, 280)


def overcast_procedural():
    width, height = 512, 256
    z = np.sin(np.pi * ((np.arange(height) + 0.5) / height - 0.5))
    lum = 0.59 * (1 + 2 * np.maximum(z, 0))
    lum[z < 0] = 0.59 + 0.22 * z[z < 0]
    px = np.ones((height, width, 4), dtype=np.float32)
    px[:, :, :3] = lum[:, None, None] * np.array([0.953, 0.978, 1.0])
    light = bpy.data.images.new('Overcast', width=width, height=height, float_buffer=True)
    light.pixels.foreach_set(px.ravel())
    light.file_format = 'OPEN_EXR'
    light.filepath_raw = str(folder / 'overcast.exr')
    light.save()
    return light


def pack(image):
    if final and not image.packed_file:
        image.pack()
        image.filepath = '//maps/' + Path(image.filepath).name
    return image


env_label = 'Procedural overcast EXR'
if selected_hdri is not None:
    env.image = pack(bpy.data.images.load(str(selected_hdri)))
    env_label = selected_hdri.name
else:
    env.image = pack(overcast_procedural())

# 对真实 HDRI 做柔和去饱和处理，确保中性无偏色
hsv = wnodes.new('ShaderNodeHueSaturation')
hsv.location = (-280, 280)
hsv.inputs['Saturation'].default_value = max(0.0, min(1.0, args.hdri_saturation)) if selected_hdri else 1.0
hsv.inputs['Value'].default_value = 1.0
wlinks.new(env.outputs['Color'], hsv.inputs['Color'])
wlinks.new(hsv.outputs['Color'], bg.inputs['Color'])
bg.inputs['Strength'].default_value = args.strength

ao_strength = max(0.0, min(0.5, float(ao_strength_val)))


def material(i, source):
    name = source.get('name', 'Default')
    lname = name.lower()
    config = overrides.get(str(i), {})
    mat = bpy.data.materials.new(f'{i} · {name}')
    src = np.array((source.get('color') or [205, 205, 205])[:3], dtype=float)
    translucent = (source.get('opacity') if source.get('opacity') is not None else 1) < 0.90
    glass = bool(config.get('glass', ('玻璃' in name or 'glass' in lname or (translucent and src[2] >= src[0]))))
    grass = (not is_interior) and ('草' in name or 'grass' in lname or (src[1] > 1.20 * src[0] and src[1] > 1.4 * src[2]))
    # 室内专属材质启发式识别
    emissive_fixture = is_interior and any(k in lname or k in name for k in ('灯', 'light', 'led', 'lamp', '发光', 'neon', 'strip'))
    curtain = is_interior and (not glass) and any(k in lname or k in name for k in ('纱帘', '窗帘', '薄纱', 'curtain', 'sheer', 'drape'))
    mirror = is_interior and any(k in lname or k in name for k in ('镜', 'mirror'))
    metal = is_interior and (not mirror) and (not glass) and any(k in lname or k in name for k in ('金属', '不锈钢', '拉丝', '金属漆', '黄铜', 'metal', 'chrome', 'brass', 'steel', 'aluminum'))

    tint = src * 0.8 + src.mean() * 0.2
    if glass:
        tint = 0.36 * tint + 0.64 * np.array([143, 166, 178])
    elif grass:
        tint = 0.21 * tint + 0.79 * np.array([126, 143, 109])
    elif emissive_fixture:
        tint = np.array([245, 236, 218], dtype=float)
    elif mirror:
        tint = np.array([218, 224, 228], dtype=float)
    color = np.asarray(config.get('rgb', np.clip(tint, 55, 232)), dtype=float) / 255
    c = [*np.where(color > 0.04045, ((color + 0.055) / 1.055) ** 2.4, color / 12.92), 1.0]
    mat.diffuse_color = c
    if bpy.app.version < (5, 0, 0):
        mat.use_nodes = True
    nt = mat.node_tree
    node = nt.nodes.new
    link = nt.links.new
    b = nt.nodes.get('Principled BSDF')
    out = nt.nodes.get('Material Output')
    b.inputs['Base Color'].default_value = c
    if mirror:
        b.inputs['Metallic'].default_value = 0.95
        b.inputs['Roughness'].default_value = 0.05
    elif metal:
        b.inputs['Metallic'].default_value = 0.75
        b.inputs['Roughness'].default_value = 0.28
    else:
        b.inputs['Roughness'].default_value = 0.34 if glass else (0.85 if curtain else 0.74)
        b.inputs['Specular IOR Level'].default_value = 0.48 if glass else 0.16

    if glass:
        b.inputs['Emission Color'].default_value = c
        b.inputs['Emission Strength'].default_value = 0.06
    elif emissive_fixture:
        # 室内灯具/灯带给极克制暖白自发光标记，方便 AI 精准识别设计灯位
        b.inputs['Emission Color'].default_value = (1.0, 0.92, 0.78, 1.0)
        b.inputs['Emission Strength'].default_value = 0.55

    trans = config.get('transparency', 0.27 if glass else (0.48 if curtain else 0.0))
    if trans:
        mix = node('ShaderNodeMixShader')
        tr = node('ShaderNodeBsdfTransparent')
        mix.location = (360, 200)
        tr.location = (10, 460)
        out.location = (600, 200)
        link(b.outputs[0], mix.inputs[1])
        link(tr.outputs[0], mix.inputs[2])
        mix.inputs[0].default_value = trans
        if is_interior and (glass or curtain):
            # 室内模式关键物理修正：阴影射线 100% 穿透玻璃/纱帘，让阴天漫射光畅通进屋
            lp = node('ShaderNodeLightPath')
            lp.location = (10, 240)
            shadow_mix = node('ShaderNodeMixShader')
            shadow_mix.location = (520, 200)
            out.location = (740, 200)
            link(lp.outputs['Is Shadow Ray'], shadow_mix.inputs[0])
            link(mix.outputs[0], shadow_mix.inputs[1])
            link(tr.outputs[0], shadow_mix.inputs[2])
            link(shadow_mix.outputs[0], out.inputs[0])
        else:
            link(mix.outputs[0], out.inputs[0])

    # 基础色来源（纯色或轻混原贴图）
    default_tex_w = 0.06 if grass else (0.48 if (is_interior and not glass and not emissive_fixture and not mirror) else 0.37)
    base_socket = None
    weight = config.get('texture', default_tex_w)
    if weight and source.get('map') and not mirror:
        tex = node('ShaderNodeTexImage')
        tex.location = (-655, 260)
        image_path = base / Path(source['map']).name
        tex.image = pack(bpy.data.images.load(str(image_path)))
        mix = node('ShaderNodeMix')
        mix.data_type = 'RGBA'
        mix.location = (-360, 200)
        mix.inputs['Factor'].default_value = weight
        mix.inputs['A'].default_value = c
        link(tex.outputs['Color'], mix.inputs['B'])
        base_socket = mix.outputs['Result']

    # 非玻璃/非自发光/非镜面材质叠加极轻 Shader AO，强化转角、窗框与挑檐层次
    if ao_strength > 0 and not glass and not emissive_fixture and not mirror:
        ao = node('ShaderNodeAmbientOcclusion')
        ao.samples = max(1, int(args.ao_samples))
        ao.only_local = bool(args.ao_only_local)
        ao.inputs['Distance'].default_value = float(ao_distance_val)
        ao.location = (-360, -60)
        mul = node('ShaderNodeMix')
        mul.data_type = 'RGBA'
        mul.blend_type = 'MULTIPLY'
        mul.location = (-120, 120)
        mul.inputs['Factor'].default_value = ao_strength
        if base_socket is not None:
            link(base_socket, mul.inputs['A'])
        else:
            mul.inputs['A'].default_value = c
        link(ao.outputs['AO'], mul.inputs['B'])
        link(mul.outputs['Result'], b.inputs['Base Color'])
    elif base_socket is not None:
        link(base_socket, b.inputs['Base Color'])

    return mat


mats = {i: material(i, v) for i, v in enumerate(geo['materials'])}
mats[-1] = material(-1, {})
cache = {}


cleanup_stats = {
    'enabled': not args.no_coplanar_fix,
    'offsets_enabled': not args.no_coplanar_fix and args.coplanar_step > 0,
    'offsets': [],
    'flat_shading_forced': args.smooth_angle <= 0,
    'smooth_angle_deg': float(args.smooth_angle),
    'ao_samples': max(1, int(args.ao_samples)),
    'ao_only_local': bool(args.ao_only_local),
    'same_mesh_dup_tris_removed': 0,
    'exact_dup_instances_removed': 0,
    'neg_det_transforms': 0,
    'sheared_neg_det_flipped': 0,
    'coplanar_planes_colliding': 0,
    'objects_micro_offset': 0,
    'max_offset_m': 0.0,
    'top_overlap_warnings': [],
}
mesh_plane_cache = {}
raw_npz_cache = {}


def load_npz_cached(key):
    k = int(key)
    if k not in raw_npz_cache:
        with np.load(base / f'{k}.npz', allow_pickle=False) as f:
            raw_npz_cache[k] = (
                f['points'],
                f['mats'].astype(np.int32),
                f['stq'] if 'stq' in f else None,
            )
    return raw_npz_cache[k]


def readmesh(key, parent, shear):
    p, ids_raw, stq = load_npz_cached(key)
    ids = ids_raw.copy()
    ids[ids == -1] = parent
    ctr = 0.5 * (p.min(0) + p.max(0))
    co = np.ascontiguousarray((p - ctr) * 0.0254, dtype=np.float32)
    flipped_winding = False
    if shear is not None:
        co = np.ascontiguousarray(co @ shear.T, dtype=np.float32)
        if np.linalg.det(shear) < 0:
            flipped_winding = True
            cleanup_stats['sheared_neg_det_flipped'] += 1
    pv, idx = np.unique(co, axis=0, return_inverse=True)
    idx = idx.reshape(-1, 3)
    valid = (idx[:, 0] != idx[:, 1]) & (idx[:, 1] != idx[:, 2]) & (idx[:, 2] != idx[:, 0])
    idx = idx[valid]
    ids = ids[valid]
    uvs_raw = None
    if stq is not None:
        xy = stq[:, :2] / np.where(stq[:, 2:] == 0, 1, stq[:, 2:])
        uvs_raw = xy.reshape(-1, 3, 2)[valid]

    # 同网格仅删除材质和 UV 一致的重面。
    if not args.no_coplanar_fix and len(idx) > 1:
        # Preserve intentional coincident layers with different materials or UVs.
        order_by_vertex = np.argsort(idx, axis=1)
        canon = np.column_stack((np.take_along_axis(idx, order_by_vertex, axis=1), ids))
        if uvs_raw is not None:
            uv_ordered = np.take_along_axis(uvs_raw, order_by_vertex[..., None], axis=1)
            canon = np.column_stack((canon, uv_ordered.reshape(len(idx), 6)))
        _, first_pos = np.unique(canon, axis=0, return_index=True)
        keep_mask = np.zeros(len(idx), dtype=bool)
        keep_mask[first_pos] = True
        removed = int(len(idx) - keep_mask.sum())
        if removed > 0:
            cleanup_stats['same_mesh_dup_tris_removed'] += removed
            idx = idx[keep_mask]
            ids = ids[keep_mask]
            if uvs_raw is not None:
                uvs_raw = uvs_raw[keep_mask]

    if flipped_winding:
        idx = idx[:, [0, 2, 1]]
        if uvs_raw is not None:
            uvs_raw = uvs_raw[:, [0, 2, 1], :]

    uni, ma = np.unique(ids, return_inverse=True)
    count = len(ids)
    mesh = bpy.data.meshes.new('SKP_%04d' % key)
    for m in uni:
        mesh.materials.append(mats[int(m)])
    mesh.vertices.add(len(pv))
    mesh.vertices.foreach_set('co', np.ascontiguousarray(pv, dtype=np.float32).ravel())
    mesh.loops.add(3 * count)
    mesh.loops.foreach_set('vertex_index', np.ascontiguousarray(idx, dtype=np.int32).ravel())
    mesh.polygons.add(count)
    mesh.polygons.foreach_set('loop_start', np.arange(0, 3 * count, 3, dtype=np.int32))
    mesh.polygons.foreach_set('material_index', np.ascontiguousarray(ma, dtype=np.int32).ravel())
    # 硬边默认平直着色。曲面模型可按指定角度拆边平滑。
    if args.smooth_angle > 0:
        mesh.polygons.foreach_set('use_smooth', np.ones(count, dtype=bool))
    else:
        mesh.polygons.foreach_set('use_smooth', np.zeros(count, dtype=bool))
    mesh.update(calc_edges=True)
    if uvs_raw is not None:
        uvs = np.ascontiguousarray(uvs_raw, dtype=np.float32)
        layer = mesh.uv_layers.new(name='SKP')
        layer.uv.foreach_set('vector', uvs.ravel())
    return mesh, ctr


def mesh_dominant_planes_local(key):
    """提取局部网格中面积 >= 1.0 m^2 的代表性主平面（用于高速跨对象共面冲突检测）。"""
    k = int(key)
    if k not in mesh_plane_cache:
        p, _, _ = load_npz_cached(k)
        pts = p.astype(np.float64) * 0.0254
        tris = pts.reshape(-1, 3, 3)
        cr = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
        area = 0.5 * np.linalg.norm(cr, axis=1)
        big = np.where(area >= 1.0)[0]
        if len(big) == 0:
            mesh_plane_cache[k] = []
        else:
            ns = cr[big] / (2.0 * area[big, None])
            cs = tris[big].mean(axis=1)
            # 按主法向与平面截距近似聚类，仅保留总面积最大的前 6 个平面
            plane_acc = {}
            for n, c, a_val, tri in zip(ns, cs, area[big], tris[big]):
                if n[2] < -0.01 or (abs(n[2]) <= 0.01 and (n[1] < -0.01 or (abs(n[1]) <= 0.01 and n[0] < 0))):
                    nk = -n
                else:
                    nk = n
                d = float(np.dot(nk, c))
                pkey = (round(float(nk[0]), 2), round(float(nk[1]), 2), round(float(nk[2]), 2), round(d, 3))
                prev = plane_acc.get(pkey)
                if prev is None:
                    plane_acc[pkey] = [nk.copy(), float(a_val), tri.min(axis=0), tri.max(axis=0), c.copy()]
                else:
                    prev[1] += float(a_val)
                    prev[2] = np.minimum(prev[2], tri.min(axis=0))
                    prev[3] = np.maximum(prev[3], tri.max(axis=0))
            top = sorted(plane_acc.values(), key=lambda x: x[1], reverse=True)[:6]
            mesh_plane_cache[k] = top
    return mesh_plane_cache[k]


def _bboxes_overlap_2d_or_3d(b1_lo, b1_hi, b2_lo, b2_hi, margin=0.25):
    ox = min(b1_hi[0], b2_hi[0]) - max(b1_lo[0], b2_lo[0])
    oy = min(b1_hi[1], b2_hi[1]) - max(b1_lo[1], b2_lo[1])
    oz = min(b1_hi[2], b2_hi[2]) - max(b1_lo[2], b2_lo[2])
    dims = sorted((ox, oy, oz), reverse=True)
    return dims[0] > margin and dims[1] > margin


groups = {}
seen_instances = set()
created_records = []
for j, t in enumerate(geo['transforms']):
    T = np.array(t['transform'], dtype=float)
    a = T[:3, :3]
    if np.linalg.det(a) < 0:
        cleanup_stats['neg_det_transforms'] += 1
    # 跳过完全重合的重复组件实例（同网格、同父材质、同旋转/平移）
    if not args.no_coplanar_fix:
        sig = (
            t['key'],
            t['parent'],
            t['layer'],
            tuple(T.ravel()),
        )
        if sig in seen_instances:
            cleanup_stats['exact_dup_instances_removed'] += 1
            continue
        seen_instances.add(sig)
    norm = a / np.maximum(np.linalg.norm(a, axis=0, keepdims=True), 1e-12)
    shear = None if np.allclose(norm.T @ norm, np.eye(3), atol=1e-5) else a.copy()
    key = (t['key'], t['parent'], None if shear is None else j)
    if key not in cache:
        cache[key] = readmesh(key[0], key[1], shear)
    mesh, ctr = cache[key]
    obj = bpy.data.objects.new('%04d · %s' % (j, t['label']), mesh)
    T_obj = T.copy()
    T_obj[:3, 3] = (a @ ctr + T[:3, 3]) * 0.0254 - ORI
    if shear is not None:
        T_obj[:3, :3] = np.eye(3)
    obj.matrix_world = Matrix(T_obj.tolist())
    if args.smooth_angle > 0:
        mod = obj.modifiers.new('WangyuEdgeSplit', type='EDGE_SPLIT')
        mod.use_edge_angle = True
        mod.split_angle = math.radians(args.smooth_angle)
        mod.use_edge_sharp = True
    tag = t['layer'] or 'SketchUp'
    if tag not in groups:
        groups[tag] = bpy.data.collections.new(tag)
        sc.collection.children.link(groups[tag])
    groups[tag].objects.link(obj)
    created_records.append((obj, t, T))

# 跨对象共面冲突检测 + 法向微偏移（面积最大的基底保持 0，细小贴片逐级抬升 2mm，封顶 15mm）
if not args.no_coplanar_fix and args.coplanar_step > 0:
    plane_buckets = {}
    for obj, t, T in created_records:
        a = T[:3, :3]
        tr_m = T[:3, 3] * 0.0254
        det_abs = abs(float(np.linalg.det(a)))
        if det_abs < 1e-8:
            continue
        inv_a_t = np.linalg.inv(a).T
        area_scale = float(np.cbrt(det_abs)) ** 2
        for nk_loc, area_loc, lo_loc, hi_loc, c_loc in mesh_dominant_planes_local(t['key']):
            nw = inv_a_t @ nk_loc
            nlen = float(np.linalg.norm(nw))
            if nlen < 1e-8:
                continue
            nw /= nlen
            if nw[2] < -0.01 or (abs(nw[2]) <= 0.01 and (nw[1] < -0.01 or (abs(nw[1]) <= 0.01 and nw[0] < 0))):
                nw = -nw
            corners_loc = np.array([
                [lo_loc[0], lo_loc[1], lo_loc[2]],
                [hi_loc[0], lo_loc[1], lo_loc[2]],
                [lo_loc[0], hi_loc[1], lo_loc[2]],
                [hi_loc[0], hi_loc[1], lo_loc[2]],
                [lo_loc[0], lo_loc[1], hi_loc[2]],
                [hi_loc[0], lo_loc[1], hi_loc[2]],
                [lo_loc[0], hi_loc[1], hi_loc[2]],
                [hi_loc[0], hi_loc[1], hi_loc[2]],
            ], dtype=np.float64)
            corners_w = corners_loc @ a.T + tr_m
            c_lo = corners_w.min(axis=0)
            c_hi = corners_w.max(axis=0)
            c_w = c_loc @ a.T + tr_m
            d_w = float(np.dot(nw, c_w))
            pkey = (round(float(nw[0]), 2), round(float(nw[1]), 2), round(float(nw[2]), 2), round(d_w, 3))
            plane_buckets.setdefault(pkey, []).append((obj, area_loc * area_scale, nw.copy(), c_lo, c_hi))

    obj_offsets = {}
    warnings_list = []
    step = float(args.coplanar_step)
    cap = float(args.coplanar_max_offset)
    colliding_planes = 0
    for pkey, entries in plane_buckets.items():
        if len(entries) < 2:
            continue
        # 面积降序：大面积底面稳居 0，小面积路面/斑马线/草坪依次上浮
        entries.sort(key=lambda x: x[1], reverse=True)
        placed = []  # (area, lo, hi, level, obj_name)
        plane_had_collision = False
        for obj, ar, nw, lo, hi in entries:
            used_levels = set()
            for _, p_lo, p_hi, p_lvl, p_name in placed:
                if _bboxes_overlap_2d_or_3d(lo, hi, p_lo, p_hi, margin=0.25):
                    used_levels.add(p_lvl)
                    plane_had_collision = True
                    if ar >= 50.0 and len(warnings_list) < 8:
                        warnings_list.append(f'plane={pkey}: {p_name} <-> {obj.name} ({ar:.1f}m2)')
            lvl = 0
            while lvl in used_levels:
                lvl += 1
            placed.append((ar, lo, hi, lvl, obj.name))
            if lvl > 0:
                delta = min(cap, lvl * step)
                prev = obj_offsets.get(obj.name)
                if prev is None or delta > prev[0]:
                    obj_offsets[obj.name] = (delta, nw, obj)
        if plane_had_collision:
            colliding_planes += 1

    max_off = 0.0
    for delta, nw, obj in obj_offsets.values():
        obj.location = obj.location + Vector((nw * delta).tolist())
        cleanup_stats['offsets'].append({'name': obj.name, 'delta_m': (nw * delta).tolist()})
        if delta > max_off:
            max_off = delta
    cleanup_stats['coplanar_planes_colliding'] = colliding_planes
    cleanup_stats['objects_micro_offset'] = len(obj_offsets)
    cleanup_stats['max_offset_m'] = round(max_off, 5)
    cleanup_stats['top_overlap_warnings'] = warnings_list

raw_npz_cache.clear()
print(
    f"[Cleanup V2] enabled={cleanup_stats['enabled']} flat={cleanup_stats['flat_shading_forced']} "
    f"dup_tris={cleanup_stats['same_mesh_dup_tris_removed']} "
    f"dup_inst={cleanup_stats['exact_dup_instances_removed']} "
    f"neg_det={cleanup_stats['neg_det_transforms']} "
    f"flipped_shear={cleanup_stats['sheared_neg_det_flipped']} "
    f"coplanar_planes={cleanup_stats['coplanar_planes_colliding']} "
    f"offset_objs={cleanup_stats['objects_micro_offset']} "
    f"max_off={cleanup_stats['max_offset_m']*1000:.1f}mm",
    flush=True,
)

# 室内无窗暗空间可选极弱无影兜底面光（避免输出全黑底图）
if is_interior and args.interior_fill:
    fill_data = bpy.data.lights.new('InteriorSoftFill', type='AREA')
    fill_data.energy = 80.0
    fill_data.shape = 'RECTANGLE'
    fill_data.size = max(2.0, min(8.0, scene_span * 0.35))
    fill_data.size_y = fill_data.size
    fill_data.color = (0.97, 0.98, 1.0)
    if hasattr(fill_data, 'use_shadow'):
        fill_data.use_shadow = False
    fill_obj = bpy.data.objects.new(fill_data.name, fill_data)
    if hasattr(fill_obj, 'visible_shadow'):
        fill_obj.visible_shadow = False
    sc.collection.objects.link(fill_obj)
    fill_obj.location = (eye - ORI) + np.array([0.0, 0.0, 0.6])

bpy.context.view_layer.update()

# 开启同帧辅助通道并通过 Compositor 一次渲染同时输出 base.png 与 passes/*.png（兼容 Blender 4.3 与 5.x）
pass_dir = folder / 'passes'
saved_passes = []
if valid_passes:
    vl = bpy.context.view_layer
    if 'ao' in valid_passes:
        vl.use_pass_ambient_occlusion = True
    if 'depth' in valid_passes:
        vl.use_pass_z = True
    if 'normal' in valid_passes:
        vl.use_pass_normal = True
    pass_dir.mkdir(parents=True, exist_ok=True)
    if bpy.app.version >= (5, 0, 0):
        nt = bpy.data.node_groups.new('WangyuPasses', 'CompositorNodeTree')
        sc.compositing_node_group = nt
        nt.interface.new_socket(name='Image', in_out='OUTPUT', socket_type='NodeSocketColor')
        rl = nt.nodes.new('CompositorNodeRLayers')
        grp_out = nt.nodes.new('NodeGroupOutput')
        nt.links.new(rl.outputs['Image'], grp_out.inputs['Image'])
        out_img = nt.nodes.new('CompositorNodeOutputFile')
        out_img.directory = str(pass_dir)
        out_img.file_name = ''
        if hasattr(out_img.format, 'media_type'):
            out_img.format.media_type = 'IMAGE'
        out_img.format.file_format = 'PNG'
        out_img.format.color_mode = 'RGB'
        out_img.format.color_depth = '8'
    else:
        sc.use_nodes = True
        nt = sc.node_tree
        nt.nodes.clear()
        rl = nt.nodes.new('CompositorNodeRLayers')
        comp = nt.nodes.new('CompositorNodeComposite')
        nt.links.new(rl.outputs['Image'], comp.inputs['Image'])
        out_img = nt.nodes.new('CompositorNodeOutputFile')
        out_img.base_path = str(pass_dir)
        out_img.format.file_format = 'PNG'
        out_img.format.color_mode = 'RGB'
        out_img.format.color_depth = '8'

    pass_aliases = {
        'ao': ('AO', 'Ambient Occlusion'),
        'depth': ('Depth', 'Z'),
        'normal': ('Normal',),
    }
    for key in valid_passes:
        sock = next((rl.outputs[n] for n in pass_aliases[key] if n in rl.outputs), None)
        if sock is None:
            raise RuntimeError(f'Blender does not provide the requested pass: {key}')
        if bpy.app.version >= (5, 0, 0):
            item = out_img.file_output_items.new('RGBA', key)
            if hasattr(item, 'save_as_render'):
                item.save_as_render = False
            dst_sock = out_img.inputs[item.name]
        else:
            out_img.file_slots.new(key)
            dst_sock = out_img.inputs[key]
        if key == 'depth':
            norm = nt.nodes.new('CompositorNodeNormalize')
            inv = nt.nodes.new('CompositorNodeInvert')
            nt.links.new(sock, norm.inputs[0])
            nt.links.new(norm.outputs[0], inv.inputs['Color'])
            nt.links.new(inv.outputs['Color'], dst_sock)
        elif key == 'normal':
            # [-1, 1] -> [0, 1]
            vma = nt.nodes.new('ShaderNodeVectorMath')
            vma.operation = 'MULTIPLY_ADD'
            vma.inputs[1].default_value = (0.5, 0.5, 0.5)
            vma.inputs[2].default_value = (0.5, 0.5, 0.5)
            nt.links.new(sock, vma.inputs[0])
            nt.links.new(vma.outputs['Vector'], dst_sock)
        else:
            nt.links.new(sock, dst_sock)

for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == 'VIEW_3D':
            s = area.spaces.active
            s.clip_end = dcam.clip_end
            s.clip_start = dcam.clip_start
            s.overlay.show_overlays = False
            s.shading.color_type = 'MATERIAL'
            s.region_3d.view_perspective = 'CAMERA'
            s.region_3d.view_camera_zoom = 0

sc['SketchUp'] = geo['source']
sc['OriginMetres'] = ORI.tolist()
sc['Environment'] = env_label

target_png = folder / ('base.png' if final else 'preview.png')
sc.render.filepath = str(target_png)

if final:
    sc.render.filepath = '//base.png'
    bpy.ops.wm.save_as_mainfile(filepath=str(folder / 'base.blend'), compress=True, relative_remap=False)
    sc.render.filepath = str(target_png)

main_samples = sc.cycles.samples
print('Render:', target_png, w, h, 'lens', round(lens, 3), 'shift', (round(shift_x, 5), round(shift_y, 5)),
      'env', env_label, 'ao', ao_strength, 'passes', valid_passes, 'meshes', len(cache), flush=True)
bpy.ops.render.render(write_still=True)

if pass_dir.is_dir():
    # 规范化 Blender 默认附加的帧号后缀（如 ao0001.png -> ao.png）
    for f in sorted(pass_dir.glob('*.png')):
        stem = f.stem
        for key in valid_passes:
            if stem == key or (stem.startswith(key) and stem[len(key):].isdigit()):
                clean = pass_dir / f'{key}.png'
                if f != clean:
                    if clean.exists():
                        clean.unlink()
                    f.rename(clean)
                saved_passes.append(str(clean))
                break

for key in valid_passes:
    if not (pass_dir / f'{key}.png').is_file():
        raise RuntimeError(f'Missing {key} pass. Main render saved in {folder}.')
# 单独渲染 Material ID 与材质颜色表。
def hsv_to_rgb_byte(h, s, v):
    h = h % 1.0
    i = int(h * 6.0)
    f = h * 6.0 - i
    p = v * (1.0 - s)
    q = v * (1.0 - f * s)
    t = v * (1.0 - (1.0 - f) * s)
    r, g, b = ((v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q))[i % 6]
    return [int(round(r * 255)), int(round(g * 255)), int(round(b * 255))]

if want_mat_id:
    pass_dir.mkdir(parents=True, exist_ok=True)
    id_map = []
    # 断开合成器，防止重写 ao/depth/normal
    if valid_passes:
        if bpy.app.version >= (5, 0, 0):
            sc.compositing_node_group = None
        else:
            sc.use_nodes = False
    # 临时将世界背景置纯黑
    bg.inputs['Color'].default_value = (0.0, 0.0, 0.0, 1.0)
    bg.inputs['Strength'].default_value = 0.0
    for lk in list(wlinks):
        if lk.to_socket == bg.inputs['Color']:
            wlinks.remove(lk)
    # 按黄金角色相为每个材质分配高饱和纯色 Emission
    for idx_pos, (mat_idx, mat) in enumerate(sorted(mats.items())):
        if mat_idx == -1:
            rgb = [145, 145, 145]
            mat_name = 'Default (Unassigned)'
        else:
            hue = (idx_pos * 0.61803398875) % 1.0
            sat = 0.80 + 0.16 * ((idx_pos % 3) / 2.0)
            val = 0.96 - 0.16 * (((idx_pos // 3) % 3) / 2.0)
            rgb = hsv_to_rgb_byte(hue, sat, val)
            mat_name = geo['materials'][mat_idx].get('name', f'Material_{mat_idx}')
        hex_code = '#%02X%02X%02X' % (rgb[0], rgb[1], rgb[2])
        id_map.append({'index': mat_idx, 'name': mat_name, 'rgb': rgb, 'hex': hex_code})
        nt = mat.node_tree
        out = nt.nodes.get('Material Output')
        if out is None:
            out = nt.nodes.new('ShaderNodeOutputMaterial')
        em = nt.nodes.new('ShaderNodeEmission')
        # Standard display transform with linear RGB, no dithering.
        lin = [((c_v / 255.0) / 12.92 if (c_v / 255.0) <= 0.04045 else ((c_v / 255.0 + 0.055) / 1.055) ** 2.4) for c_v in rgb]
        em.inputs['Color'].default_value = (lin[0], lin[1], lin[2], 1.0)
        em.inputs['Strength'].default_value = 1.0
        nt.links.new(em.outputs['Emission'], out.inputs['Surface'])

    sc.cycles.samples = 1
    sc.cycles.use_denoising = False
    sc.cycles.max_bounces = 0
    sc.render.filter_size = 0.01
    sc.render.dither_intensity = 0.0
    sc.view_settings.view_transform = 'Standard'
    sc.view_settings.look = 'None'
    sc.view_settings.exposure = 0.0
    sc.view_settings.gamma = 1.0
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGB'
    sc.render.image_settings.color_depth = '8'
    mat_id_path = pass_dir / 'material_id.png'
    sc.render.filepath = str(mat_id_path)
    print('Render Material ID:', mat_id_path, len(id_map), 'materials', flush=True)
    bpy.ops.render.render(write_still=True)
    (pass_dir / 'material_id_map.json').write_text(json.dumps(id_map, ensure_ascii=False, indent=2), 'utf8')
    saved_passes.append(str(mat_id_path))
    saved_passes.append(str(pass_dir / 'material_id_map.json'))

info = dict(
    source=geo['source'],
    scene=args.scene,
    mode=render_mode,
    mode_reason=mode_reason,
    scene_span_m=round(scene_span, 2),
    camera_inside_bounds=cam_inside,
    environment=env_label,
    hdri_saturation=args.hdri_saturation if selected_hdri else None,
    ao_strength=ao_strength,
    ao_distance=ao_distance_val,
    passes=saved_passes,
    width=w,
    height=h,
    origin=ORI.tolist(),
    lens=lens,
    twopt=twopt,
    native_frame_check_required=twopt,
    frame_owner=camdata.get('frame_owner'),
    frame_source_aspect=camdata.get('frame_source_aspect'),
    shift_x=shift_x,
    shift_y=shift_y,
    center2d=center2d[:2],
    scale2d=scale2d,
    pos=eye.tolist(),
    R=R.tolist(),
    ortho=ortho,
    materials=overrides,
    exposure=exposure_val,
    strength=args.strength,
    samples=main_samples,
    geometry_cleanup=cleanup_stats,
)
(folder / 'view.json').write_text(json.dumps(info, ensure_ascii=False, indent=2), 'utf8')
