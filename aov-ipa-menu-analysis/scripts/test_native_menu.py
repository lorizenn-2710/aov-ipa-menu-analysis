import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import prepare_native_menu as menu


def config():
    return {'schema_version': 1, 'namespace': 'org.example.menu', 'title': 'Example', 'tabs': [
        {'id': 'general', 'title': 'General', 'items': [
            {'id': 'enabled', 'title': 'Enabled', 'type': 'toggle', 'default': False},
            {'id': 'opacity', 'title': 'Opacity', 'type': 'slider', 'min': 0.2, 'max': 1, 'default': 0.8},
            {'id': 'theme', 'title': 'Theme', 'type': 'choice', 'options': ['Dark', 'Light'], 'default': 0},
            {'id': 'refresh', 'title': 'Refresh', 'type': 'action'}]}]}


class MenuConfigurationTests(unittest.TestCase):
    def test_valid_config_counts_and_no_mutation(self):
        c = config(); before = copy.deepcopy(c)
        result = menu.validate_config(c)
        self.assertEqual(result['items'], 4)
        self.assertEqual(result['control_types'], {**dict.fromkeys(('toggle', 'slider', 'choice', 'action'), 1), 'text': 0})
        self.assertEqual(c, before)

    def test_boolean_number_confusion_rejected(self):
        for index, key in ((1, 'min'), (1, 'default'), (2, 'default')):
            c = config(); c['tabs'][0]['items'][index][key] = True
            with self.subTest(index=index, key=key), self.assertRaises(ValueError):
                menu.validate_config(c)
        c = config(); c['schema_version'] = True
        with self.assertRaises(ValueError): menu.validate_config(c)
        c = config(); c['tabs'][0]['items'][0]['default'] = 1
        with self.assertRaises(ValueError): menu.validate_config(c)

    def test_duplicate_ids_global_and_unknown_fields_rejected(self):
        for scope in ('top', 'tab', 'item', 'duplicate_tab', 'duplicate_item'):
            c = config()
            if scope == 'top': c['endpoint'] = 'unexpected'
            elif scope == 'tab': c['tabs'][0]['extra'] = 1
            elif scope == 'item': c['tabs'][0]['items'][3]['default'] = False
            elif scope == 'duplicate_tab': c['tabs'].append(copy.deepcopy(c['tabs'][0]))
            else:
                tab = copy.deepcopy(c['tabs'][0]); tab['id'] = 'second'; c['tabs'].append(tab)
            with self.subTest(scope=scope), self.assertRaises(ValueError): menu.validate_config(c)

    def test_slider_finite_range_and_float_precision(self):
        for values in ((0, 1, float('nan')), (0, float('inf'), 0), (1, 1, 1),
                       (0, 1, 2), (-1e100, 1, 0), (1, 1 + 1e-10, 1), (0, 1e-100, 0)):
            c = config(); item = c['tabs'][0]['items'][1]
            item.update(zip(('min', 'max', 'default'), values))
            with self.subTest(values=values), self.assertRaises(ValueError): menu.validate_config(c)

    def test_choice_index_and_option_identity(self):
        for options, default in ((['Same', 'Same'], 0), (['A', 'B'], 2), (['A'], 0),
                                 (['A', 'B'], 0.5), (['A', ' '], 0)):
            c = config(); c['tabs'][0]['items'][2].update(options=options, default=default)
            with self.subTest(options=options, default=default), self.assertRaises(ValueError): menu.validate_config(c)

    def test_item_and_tab_budgets(self):
        for count in (0, 9):
            c = config(); c['tabs'] = [dict(c['tabs'][0], id='tab' + str(i)) for i in range(count)]
            with self.subTest(count=count), self.assertRaises(ValueError): menu.validate_config(c)
        c = config(); c['tabs'][0]['items'] = []
        with self.assertRaises(ValueError): menu.validate_config(c)

    def test_namespaces_and_utf16_title_limit(self):
        for namespace in ('plain', '../org.bad', 'org example', '', 7):
            c = config(); c['namespace'] = namespace
            with self.subTest(namespace=namespace), self.assertRaises(ValueError): menu.validate_config(c)
        c = config(); c['title'] = '\U0001f600' * 51
        with self.assertRaises(ValueError): menu.validate_config(c)

    def test_duplicate_keys_and_nonfinite_json_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / 'config.json'
            for raw in ('{"schema_version":1,"schema_version":1}', '{"tabs":[{"id":"a","id":"b"}]}', '{"a":NaN}'):
                p.write_text(raw)
                with self.subTest(raw=raw), self.assertRaises(ValueError): menu.read_config(p)

    def test_config_limits_symlinks_and_depth(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / 'config.json'
            p.write_bytes(b' ' * (menu.MAX_CONFIG + 1))
            with self.assertRaises(ValueError): menu.read_config(p)
            p.write_text('[' * 40 + '0' + ']' * 40)
            with self.assertRaises(ValueError): menu.read_config(p)
            link = Path(temp) / 'link.json'; link.symlink_to(p)
            with self.assertRaises(ValueError): menu.read_config(link)

    def test_preparation_is_exclusive_and_completion_manifest_last(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); asset = root / 'assets/NativeMenuKit'; asset.mkdir(parents=True)
            for name in menu.ASSET_NAMES: (asset / name).write_text('original fixture ' + name)
            destination = root / 'prepared'
            with mock.patch.object(menu.validate_package, 'verify', return_value={'valid': True}):
                result = menu.prepare(config(), destination, skill_root=root)
                with self.assertRaises(ValueError): menu.prepare(config(), destination, skill_root=root)
            self.assertFalse(result['completion']['ipa_modified'])
            self.assertFalse(result['completion']['ios_compile_verified'])
            self.assertEqual(json.loads((destination / 'menu.json').read_text()), config())
            self.assertEqual(len(result['generated_files']), 5)
            self.assertTrue((destination / 'menu-preparation.json').is_file())

    def test_invalid_config_and_bad_package_do_not_create_output(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / 'output'
            with self.assertRaises(ValueError): menu.prepare({}, dest)
            self.assertFalse(dest.exists())
            with mock.patch.object(menu.validate_package, 'verify', return_value={'valid': False}):
                with self.assertRaises(ValueError): menu.prepare(config(), dest)
            self.assertFalse(dest.exists())

    def test_io_failure_has_no_complete_marker(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); asset = root / 'assets/NativeMenuKit'; asset.mkdir(parents=True)
            for name in menu.ASSET_NAMES: (asset / name).write_text('fixture')
            dest = root / 'out'
            with mock.patch.object(menu.validate_package, 'verify', return_value={'valid': True}), \
                 mock.patch.object(menu.shutil, 'copyfileobj', side_effect=OSError('disk full')):
                with self.assertRaises(OSError): menu.prepare(config(), dest, skill_root=root)
            self.assertFalse((dest / 'menu-preparation.json').exists())

    def test_target_changed_between_inspections_rejected(self):
        discovery = {'source': {'sha256': 'a' * 64, 'app_root': 'Payload/App.app'}}
        audit = {'source': {'sha256': 'b' * 64}}
        with mock.patch.object(menu.variants, 'scan', return_value=discovery), \
             mock.patch.object(menu.auditor, 'audit', return_value=audit):
            with self.assertRaisesRegex(ValueError, 'changed'): menu.assess_target(Path('unused'), {})


if __name__ == '__main__':
    unittest.main()
