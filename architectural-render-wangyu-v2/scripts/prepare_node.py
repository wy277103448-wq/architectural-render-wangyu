"""Validate the architectural prompt and build an offline RunningHub CLI node draft."""
import argparse
import json
from pathlib import Path

from validate_prompt import check_richness, load_prompt_fields


MODEL = 'image-image-google-nano-banana-3-economy'
# Older, already submitted V3 jobs keep their original model when resumed.
LEGACY_MODEL = 'image-image-google-nano-banana-3-edit'


def prompt_text(path):
    """Use the original HyLan strict-rich gate and return its compact JSON unchanged."""
    fields, compact = load_prompt_fields(path)
    total, issues = check_richness(fields)
    if issues:
        raise ValueError(f'提示词质检未通过 RICHNESS_FAIL: total_chars={total}, issues={len(issues)}\n'
                         + '\n'.join(issues))
    return compact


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
