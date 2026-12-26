"""单张 Nano Banana 3 低价版。使用 Codex 已登录的 seedance MCP，不读取 OAuth 凭证。"""
import argparse
import hashlib
import io
import json
import math
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import threading
from tempfile import NamedTemporaryFile
import time
import tomllib
from urllib.parse import urlsplit
import uuid

from PIL import Image

from prepare_node import prompt_text
from verify_render import deliver, verify

SERVER = 'seedance'
ENDPOINT = 'https://api.seedance.nz/mcp'
MODEL = 'zhenzhen-image-nb-3-lowprice'
LIMIT = 128 * 1024 * 1024
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def require(cond, reason):
    if not cond:
        raise ValueError(reason)


def save(path, obj):
    with path.open('x', encoding='utf-8') as out:
        json.dump(obj, out, ensure_ascii=False, indent=2)


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def safe(text):
    text = re.sub(r'https?://\S+|(?:mcp_[ar]t_|sk-|Bearer )[\w.-]+', '[private]', str(text))
    return re.sub(r'(?i)(?:confirm_token|access_token|refresh_token)["\s:=]+[^,}\s]+', '[private]', text)[:300]


class CodexMCP:
    """One ephemeral, tool-only Codex session. No model turn, secrets or account logs."""

    def __enter__(self):
        cli = shutil.which('codex.exe') or shutil.which('codex')
        require(cli, '需要 Codex CLI 和已连接的 seedance 服务')
        home = Path(os.getenv('CODEX_HOME') or Path.home() / '.codex')
        config = home / 'config.toml'
        opts = []
        names = (tomllib.loads(config.read_text(encoding='utf-8-sig')).get('mcp_servers', {})
                 if config.exists() else {})
        for name in names:
            if name != SERVER and re.fullmatch(r'[\w-]+', name):
                opts += ['-c', f'mcp_servers.{name}.enabled=false']
        self.proc = subprocess.Popen([cli, 'app-server', '--stdio', *opts],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, creationflags=FLAGS)
        self.replies = queue.Queue()
        self.serial = 0
        threading.Thread(target=self._read, daemon=True).start()
        try:
            self.rpc('initialize', dict(clientInfo=dict(name='wangyu_render', version='1.0'),
                                        capabilities={'experimentalApi': True}))
            self.send({'method': 'initialized'})
            session = self.rpc('thread/start', dict(cwd=os.getcwd(), ephemeral=True, sandbox='read-only'))
            self.thread = session['thread']['id']
            servers = self.rpc('mcpServerStatus/list', dict(threadId=self.thread, serverName=SERVER,
                                                             detail='toolsAndAuthOnly'))['data']
            server = next((s for s in servers if s['name'] == SERVER), None)
            require(server and (server.get('httpUrl') or '').rstrip('/') == ENDPOINT,
                    '请先核对 seedance MCP 地址和登录状态')
            self.tools = server['tools']
            require('get_account' in self.tools, 'seedance 尚未连接，检查 codex mcp login seedance')
            return self
        except BaseException:
            self.__exit__()
            raise

    def _read(self):
        for line in self.proc.stdout:
            try:
                msg = json.loads(line)
                if 'id' in msg:
                    self.replies.put(msg)
            except ValueError:
                continue
        self.replies.put(None)

    def __exit__(self, *_):
        try:
            self.proc.stdin.close()
        except BrokenPipeError:
            pass
        try:
            self.proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()

    def send(self, obj):
        self.proc.stdin.write((json.dumps(obj, ensure_ascii=False) + '\n').encode('utf-8'))
        self.proc.stdin.flush()

    def rpc(self, method, params):
        self.serial += 1
        self.send(dict(id=self.serial, method=method, params=params))
        deadline = time.monotonic() + 75
        while True:
            try:
                msg = self.replies.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                raise TimeoutError(f'{method} 等待超时') from None
            require(msg, 'Codex 已断开连接')
            if 'method' in msg:
                raise RuntimeError('Codex 需要交互授权，请在原生 MCP 中核实后处理')
            if msg['id'] != self.serial:
                continue
            if 'error' in msg:
                raise RuntimeError(f"{method} {safe(msg['error'].get('message'))}")
            return msg['result']

    def call(self, tool, **args):
        require(tool in self.tools, f'当前连接未提供 {tool}')
        response = self.rpc('mcpServer/tool/call', dict(threadId=self.thread, server=SERVER,
                                                        tool=tool, arguments=args))
        body = response.get('structuredContent')
        if not isinstance(body, dict):
            text = next((c['text'] for c in response['content'] if c.get('type') == 'text'), '{}')
            try:
                body = json.loads(text)
            except ValueError:
                raise RuntimeError(f'{tool} 返回无法解析，请检查原任务') from None
        if response.get('isError') and body.get('status') != 'confirmation_required':
            raise RuntimeError(f"{tool} {safe(body.get('code', ''))} {safe(body.get('message','服务未执行'))}")
        if body.get('budget_warning'):
            print('预算提示', safe(body['budget_warning']), 'https://api.seedance.nz/console/agent-connect')
        return body


def check_remote(client, params, prompt):
    acct = client.call('get_account')
    print('可用预算', acct['budget_remaining']['display'], '单次上限',
          (acct.get('per_call_max') or {}).get('display'), flush=True)
    for name in ('create_upload', 'estimate_cost', 'generate_image', 'get_task'):
        require(name in client.tools, f'连接未授权 {name}')
    rows = client.call('list_models', kind='image', query='banana', limit=100)['models']
    require(any(r['model'] == MODEL for r in rows), '未找到 Nano Banana 3 低价版')
    model = client.call('get_model_schema', model=MODEL)['model']
    require(model['model_name'] == MODEL and model['operation'] == 'generate', '模型不匹配')
    require(len(prompt) <= model['prompt_max_length'], '提示词超过平台长度限制')
    options = {r['name']: r.get('options', []) for r in model['parameters']}
    for key, value in params.items():
        require(value in options.get(key, []), f'当前模型不支持 {key}={value}')


def transfer(url, *, data=None, method='GET', headers=None):
    parsed = urlsplit(url)
    require(parsed.scheme == 'https' and parsed.hostname and not parsed.username, '需要有效的 HTTPS 地址')
    # Keep URLs and upload headers out of argv, logs, shell strings and on-disk receipts.
    def quoted(value):
        require(isinstance(value, str) and all(ord(c) >= 32 for c in value), '传输参数无效')
        return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'

    lines = ['url = ' + quoted(url)]
    curl = shutil.which('curl.exe') or shutil.which('curl')
    require(curl, '需要 curl.exe')
    args = [curl, '-q', '--config', '-', '--globoff', '--fail', '--silent', '--proto', '=https',
            '--max-time', '150', '--max-filesize', str(LIMIT)]
    if data is not None:
        require(method in ('PUT', 'POST'), '请核实上传方式')
        args += ['-X', method, '--data-binary', '@' + str(data)]
        for key, value in (headers or {}).items():
            lines.append('header = ' + quoted(key + ': ' + value))
    else:
        args += ['--location', '--max-redirs', '5', '--proto-redir', '=https']
    res = subprocess.run(args, input=('\n'.join(lines) + '\n').encode(), capture_output=True,
                         timeout=160, creationflags=FLAGS)
    require(res.returncode == 0, f'传输失败 curl {res.returncode}，请续查下载或重新申请上传地址')
    return res.stdout


def picture(path):
    path = Path(path).resolve(strict=True)
    with Image.open(path, formats=['JPEG', 'PNG', 'WEBP']) as im:
        mime = Image.MIME[im.format]
        dims = im.size
        im.verify()
    with path.open('rb') as src:
        digest = hashlib.file_digest(src, 'sha256').hexdigest()
    return dict(path=str(path), content_type=mime, size_bytes=path.stat().st_size,
                sha256=digest, dimensions=list(dims))


def upload(client, info):
    path = Path(info['path'])
    ticket = client.call('create_upload', filename=path.name, content_type=info['content_type'],
                         size_bytes=info['size_bytes'])
    require(ticket.get('asset_id') and ticket.get('upload_url'), '缺少上传票据')
    transfer(ticket['upload_url'], method=ticket['method'], headers=ticket.get('headers'), data=path)
    return {'asset_id': ticket['asset_id'], 'kind': 'image', 'role': 'reference'}


def prepare(client, folder, args):
    prompt = prompt_text(args.prompt)
    pics = [picture(p) for p in [args.base, args.style] if p]
    require(len({p['sha256'] for p in pics}) == len(pics), '底图和参考图重复')
    params = {'size': args.ratio, 'metadata.resolution': args.resolution, 'batch': 1}
    check_remote(client, params, prompt)
    if len(pics) == 1:
        require(not (folder / 'input2.json').exists(), '本次输入数量发生变化')
    inputs = []
    for i, pic in enumerate(pics, 1):
        receipt = folder / f'input{i}.json'
        if receipt.exists():
            saved = load(receipt)
            require(saved['file'] == pic, '准备中的素材已变动，请检查本次目录')
            ref = saved['input']
        else:
            ref = upload(client, pic)
            save(receipt, dict(file=pic, input=ref))
        inputs.append(ref)
        print('就绪', i, pic['dimensions'], pic['content_type'], flush=True)
    request = dict(model=MODEL, prompt=prompt, inputs=inputs, params=params, count=1)
    quote = client.call('estimate_cost', **request)
    report = {k: quote.get(k) for k in ('cost', 'range', 'approximate', 'within_budget',
                                        'estimate_available', 'requires_confirmation')}
    save(folder / 'prepared.json', dict(request=request, images=pics, estimate=report,
                                         prompt_path=str(args.prompt.resolve()),
                                         idempotency_key='wangyu-' + uuid.uuid4().hex))
    print(json.dumps({'model': MODEL, 'params': params, 'count': 1, 'estimate': report},
                     ensure_ascii=False), flush=True)


def submit(client, folder, plan, max_cost=None):
    task_file = folder / 'task.json'
    lock = folder / 'submitted.json'
    require(not task_file.exists() and not lock.exists(), '已有提交记录，仅可 resume 或核对平台任务')
    request = plan['request']
    quote = plan['estimate']
    require(prompt_text(Path(plan['prompt_path'])) == request['prompt'], '提示词与报价不匹配')
    require(quote.get('estimate_available') and quote.get('within_budget'), '报价不可用或超出预算')
    require(request['model'] == MODEL and request['count'] == 1 and request['params'].get('batch') == 1,
            '只支持低价版单张生图')
    require(len(request['inputs']) == len(plan['images']) in (1, 2), '输入数量不匹配')
    for i, image in enumerate(plan['images'], 1):
        require(picture(image['path']) == image, '准备后原图发生变化')
        require(load(folder / f'input{i}.json') == dict(file=image, input=request['inputs'][i-1]),
                '输入顺序或素材变化')
    payload = dict(request, idempotency_key=plan['idempotency_key'])
    if max_cost is not None:
        require(math.isfinite(max_cost) and max_cost >= 0, '检查最高费用')
        payload['max_cost'] = max_cost
    if quote.get('requires_confirmation'):
        import sys
        require(sys.stdin.isatty(), '报价需要确认，请保留交互式终端再执行 run')
    require('generate_image' in client.tools and 'get_task' in client.tools, '请检查连接权限')
    save(lock, dict(idempotency_key=plan['idempotency_key'], max_cost=max_cost, time=time.time()))
    result = client.call('generate_image', **payload)
    if result.get('status') == 'confirmation_required':
        print('需要用户确认，估价', quote['cost']['display'], flush=True)
        require(result.get('confirm_token'), '未返回有效确认，停止提交')
        require(input('仅在用户明确同意后输入 APPROVE，其他输入停止。') == 'APPROVE', '未确认，已停止')
        result = client.call('generate_image', **payload, confirm_token=result['confirm_token'])
    task = result.get('task_id')
    require(task, '未取得任务号，请查本站生成记录，禁止再次提交')
    save(task_file, {'task_id': task})
    print('已受理', task, safe(result.get('status')), flush=True)
    return task


def recover_task(client, folder, plan, task_id):
    """Bind only an explicitly verified task after the submit response was lost."""
    require(not (folder / 'task.json').exists(), '已有任务号，不得重新绑定')
    lock = load(folder / 'submitted.json')
    require(lock['idempotency_key'] == plan['idempotency_key'], '回执与本次提交不符')
    matches = [t for t in client.call('list_tasks', limit=100)['tasks'] if t['task_id'] == task_id]
    require(len(matches) == 1 and matches[0].get('model') == plan['request']['model'] == MODEL
            and matches[0].get('kind') == 'image', '请核对本站任务号、账号及低价版模型')
    save(folder / 'task.json', dict(task_id=task_id, recovered=True))


def resume(client, folder, seconds):
    task = load(folder / 'task.json')['task_id']
    deadline = time.monotonic() + seconds
    last = None
    while True:
        now = time.monotonic()
        if now >= deadline:
            raise TimeoutError('本次等待结束，请对原目录执行 resume')
        result = client.call('get_task', task_id=task, wait_seconds=min(25, math.ceil(deadline - now)))
        require(result.get('task_id') == task, '返回任务号不一致')
        status = result.get('status')
        if status != last:
            print(task, safe(status), result.get('progress'), flush=True)
            last = status
        if status == 'succeeded':
            break
        require(status in ('queued', 'submitted', 'pending', 'processing', 'running', 'in_progress'),
                f"任务停止 {safe(status)} {safe(result.get('message', ''))}，请核对原任务")
        time.sleep(max(0, 4 - (time.monotonic() - now)))
    summary = {k: result.get(k) for k in ('task_id', 'status', 'cost', 'budget_remaining')}
    web = result.get('web_url') or ''
    if re.fullmatch(r'https://api\.seedance\.nz/creations(?:\?record=[\w.-]+)?', web):
        summary['web_url'] = web
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    if not (folder / 'result.json').exists():
        save(folder / 'result.json', summary)
    images = [o for o in result.get('outputs', []) if o.get('kind') == 'image' and o.get('url')]
    require(len(images) == 1, '请核对原任务输出，未找到唯一的成图地址')
    data = transfer(images[0]['url'])
    with Image.open(io.BytesIO(data), formats=['PNG', 'JPEG', 'WEBP']) as im:
        ext = {'PNG': '.png', 'JPEG': '.jpg', 'WEBP': '.webp'}[im.format]
        im.load()
        print('下载原件', im.format, im.size, len(data), flush=True)
    path = folder / ('original' + ext)
    with NamedTemporaryFile(dir=folder, suffix='.part', delete=False) as out:
        out.write(data)
    # Publish only after the complete file is on disk. Never replace an existing original.
    staged = Path(out.name)
    if os.name == 'nt':
        staged.rename(path)
    else:
        os.link(staged, path)
        staged.unlink()
    return path


def package(folder, plan, original):
    files = [Path(p['path']) for p in plan['images']]
    for path, image in zip(files, plan['images']):
        require(picture(path) == image, '输入图片与出图时不同，请按原件恢复')
    report = verify(files[0], original, folder / 'verify', *files[1:])
    delivery = deliver(report, folder / '最终交付')
    print(json.dumps(delivery, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    prep = actions.add_parser('prepare', help='仅上传指定图片并按实际输入报价')
    run = actions.add_parser('run', help='明确授权后提交一次并取图')
    again = actions.add_parser('resume', help='仅续查原任务或离线恢复交付')
    for action in (prep, run, again):
        action.add_argument('--work', type=Path, required=True, help='本次单张出图的独立目录')
    prep.add_argument('--prompt', type=Path, required=True)
    prep.add_argument('--base', type=Path, required=True)
    prep.add_argument('--style', type=Path)
    prep.add_argument('--ratio', default='auto')
    prep.add_argument('--resolution', type=str.lower, default='4k', choices=['1k', '2k', '4k', '8k'])
    run.add_argument('--max-cost', type=float, help='用户给出的单次费用上限，按网站显示币种')
    again.add_argument('--task-id', help='仅用于提交已受理但响应丢失，传入已核实的原任务号')
    for action in (run, again):
        action.add_argument('--wait', type=int, default=900, help='最多等待秒数，超时仅续查原任务')
    args = parser.parse_args()
    folder = args.work.resolve()
    require(not folder.is_relative_to(Path(__file__).resolve().parents[1]), '请选择项目目录')
    prepared = folder / 'prepared.json'
    if args.action == 'prepare':
        folder.mkdir(parents=True, exist_ok=True)
        require(all(p.name in ('input1.json', 'input2.json') for p in folder.iterdir()),
                '请核对现有报价或回执，已有任务仅可 resume')
        with CodexMCP() as client:
            prepare(client, folder, args)
        return
    plan = load(prepared)
    originals = [f for f in folder.glob('original.*') if f.suffix.lower() in ('.png', '.webp', '.jpg')]
    require(args.wait > 0, '等待时间应为正数')
    if args.action == 'run':
        require(not originals and not any((folder / name).exists() for name in
                ('submitted.json', 'task.json', 'result.json', '最终交付')),
                '已有提交或交付记录，禁止重复提交，请使用 resume')
        with CodexMCP() as client:
            submit(client, folder, plan, args.max_cost)
            original = resume(client, folder, args.wait)
    elif originals:
        require(len(originals) == 1, '存在多份原件，请核对输出')
        original = originals[0]
    else:
        require(args.task_id or (folder / 'task.json').is_file(),
                '查无任务号，请在平台核查是否已受理，禁止重新提交')
        with CodexMCP() as client:
            if args.task_id:
                recover_task(client, folder, plan, args.task_id)
            original = resume(client, folder, args.wait)
    package(folder, plan, original)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, KeyError, EOFError, subprocess.SubprocessError) as error:
        raise SystemExit(safe(error)) from None
