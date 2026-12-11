"""Regression tests to run inside the MEFinder checkout (no real services)."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from src.me_finder.parsers.api_registry import bound_provider, MAGPIE_ID
from src.me_finder.parsers.vision_api import (
    VisionAPIError, default_fallback_provider, load_vision_provider,
    read_vision_config_data, save_vision_policy, save_vision_provider,
    vision_config_summary,
)
from src.me_finder.application.import_parser_executor import ImportParserExecutor
from src.me_finder.parsers.mineru_api import MinerUError


class PoolAuthorityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / 'vision.json'
        self.bridge = self.root / 'bridge.json'
        env = patch.dict(os.environ, {'ME_FINDER_MAGPIE_CONNECTION': str(self.bridge),
                                     'ME_FINDER_VISION_CONFIG': str(self.path)})
        env.start()
        self.addCleanup(env.stop)

    def provider(self, pid='p', **kwargs):
        return {'id': pid, 'name': pid, 'api_base': 'http://127.0.0.1:8123/v1',
                'model': 'B', 'text_model': 'A', 'enabled': True,
                'model_mode': 'picked', 'enabled_models': ['A', 'B'],
                'catalog_models': ['A', 'B'], **kwargs}

    def bind(self, pid='p', model='A'):
        save_vision_policy({'fallback_provider_id': pid, 'fallback_model': model,
                            'auto_fallback_from_mineru': True}, self.path)

    def check_blocked(self, pid='p', model='A'):
        summary = vision_config_summary(self.path)
        self.assertFalse(summary['auto_fallback_from_mineru'])
        self.assertIsNone(summary['fallback_provider_id'])
        self.assertEqual(summary['fallback_binding_provider_id'], pid)
        self.assertEqual(summary['fallback_binding_model'], model)
        self.assertIsNone(default_fallback_provider(self.path))
        with self.assertRaises(VisionAPIError):
            bound_provider(self.path, pid, model_override=model)
        with self.assertRaises(VisionAPIError):
            self.bind(pid, model)
        stored = json.loads(self.path.read_text())
        self.assertEqual(stored['fallback_model'], model)
        self.assertTrue(stored['auto_fallback_from_mineru'])

    def test_picked_disable_and_reenable_preserves_intent(self):
        save_vision_provider(self.provider(), self.path)
        self.bind()
        self.assertEqual(default_fallback_provider(self.path).model, 'A')
        save_vision_provider(self.provider(enabled_models=['B']), self.path)
        self.check_blocked()
        self.assertEqual(load_vision_provider('p', self.path).model, 'B')
        with self.assertRaises(VisionAPIError):
            bound_provider(self.path, 'p', translation=True)
        save_vision_provider(self.provider(enabled_models=['A', 'B']), self.path)
        self.assertEqual(default_fallback_provider(self.path).model, 'A')

    def test_explicit_empty_does_not_fall_back_to_another_provider(self):
        save_vision_provider(self.provider(), self.path)
        save_vision_provider(self.provider('other'), self.path)
        self.bind()
        save_vision_provider(self.provider(enabled_models=[]), self.path)
        self.check_blocked()
        with self.assertRaises(VisionAPIError):
            load_vision_provider('p', self.path)

    def test_all_then_picked(self):
        save_vision_provider(self.provider(model_mode='all', enabled_models=['B']), self.path)
        self.bind()
        self.assertEqual(default_fallback_provider(self.path).model, 'A')
        save_vision_provider(self.provider(model_mode='picked', enabled_models=['B']), self.path)
        self.check_blocked()

    def test_all_catalog_removal(self):
        save_vision_provider(self.provider(model_mode='all', enabled_models=['B']), self.path)
        self.bind()
        save_vision_provider(self.provider(model_mode='all', enabled_models=['B'], catalog_models=['B']), self.path)
        self.check_blocked()

    def publish_bridge(self, models):
        self.bridge.write_text(json.dumps({'base_url': 'http://127.0.0.1:8124/v1',
            'api_key': 'synthetic-test-key', 'models': models}))

    def test_magpie_live_grant_and_local_pool_are_both_required(self):
        self.publish_bridge([{'id':'A','images':True}, {'id':'B','images':True}])
        p = self.provider(MAGPIE_ID)
        save_vision_provider(p, self.path)
        self.bind(MAGPIE_ID)
        save_vision_provider({**p, 'enabled_models':['B']}, self.path)
        self.check_blocked(MAGPIE_ID)
        save_vision_provider(p, self.path)
        self.publish_bridge([{'id':'A','images':False}, {'id':'B','images':True}])
        self.check_blocked(MAGPIE_ID)
        self.assertEqual(bound_provider(self.path, MAGPIE_ID, translation=True).model, 'A')
        self.publish_bridge([])
        self.check_blocked(MAGPIE_ID)
        self.assertEqual(vision_config_summary(self.path)['providers'][0]['vision_pool_models'], [])
        self.publish_bridge([{'id':'A','images':True}, {'id':'B','images':True}])
        self.assertEqual(default_fallback_provider(self.path).model, 'A')
        self.assertNotIn('synthetic-test-key', self.path.read_text())

    def test_legacy_without_pool_field(self):
        p = self.provider()
        for key in ('model_mode', 'enabled_models', 'catalog_models'):
            del p[key]
        save_vision_provider(p, self.path)
        self.bind(model='manual-model')
        self.assertEqual(default_fallback_provider(self.path).model, 'manual-model')

    def test_actual_executor_uses_pin_and_no_cascade(self):
        save_vision_provider(self.provider('first'), self.path)
        save_vision_provider(self.provider('p'), self.path)
        self.bind()
        calls = []
        def provider(root, target, source_id, pid, **kwargs):
            chosen = bound_provider(self.path, pid, model_override=kwargs.get('model_override'))
            calls.append((pid, chosen.model))
            raise VisionAPIError('simulated failure')
        jobs = Mock()
        executor = ImportParserExecutor(self.root, parse_with_mineru=Mock(), parse_with_provider=provider)
        def execute():
            return executor._handle_mineru_failure('job', self.root/'synthetic.pdf', 'source',
                exc=MinerUError('simulated failure', allow_parser_fallback=True), jobs=jobs)
        self.assertFalse(execute())
        self.assertEqual(calls, [('p','A')])
        self.assertEqual(jobs.switch_import_job_route.call_args.kwargs['vision_model'], 'A')
        calls.clear()
        save_vision_provider(self.provider(enabled_models=['B']), self.path)
        self.assertFalse(execute())
        self.assertEqual(calls, [])

if __name__ == '__main__':
    unittest.main()
