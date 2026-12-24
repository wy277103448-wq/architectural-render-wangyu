"""Optional single-image API routes. Explicit selection only, never a CLI fallback."""
import argparse
import base64
import io
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request
import uuid

from PIL import Image

sys.dont_write_bytecode = True
from rhtv import read, save
from validate_prompt import checked_prompt
from verify_render import deliver, verify

ROUTES = {
    'runninghub': ('https://www.runninghub.cn', 'RUNNINGHUB_API_KEY'),
    'zhenzhen': ('https://www.zzai.app', 'ZHENZHEN_API_KEY'),
    'gemini': ('https://generativelanguage.googleapis.com', 'GEMINI_API_KEY'),
}
RATIOS = ('1:1','1:4','1:8','2:3','3:2','3:4','4:1','4:3','4:5','5:4','8:1','9:16','16:9','21:9')
LIMIT = 128 * 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(url, headers=None, body=None, binary=False):
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('需要 HTTPS 地址')
    h = dict(headers or {})
    if isinstance(body, dict):
        h['Content-Type'] = 'application/json'
        body = json.dumps(body, ensure_ascii=False).encode()
    req = urllib.request.Request(url, data=body, headers=h)
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=300) as res:
            data = res.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError('响应过大')
        return data if binary else json.loads(data)
    except (OSError, ValueError) as exc:
        raise RuntimeError(f'接口响应异常 {getattr(exc, "code", type(exc).__name__)}，请查原任务') from None


def upload(host, key, path, rh):
    boundary = uuid.uuid4().hex
    fields = {'apiKey': key, 'fileType': 'image'} if rh else {}
    body = b''
    for k, v in fields.items():
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n').encode()
    mime = image_type(path)
    body += (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
             f'filename="image.{mime.split("/")[1]}"\r\nContent-Type: {mime}\r\n\r\n').encode()
    body += path.read_bytes() + f'\r\n--{boundary}--\r\n'.encode()
    data = request(host + ('/task/openapi/upload' if rh else '/v1/files/upload'),
                   {'Content-Type': 'multipart/form-data; boundary=' + boundary, 'Authorization': 'Bearer ' + key}, body)
    result = data.get('data') or data
    if rh and result.get('fileName') and not result.get('url'):
        return host + '/view?' + urllib.parse.urlencode({'filename': result['fileName'], 'type': 'input'})
    url = result.get('url') or data.get('url')
    if not isinstance(url, str) or not url.startswith('https://'):
        raise ValueError('未获取上传图片的 HTTPS 地址')
    return url


def image_type(path):
    with Image.open(path, formats=['PNG', 'JPEG', 'WEBP']) as im:
        im.verify()
        return Image.MIME[im.format]


def unwrap(response):
    data = response.get('data')
    return data if isinstance(data, dict) else response


def result_url(obj):
    if isinstance(obj, str) and obj.startswith('https://'):
        return obj
    if isinstance(obj, list):
        for v in obj:
            url = result_url(v)
            if url:
                return url
    if isinstance(obj, dict):
        for k in ('results', 'outputs', 'output', 'result', 'images', 'data', 'url', 'fileUrl',
                  'image_url', 'output_url', 'file_url', 'result_url'):
            if k in obj:
                url = result_url(obj[k])
                if url:
                    return url


def poll(provider, host, auth, task, timeout):
    deadline = time.monotonic() + timeout
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,180}', task):
        raise ValueError('无法核验任务号')
    while True:
        res = (request(host + '/openapi/v2/query', auth, {'taskId': task}) if provider == 'runninghub'
               else request(host + '/v1/image/generations/' + task, auth))
        data = unwrap(res)
        actual = data.get('taskId') or data.get('task_id') or res.get('taskId') or res.get('task_id')
        if actual and str(actual) != task:
            raise ValueError('结果任务号不匹配')
        status = str(data.get('status') or res.get('status') or '').upper()
        if status in ('SUCCESS', 'SUCCEEDED', 'COMPLETED', 'DONE', 'FINISHED'):
            return res
        if status in ('FAILURE', 'FAILED', 'ERROR', 'CANCELLED', 'TIMEOUT'):
            raise RuntimeError('原任务状态 ' + status + '，未重提')
        if time.monotonic() >= deadline:
            raise RuntimeError('仅用 resume 续查原任务')
        time.sleep(5)


def generate(plan, work, key, prompt, paths, timeout):
    provider = plan['provider']
    host = ROUTES[provider][0]
    if provider == 'gemini':
        parts = []
        for i, path in enumerate(paths, 1):
            parts.extend([{'text': f'@Image {i}'}, {'inlineData': {'mimeType': image_type(path),
                          'data': base64.b64encode(path.read_bytes()).decode('ascii')}}])
        parts.append({'text': prompt})
        res = request(host + '/v1beta/models/' + plan['model'] + ':generateContent', {'x-goog-api-key': key},
                      {'contents': [{'role': 'user', 'parts': parts}], 'generationConfig': {
                          'responseModalities': ['IMAGE', 'TEXT'], 'imageConfig': {'imageSize': plan['size']}}})
        for cand in res.get('candidates', []):
            for part in cand.get('content', {}).get('parts', []):
                inline = part.get('inlineData') or part.get('inline_data')
                if inline and inline.get('data'):
                    return base64.b64decode(inline['data'], validate=True)
        raise RuntimeError('未收到内嵌图片，请检查原任务')
    auth = {'Authorization': 'Bearer ' + key}
    rh = provider == 'runninghub'
    if paths:
        urls = [upload(host, key, f, rh) for f in paths]
        if rh:
            payload = dict(prompt=prompt, imageUrls=urls, resolution=plan['size'].lower())
        else:
            payload = dict(model=plan['model'], prompt=prompt, images=urls, resolution=plan['size'])
            if plan['ratio'] != 'omit':
                payload['size'] = plan['ratio']
        res = request(host + plan['endpoint'], auth, payload)
        data = unwrap(res)
        task = res.get('taskId') or res.get('task_id') or data.get('taskId') or data.get('task_id')
        if not rh and not task:
            if isinstance(res.get('data'), str) and not res['data'].startswith('https://'):
                task = res['data']
            elif data is not res:
                task = data.get('id')
        if task:
            task = str(task)
            save(work / 'task.json', {'taskId': task, 'requestId': plan['requestId']})
    else:
        info = read(work / 'task.json')
        if info['requestId'] != plan['requestId']:
            raise ValueError('任务与本次请求不匹配')
        task = info['taskId']
    if task:
        res = poll(provider, host, auth, task, timeout)
    url = result_url(res)
    if not url:
        raise RuntimeError('未收到有效结果，勿重新提交')
    return request(url, binary=True)


def configure(a):
    provider = a.provider
    model, endpoint, ratio = None, None, None
    if provider == 'runninghub':
        endpoint = a.endpoint or os.getenv('RUNNINGHUB_ENDPOINT', '')
        if not re.fullmatch(r'/openapi/v2/[\w/-]+/image-to-image', endpoint) or a.size == '8K':
            raise ValueError('请指定有效的 RunningHub 图生图接口路径和 1K、2K 或 4K')
    else:
        if a.endpoint:
            raise ValueError('仅 RunningHub 接受 --endpoint')
        model = a.model or ('zhenzhen-image-nb-3-lowprice' if provider == 'zhenzhen' else '')
        if not re.fullmatch(r'[\w.-]+', model) or model in ('.', '..'):
            raise ValueError('请用 --model 指定账户可用的图像模型 ID')
        if provider == 'zhenzhen':
            endpoint = '/v1/image/generations'
            ratio = a.ratio
            if ratio == 'match-base':
                with Image.open(a.base) as im:
                    def distance(label):
                        x, y = map(int, label.split(':'))
                        return abs(x / y - im.width / im.height)
                    ratio = min(RATIOS, key=distance)
        elif a.size == '1K':
            raise ValueError('此适配器请选用 2K、4K 或 8K')
    if (provider != 'zhenzhen' and a.ratio != 'auto') or (provider == 'runninghub' and a.model):
        raise ValueError('指定平台不支持该选项')
    return dict(provider=provider, size=a.size, model=model, endpoint=endpoint, ratio=ratio)


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument('action', choices=['preview', 'run', 'resume'])
    p.add_argument('--work', required=True, type=Path)
    p.add_argument('--provider', choices=sorted(ROUTES))
    p.add_argument('--prompt', type=Path)
    p.add_argument('--base', type=Path)
    p.add_argument('--style', type=Path)
    p.add_argument('--material-id', type=Path)
    p.add_argument('--endpoint')
    p.add_argument('--model')
    p.add_argument('--size', choices=('1K','2K','4K','8K'), default='4K')
    p.add_argument('--ratio', choices=('auto', 'omit', 'match-base', *RATIOS), default='auto')
    p.add_argument('--timeout', type=int, default=600)
    a = p.parse_args()
    work = a.work.resolve()
    if work.is_relative_to(Path(__file__).resolve().parents[1]):
        p.error('请使用技能目录之外的项目目录')
    ticket = work / 'api-request.json'
    paths, prompt = [], None
    if a.action != 'resume':
        if not a.provider or not a.prompt or not a.base:
            p.error('请指定 --provider、--prompt 和 --base')
        plan = configure(a)
        prompt = checked_prompt(a.prompt, bool(a.style))
        paths = [f.resolve(strict=True) for f in (a.base,a.style) if f]
        for f in paths:
            image_type(f)
        plan.update(requestId=uuid.uuid4().hex, images=list(map(str, paths)),
                    material=str(a.material_id.resolve(strict=True)) if a.material_id else None)
        if a.action == 'preview':
            return dict(local=True, provider=a.provider, size=a.size, images=len(paths), model=plan['model'])
        if work.exists() and any(work.iterdir()):
            raise ValueError('仅在新目录运行，原任务请使用 resume')
    else:
        plan = read(ticket)
        if a.provider and a.provider != plan['provider']:
            raise ValueError('不可切换原任务平台')
        if a.material_id:
            plan['material'] = str(a.material_id.resolve(strict=True))
    original = work / 'original.img'
    if paths or not original.exists():
        if not paths and (plan['provider'] == 'gemini' or not (work / 'task.json').exists()):
            raise RuntimeError('无可续查的异步任务号，请核对平台记录，未再次提交')
        keyname = ROUTES[plan['provider']][1]
        key = os.getenv(keyname, '').strip()
        if not key:
            raise ValueError('缺少环境变量 ' + keyname)
        if paths:
            work.mkdir(parents=True, exist_ok=True)
            save(ticket, plan)
        contents = generate(plan, work, key, prompt, paths, a.timeout)
        with Image.open(io.BytesIO(contents), formats=['PNG','JPEG','WEBP']) as im:
            im.verify()
        from tempfile import TemporaryDirectory
        with TemporaryDirectory(dir=work) as tmp:
            ready = Path(tmp) / 'received'
            ready.write_bytes(contents)
            if os.name == 'nt':
                ready.rename(original)
            else:
                os.link(ready, original)
    base, *style = map(Path, plan['images'])
    render = work / 'result.png'
    if not render.exists():
        with Image.open(original) as im:
            ext = {'PNG':'png','WEBP':'webp','JPEG':'jpg'}[im.format]
            native = work / ('original.' + ext)
            if not native.exists():
                shutil.copyfile(original, native)
            if ext == 'png':
                shutil.copyfile(original, render)
            else:
                from PIL import ImageOps
                ImageOps.exif_transpose(im).save(render, format='PNG')
    report = verify(base, render, work / 'verify', *style)
    return deliver(report, work / '最终交付', plan['material'])


if __name__ == '__main__':
    try:
        print(json.dumps(main(), ensure_ascii=False))
    except (OSError, RuntimeError, TypeError, AttributeError, KeyError, ValueError) as exc:
        sys.exit(re.sub(r'https?://\S+', '[URL]', str(exc)))
