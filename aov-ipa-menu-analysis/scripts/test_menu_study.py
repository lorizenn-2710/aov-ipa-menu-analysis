import unittest

from create_menu_study import make_study


def catalog():
    return {'source_binary_sha256': 'a' * 64, 'page_cfg': {'pages': [{'title': 'MAIN'}, {'title': 'MACRO'}]},
            'control_bindings': [
                {'label': 'Known slider', 'page_candidates': ['MAIN'], 'setting_key': 'CameraHeight', 'control_kind': 'slider'},
                {'label': 'Unknown slider', 'page_candidates': ['MAIN'], 'setting_key': 'UnknownRange', 'control_kind': 'slider'},
                {'label': 'Ambiguous owner', 'page_candidates': ['MAIN', 'MACRO'], 'control_kind': 'toggle_or_action'}]}


class OriginalMenuStudyTests(unittest.TestCase):
    def test_original_controls_disabled_and_no_unknown_range_invented(self):
        config, evidence = make_study(catalog())
        known, unknown = config['tabs'][0]['items'][:2]
        self.assertEqual((known['min'], known['max']), (0, 5))
        self.assertFalse(known['enabled'])
        self.assertEqual(unknown['type'], 'action')
        self.assertNotIn('max', unknown)
        self.assertEqual(len(evidence['skipped']), 1)
        self.assertFalse(evidence['original_source_recovered'])

    def test_dynamic_empty_page_is_an_explicit_placeholder(self):
        config, evidence = make_study(catalog())
        item = config['tabs'][1]['items'][0]
        self.assertFalse(item['enabled'])
        self.assertIn('unresolved', item['disabled_reason'])
        self.assertEqual(config['namespace'], 'org.example.NativeMenuOriginalUIStudyV8')
        self.assertFalse(evidence['pixel_identity_verified'])

    def test_invalid_or_duplicate_page_catalog_rejected(self):
        for change in ('hash', 'duplicate', 'missing'):
            c = catalog()
            if change == 'hash': c['source_binary_sha256'] = 'invalid'
            elif change == 'duplicate': c['page_cfg']['pages'].append({'title': 'MAIN'})
            else: del c['control_bindings']
            with self.subTest(change=change), self.assertRaises(ValueError): make_study(c)


if __name__ == '__main__':
    unittest.main()
