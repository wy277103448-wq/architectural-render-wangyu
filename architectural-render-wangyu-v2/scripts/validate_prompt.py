"""Validate the 9-field architectural prompt (with Prompt-Boost richness gate) and export handoff.json."""
import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path


def safe_abs(path, strict=False):
    try:
        return path.resolve(strict=strict)
    except OSError:
        resolved = Path(os.path.abspath(path))
        if strict and not resolved.exists():
            raise FileNotFoundError(f'文件不存在: {resolved}')
        return resolved


FIELDS = (
    'structure_control', 'weather', 'atmosphere', 'sky_color', 'time_period',
    'image_quality', 'overall_tone', 'light_type', 'light_effect',
)

LABELS = {
    'structure_control': '结构控制',
    'weather': '天气',
    'atmosphere': '氛围',
    'sky_color': '天空色调',
    'time_period': '时段与照明关系',
    'image_quality': '画质与材质细节',
    'overall_tone': '整体色调',
    'light_type': '主光与补光',
    'light_effect': '光照落点效果',
}

# 提示词强化版：逐字段最低字数门槛（对齐实测 1600~1800 字高表现水准）
FIELD_MIN_CHARS = {
    'structure_control': 260,
    'weather': 55,
    'atmosphere': 170,
    'sky_color': 50,
    'time_period': 85,
    'image_quality': 200,
    'overall_tone': 130,
    'light_type': 100,
    'light_effect': 180,
}
MIN_TOTAL_CHARS = 1350

# 偷懒抽象空词 -> 具体可替换提示
VAGUE_TERMS = {
    '浅色实面': '改为具体材质名（如“哑光氟碳铝板 / 浅米灰荔枝面石材 / 清水混凝土”）',
    '水平和竖向肌理': '改为具体构件（如“浅银白金属水平遮阳百叶 / 竖向铝合金立挺”）',
    '细微粗糙度': '改为真实质感（如“细颗粒荔枝面 / 哑光微水泥云斑 / 细腻木纹导槽”）',
    '可信的建筑摄影': '改为具体摄影特征（如“真实建筑摄影精修质感、近景边缘锐利、远景空气透视柔和”）',
    '略微细波': '改为具体水体光学（如“微细鳞波并映出天空冷蓝与岸线柔影”）',
    '外围环境保持安静': '按模型逐块说明。外围空地仅写疏密变化的乔木、灌丛和草地，已有体块保留原貌',
    '层数表达': '直接描述塔楼体量高低关系与立面横向/竖向分格节奏',
    '既有材质逻辑': '逐一写出玻璃、金属、石材、木饰面、沥青路面各自具体材质',
    '高级感': '删去空词，改用具体冷暖配色、反差层次与哑光/通透材质词表达',
    '自行发挥': '改为明确的配景尺度与生态衔接描述',
}

DUP_REF_RE = re.compile(r'(图\s*[12]\s*图\s*[12]|@Image\s*[12]\s*@Image\s*[12])', re.IGNORECASE)


def has_frame_spec(text):
    text = unicodedata.normalize('NFKC', text).lower()
    if re.search(r'(?:画幅比例|宽高比|长宽比|画面比例|aspect\s*ratio|--ar)\s*(?:为|是|设为|[:=])?\s*\d', text):
        return True
    pixels = r'\d{3,5}\s*[×x*]\s*\d{3,5}'
    if re.search(rf'(?:输出(?:尺寸)?|分辨率|画幅)\s*[:为]?\s*{pixels}|{pixels}\s*(?:px|像素|分辨率)', text):
        return True
    for a, sep, b in re.findall(r'(?<![\d.])([1-9]\d?)\s*([:∶比×x/])\s*([1-9]\d?)(?!\d)', text):
        pair = tuple(sorted((int(a), int(b))))
        if pair in {(9, 16), (9, 21), (9, 32)}:
            return True
        if sep in ':∶比' and pair in {(1, 1), (3, 4), (2, 3), (4, 5), (5, 7), (10, 16)}:
            return True
    return False


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError(f'重复字段 {k}')
        obj[k] = v
    return obj


def load_prompt_fields(path):
    obj = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=unique)
    if not isinstance(obj, dict) or set(obj) != set(FIELDS):
        raise ValueError('需要且只接受九个字段 ' + ', '.join(FIELDS))
    if any(not isinstance(obj[k], str) or not obj[k].strip() for k in FIELDS):
        raise ValueError('九个字段均须为非空字符串')
    cleaned = {}
    for key in FIELDS:
        value = obj[key].strip()
        if has_frame_spec(value):
            raise ValueError(f'{key} 含画幅参数。请删除比例或输出尺寸，沿用底图构图后重新校验。')
        cleaned[key] = value
    compact = json.dumps(cleaned, ensure_ascii=False, separators=(',', ':'))
    if len(compact) > 100000:
        raise ValueError('超过提示词长度限制')
    return cleaned, compact


def check_richness(fields):
    """提示词强化版质检：拦截过短电报体、抽象偷懒词、重复图号、前后干湿/高低光矛盾。"""
    issues = []
    total_chars = sum(len(fields[k]) for k in FIELDS)
    if total_chars < MIN_TOTAL_CHARS:
        issues.append(
            f'[字数偏薄] 总字数仅 {total_chars} 字（强化版推荐 1500~1900 字，最低 {MIN_TOTAL_CHARS} 字）。'
            '请对照 examples/exterior_golden.json 或 examples/interior_golden.json 的颗粒度，'
            '重点补厚 @Image 2 的色调、材质肌理、光影落点与外围衔接！'
        )
    for k, min_c in FIELD_MIN_CHARS.items():
        cur = len(fields[k])
        if cur < min_c:
            issues.append(f'[字段过短] {k}（{LABELS[k]}）仅 {cur} 字，建议 >= {min_c} 字。')

    # 检查是否真正深度拆解了 @Image 2 / 图2（防止弱模型只在 structure_control 里一句带过）
    ref_pat = re.compile(r'(@Image\s*2|图\s*2)', re.IGNORECASE)
    ref_fields = [k for k in FIELDS if ref_pat.search(fields[k])]
    if ref_fields and len(ref_fields) < 3:
        issues.append(
            f'[参考图拆解过浅] 仅在 {ref_fields} 引用了 @Image 2 / 图2。'
            '请在 atmosphere / image_quality / overall_tone 等字段中也具体落细参考图的色调、材质质感与光影氛围（至少 3 个字段）！'
        )

    # 强化版核心检查：structure_control 里提取 @Image 2 / 图2 的句子必须写满 5~6 项具体视觉特征（>= 65 字且顿号 >= 3）
    sc_text = fields['structure_control']
    m_sc = re.search(r'(?:@Image\s*2|图\s*2)[^。！？\n]*', sc_text, re.IGNORECASE)
    if m_sc:
        clause = m_sc.group(0).strip()
        extract_part = re.split(r'(?:不得照搬|严禁复制|不照搬|不复制)', clause)[0].strip()
        enum_cnt = extract_part.count('、') + extract_part.count('，') + extract_part.count('以及') + extract_part.count('与')
        lazy_ref_hits = [w for w in ('冷暖配色', '表面材质质感', '整体光影', '色调与材质质感') if w in extract_part]
        if len(extract_part) < 55 or enum_cnt < 3:
            issues.append(
                f'[structure_control 参考图提取过简] 提取句仅 {len(extract_part)} 字、列举项不足（当前：{extract_part}）。'
                '请扩写至 >= 55 字（建议 70~110 字），用 5~6 项具体视觉特征（①主光角度与雾感 ②主材与玻璃色 ③道路/地面色调与灯效 ④树冠/林带色偏 ⑤远景植被及空气透视 ⑥人工暖光氛围），'
                '禁用“夕照、薄雾、冷暖配色与表面材质质感”这种一句话概括！'
            )
        elif lazy_ref_hits and len(extract_part) < 85:
            issues.append(
                f'[structure_control 参考图提取偏泛] 含笼统概括词 {lazy_ref_hits}，建议展开为参考图真实可见的具体色相、材质名与光影方向（参考 examples/*_golden.json）。'
            )

    all_text = '\n'.join(fields.values())
    dup_hits = DUP_REF_RE.findall(all_text)
    if dup_hits:
        issues.append(f'[图号重复] 检测到重复标签 {dup_hits[:3]}，请清理干净。')

    vague_hits = []
    for term, tip in VAGUE_TERMS.items():
        if term in all_text:
            vague_hits.append(f'“{term}”→{tip}')
    if vague_hits:
        issues.append(f'[抽象偷懒词] 命中 {len(vague_hits)} 处，建议替换为具体材质/光学词：' + '；'.join(vague_hits[:5]))

    # 干湿自相矛盾检查
    if '干燥' in fields['weather'] and any(w in fields['light_effect'] for w in ('湿铺装', '积水倒影', '湿润路面倒影', '湿地反光')):
        issues.append('[逻辑矛盾] weather 写了“干燥”，但 light_effect 又出现“湿铺装/积水倒影”，请统一。')
    # 高位/低角度自相矛盾检查
    if '高位' in fields['weather'] and '低角度' in fields['time_period']:
        issues.append('[逻辑矛盾] weather 写了“高位”，但 time_period 写了“低角度”，请统一太阳高度。')
    # 色相公式提醒
    if '×' not in fields['overall_tone'] and 'x' not in fields['overall_tone'].lower():
        issues.append('[缺色相公式] overall_tone 建议写出类似「A色受光主体 × B色雾光 × C色冷暗部 × D色林带/点缀」的清晰配色公式。')

    return total_chars, issues


def to_readable_text(fields):
    return '\n'.join(f'{LABELS[k]}：{fields[k]}' for k in FIELDS)


def inspect_image(path, role):
    if path is None:
        return None
    resolved = safe_abs(path, strict=True)
    info = {'path': str(resolved), 'role': role}
    try:
        from PIL import Image
        with Image.open(resolved) as im:
            info['width'] = im.width
            info['height'] = im.height
            info['format'] = im.format
    except ImportError:
        pass
    return info


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('prompt', type=Path, help='Nine-field UTF-8 JSON prompt file')
    p.add_argument('--export-text', type=Path, help='Optional readable plain-text prompt output')
    p.add_argument('--bundle', type=Path, help='Optional platform-agnostic handoff.json output')
    p.add_argument('--base', type=Path, help='Base render image path (Image 1) for handoff.json')
    p.add_argument('--style', type=Path, help='Optional style reference image path (Image 2)')
    p.add_argument('--out-dir', type=Path, help='Suggested output directory for generated renders')
    p.add_argument('--strict-rich', action='store_true', help='Exit non-zero if richness gate reports any issue (recommended for Prompt-Boost edition)')
    p.add_argument('--no-rich-check', action='store_true', help='Skip richness quality hints')
    p.add_argument('--overwrite', action='store_true', help='Allow overwriting existing export files')
    a = p.parse_args()

    skill_root = safe_abs(Path(__file__)).parents[1]
    for target in (a.export_text, a.bundle):
        if target is not None and safe_abs(target).is_relative_to(skill_root):
            p.error('请选择技能目录之外的项目输出路径')

    try:
        prompt_path = safe_abs(a.prompt, strict=True)
        fields, compact = load_prompt_fields(prompt_path)
        total_chars, rich_issues = (sum(len(fields[k]) for k in FIELDS), []) if a.no_rich_check else check_richness(fields)

        if a.strict_rich and rich_issues:
            print(f'RICHNESS_FAIL: total_chars={total_chars}, issues={len(rich_issues)}', file=sys.stderr)
            for msg in rich_issues:
                print(' -', msg, file=sys.stderr)
            sys.exit(2)

        readable = to_readable_text(fields)

        if a.export_text:
            a.export_text.parent.mkdir(parents=True, exist_ok=True)
            mode = 'w' if a.overwrite else 'x'
            with a.export_text.open(mode, encoding='utf-8') as f:
                f.write(readable + '\n')

        if a.bundle:
            base_info = inspect_image(a.base, 'Image 1 — geometry, camera framing and layout lock')
            style_info = inspect_image(a.style, 'Image 2 — lighting, mood, tone and material reference only')
            handoff = {
                'schema': 'hylan-su-render-handoff/v1',
                'mode': 'two-image' if style_info else 'single-image',
                'inputs': {
                    'base_image': base_info,
                    'style_image': style_info,
                },
                'prompt': {
                    'json_path': str(prompt_path),
                    'text_path': str(safe_abs(a.export_text)) if a.export_text else None,
                    'fields': fields,
                    'compact_json': compact,
                    'readable_text': readable,
                },
                'output': {
                    'suggested_dir': str(safe_abs(a.out_dir)) if a.out_dir else None,
                    'preserve_original': True,
                    'convert_non_png': True,
                },
                'adapter': {
                    'platform': None,
                    'status': 'awaiting-user-selection',
                },
            }
            a.bundle.parent.mkdir(parents=True, exist_ok=True)
            mode = 'w' if a.overwrite else 'x'
            with a.bundle.open(mode, encoding='utf-8') as f:
                json.dump(handoff, f, ensure_ascii=False, indent=2)
    except (OSError, ValueError) as exc:
        p.error(str(exc))

    status = 'RICHNESS_PASS' if not rich_issues else f'RICHNESS_WARN({len(rich_issues)})'
    print(f'OK: 9 fields | total_chars={total_chars} | {status}')
    for msg in rich_issues:
        print(' WARN:', msg)
    if a.export_text:
        print('Exported text:', safe_abs(a.export_text))
    if a.bundle:
        print('Exported handoff:', safe_abs(a.bundle))


if __name__ == '__main__':
    main()
