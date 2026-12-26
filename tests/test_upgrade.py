"""Network-free smoke and regression tests for Wangyu 2.7."""
import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SK = ROOT / 'architectural-render-wangyu-v2'
sys.path.insert(0, str(SK / 'scripts'))
import api_render as api
import zhenzhen_mcp as zz
from validate_prompt import check_richness, load_prompt_fields
from prepare_node import prompt_text
from frame_math import projection
from camera_utils import apply_frame
from gimp_finish import script, PRESETS


class Upgrade(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.png = self.root / '图.png'
        Image.new('RGB',(80,60),'#315467').save(self.png)
        self.sample = SK / 'examples/exterior_golden.json'

    def test_templates_and_single(self):
        for sample in ('exterior', 'interior'):
            path = SK / ('examples/' + sample + '_golden.json')
            fields, compact = load_prompt_fields(path)
            self.assertEqual(prompt_text(path), compact)
            solo = {k: v.replace('@Image 2', '本次要求依据') for k, v in fields.items()}
            path = self.root / 'solo.json'
            path.write_text(json.dumps(solo), encoding='utf8')
            self.assertEqual(json.loads(prompt_text(path)), solo)
            solo['overall_tone'] = '冷' * 150
            self.assertTrue(any('色相公式' in i for i in check_richness(solo)[1]))
            path.write_text(json.dumps(solo), encoding='utf8')
            with self.assertRaisesRegex(ValueError, 'RICHNESS_FAIL'):
                prompt_text(path)

    def test_quality(self):
        fields, _ = load_prompt_fields(self.sample)
        fields['weather'] = '干燥'
        fields['light_effect'] = '湿铺装'
        self.assertTrue(any('逻辑矛盾' in s for s in check_richness(fields)[1]))
        fields['light_effect'] = '石材在夕阳下投出长影'
        self.assertFalse(any('干燥' in s for s in check_richness(fields)[1]))
        with self.assertRaisesRegex(ValueError, 'RICHNESS_FAIL'):
            prompt_text(SK / 'examples/daylight.json')

    def test_rejects_duplicate_fields(self):
        path = self.root / 'duplicate.json'
        path.write_text('{"weather":"A","weather":"B"}', encoding='utf8')
        with self.assertRaisesRegex(ValueError, '重复字段'):
            prompt_text(path)

    def test_frame_projection(self):
        c = dict(aspect=None, perspective=True, fov=90, isheight=True)
        apply_frame(c,dict(source='WangyuSafeFrame',aspect=1,viewport=2))
        self.assertEqual(c['aspect'],1)
        ortho, lens, x, y = projection(c, 200, 200, .5, (.1,.2))
        self.assertAlmostEqual(lens,36)
        self.assertAlmostEqual(x,.2)
        self.assertAlmostEqual(y,.2)
        c.update(perspective=False,h=6)
        self.assertEqual(projection(c,200,200)[0],6)
        self.assertEqual(projection(c,300,100)[0],12)
        c = dict(aspect=1.33)
        apply_frame(c, dict(source='HyLanSafeFrame',aspect=1,viewport=None))
        self.assertEqual(c['frame_source_aspect'],1.33)

    def test_recipe(self):
        alpha = self.root / 'mask.png'
        Image.new('RGBA',(80,60),(40,40,50,0)).save(alpha)
        layer = dict(PRESETS['natural'][0],mask=alpha.name)
        code, size = script(self.png, [layer], self.root)
        self.assertEqual(size,(80,60))
        self.assertIn('ADD-MASK-SELECTION', code)
        with self.assertRaises(ValueError):
            script(self.png, [dict(layer,mask=self.png)],self.root)
        with self.assertRaises(ValueError):
            script(self.png, [dict(layer,curves={'red':[0,0,-.2,1]})],self.root)

    def invoke(self, action, name, *extra):
        argv = ['api_render.py',action,'--work',str(self.root/name)]
        if action != 'resume':
            argv += ['--provider',name,'--prompt',str(self.sample),'--style',str(self.png),
                     '--base',str(self.png),'--material-id',str(self.png),*extra]
        with patch.object(sys,'argv',argv):
            return api.main()

    def test_api_rejects_unconfigured_endpoint_offline(self):
        with patch.object(api,'request') as network, patch.dict(os.environ,{'RUNNINGHUB_ENDPOINT':''}):
            with self.assertRaises(ValueError):
                self.invoke('run','runninghub')
            network.assert_not_called()

    def test_api_routes(self):
        for name, params in [('runninghub',['--endpoint','/openapi/v2/model/image-to-image']),
                             ('zhenzhen', ['--ratio','match-base']),('gemini',['--model','demo'])]:
            calls = []
            def fake(url,headers=None,body=None,binary=False):
                if binary:
                    self.assertIsNone(headers)
                    return self.png.read_bytes()
                if url.endswith('/upload'):
                    return {'data':{'url':'https://example.invalid/asset'}}
                if url.endswith(('/query','/task1')):
                    return {'status':'SUCCESS','results':[{'url':'https://example.invalid/ok'}]}
                calls.append(body)
                if name == 'gemini':
                    part = {'inlineData':{'data':base64.b64encode(self.png.read_bytes()).decode()}}
                    return {'candidates':[{'content':{'parts':[part]}}]}
                self.assertEqual(len(body.get('imageUrls') or body['images']),2)
                if name == 'zhenzhen':
                    self.assertEqual(body['size'],'4:3')
                return {'taskId':'task1'}
            with patch.object(api,'request',side_effect=fake) as network, patch.dict(
                    os.environ,{api.ROUTES[name][1]:'local-test-secret'}):
                self.invoke('preview',name,*params)
                network.assert_not_called()
                first = self.invoke('run',name,*params)
                self.assertEqual(len(first['files']),4)
                network.reset_mock()
                self.assertEqual(first,self.invoke('resume',name))
                with self.assertRaises(ValueError):
                    self.invoke('run',name,*params)
                network.assert_not_called()
                self.assertEqual(len(calls),1)
                expected = load_prompt_fields(self.sample)[1]
                if name == 'gemini':
                    self.assertEqual(calls[0]['contents'][0]['parts'][-1]['text'], expected)
                else:
                    self.assertEqual(calls[0]['prompt'], expected)
                self.assertNotIn('local-test-secret',(self.root/name/'api-request.json').read_text('utf8'))

    def test_mcp_quote_inputs_and_single_submission(self):
        style = self.root / 'style.png'
        Image.new('RGB', (64, 48), 'white').save(style)
        job = self.root / 'quote'
        argv = ['zhenzhen_mcp.py', 'prepare', '--work', str(job), '--prompt', str(self.sample),
                '--base', str(self.png), '--style', str(style)]
        client = Mock(tools={'generate_image', 'get_task'})
        client.call.return_value = dict(estimate_available=True, within_budget=True)
        with patch.object(zz, 'CodexMCP') as session, patch.object(zz, 'check_remote'), \
                patch.object(zz, 'upload', side_effect=[{'asset_id': 'base'}, {'asset_id': 'style'}]), \
                patch.object(sys, 'argv', argv):
            session.return_value.__enter__.return_value = client
            zz.main()
        plan = zz.load(job / 'prepared.json')
        request = plan['request']
        client.call.assert_called_once_with('estimate_cost', **request)
        self.assertEqual(request['model'], 'zhenzhen-image-nb-3-lowprice')
        self.assertEqual(request['params'], {'size': 'auto', 'metadata.resolution': '4k', 'batch': 1})
        self.assertEqual([i['asset_id'] for i in request['inputs']], ['base', 'style'])
        self.assertEqual(request['count'], 1)
        client.call.reset_mock()
        client.call.return_value = {'task_id': 'mock-task'}
        zz.submit(client, job, plan)
        with self.assertRaises(ValueError):
            zz.submit(client, job, plan)
        client.call.assert_called_once_with('generate_image', **request, idempotency_key=plan['idempotency_key'])

    def test_async_recovery(self):
        with patch.object(api,'request',side_effect=[{'url':'https://example.invalid/a'}]*2+
                         [{'task_id':'task1'},RuntimeError('lost')]), patch.dict(
                         os.environ,{'ZHENZHEN_API_KEY':'test'}):
            with self.assertRaisesRegex(RuntimeError,'lost'):
                self.invoke('run','zhenzhen')
        with patch.object(api,'request',side_effect=[{'data':{'status':'FINISHED','images':[
                'https://example.invalid/res']}},self.png.read_bytes()]) as network, patch.dict(
                os.environ,{'ZHENZHEN_API_KEY':'test'}):
            self.assertEqual(self.invoke('resume','zhenzhen')['status'],'ready')
            self.assertEqual(network.call_count,2)
            self.assertTrue(network.call_args_list[0].args[0].endswith('/task1'))


if __name__ == '__main__':
    unittest.main()
