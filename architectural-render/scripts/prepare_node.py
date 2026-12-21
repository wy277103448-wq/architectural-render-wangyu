"""Validate the architectural prompt and build an offline RunningHub CLI node draft."""
import argparse
import json
import re
import unicodedata
from pathlib import Path

FIELDS = ('structure_control', 'weather', 'atmosphere', 'sky_color', 'time_period',
          'image_quality', 'overall_tone', 'light_type', 'light_effect')


def has_frame_spec(text):
    # Catch common canvas ratios even when joined to Chinese text. Leave times,
    # architectural dimensions and model scales alone.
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
        if sep in ':∶比' and pair in {(3, 4), (2, 3), (4, 5), (5, 7)}:
            return True
    return False


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError(f'重复字段 {k}')
        obj[k] = v
    return obj


MODEL = 'image-image-google-nano-banana-3-edit'


def prompt_text(path):
    obj = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=unique)
    if not isinstance(obj, dict) or set(obj) != set(FIELDS):
        raise ValueError('需要且只接受九个字段 ' + ', '.join(FIELDS))
    if any(not isinstance(obj[k], str) or not obj[k].strip() for k in FIELDS):
        raise ValueError('九个字段均须为非空字符串')
    for key in FIELDS:
        if has_frame_spec(obj[key]):
            raise ValueError(f'{key} 含画幅参数。请删除比例或输出尺寸，沿用底图构图后重新校验。')
    prompt = json.dumps({k:obj[k].strip() for k in FIELDS}, ensure_ascii=False, separators=(',', ':'))
    if len(prompt)>100000:
        raise ValueError('超过提示词长度限制')
    return prompt


def build_node(prompt, name, base_id, style_id=None, count=1):
    if not (name and name.strip() and len(name)<=128 and base_id):
        raise ValueError('生成节点文件须指定 --name 和 --base-id')
    ids = [base_id] + ([] if style_id is None else [style_id])
    if len(set(ids))!=len(ids) or any(not i or i!=i.strip() or len(i)>128 or
                                      not i.isascii() or not i.replace('-', '').replace('_','').isalnum()
                                      for i in ids):
        raise ValueError('请用当前画布上各自独立的图片节点 ID')
    # A fresh V3 edit node uses auto aspect by default. Its aspectRatio option
    # has a null auto value, not the string "auto". Verify the resolved node.
    # Search flags are read-only on V3. Even explicit false triggers SERVER_OWNED_FIELD.
    return {
        'type':'image', 'name':name.strip(),
        'inputs':{'add':[{'id':i} for i in ids]},
        'generator':{
            'model':MODEL, 'count':count,
            'params':{'prompt':prompt, 'resolution':'4K', 'outputFormat':'png',
                      'background':'auto', 'thinkingLevel':'high'}
        }
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('prompt', type=Path)
    p.add_argument('--out', type=Path, help='New UTF-8 node input JSON file. Omit to only check the prompt.')
    p.add_argument('--name', help='Unique output node name on the current canvas')
    p.add_argument('--base-id', help='Existing image node ID, always first')
    p.add_argument('--style-id', help='Optional style image node ID, always second')
    p.add_argument('--count', type=int, choices=[1, 2, 4], default=1)
    a = p.parse_args()
    try:
        prompt = prompt_text(a.prompt)
        if not a.out:
            print('OK: 9 fields')
            return
        node = build_node(prompt, a.name, a.base_id, a.style_id, a.count)
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    with a.out.open('x',encoding='utf-8') as f:
        json.dump({'node':node},f,ensure_ascii=False,indent=2)
    print('Local input only:',a.out)


if __name__=='__main__':
    main()

