import copy
import unittest

import prepare_native_menu as menu


def config():
    return {'schema_version': 1, 'namespace': 'org.example.schema8', 'title': 'Own menu',
            'tabs': [{'id': 'general', 'title': 'General', 'items': [
                {'id': 'message', 'title': 'Message', 'type': 'text', 'default': ' Hello ', 'max_length': 32},
                {'id': 'choice', 'title': 'Catalog', 'type': 'choice',
                 'options': ['Item ' + str(i) for i in range(64)], 'default': 40},
                {'id': 'unbound', 'title': 'Not implemented', 'type': 'action', 'enabled': False,
                 'disabled_reason': 'No host adapter for this item yet.'}]}]}


class ExtendedMenuSchemaTests(unittest.TestCase):
    def test_text_catalog_and_explicit_unbound_item(self):
        c = config(); before = copy.deepcopy(c)
        summary = menu.validate_config(c)
        self.assertEqual(summary['control_types']['text'], 1)
        self.assertEqual(summary['disabled_items'], 1)
        self.assertEqual(c, before)
        self.assertEqual(c['tabs'][0]['items'][0]['default'], ' Hello ')

    def test_text_controls_and_unicode_length(self):
        for text in ('line\nline', 'line\rline', 'a\tb', '\x00', '\x85', '\u2028', '\u2029', '\U0001f600' * 17):
            c = config(); c['tabs'][0]['items'][0]['default'] = text
            with self.subTest(text=repr(text)), self.assertRaises(ValueError): menu.validate_config(c)
        c = config(); c['tabs'][0]['items'][0]['default'] = ''
        menu.validate_config(c)

    def test_text_max_length_is_strict_integer_and_required(self):
        for maximum in (0, 257, True, 1.0):
            c = config(); c['tabs'][0]['items'][0]['max_length'] = maximum
            with self.subTest(maximum=maximum), self.assertRaises(ValueError): menu.validate_config(c)
        c = config(); del c['tabs'][0]['items'][0]['max_length']
        with self.assertRaises(ValueError): menu.validate_config(c)

    def test_choice_catalog_bounds(self):
        c = config(); c['tabs'][0]['items'][1]['options'] = [str(i) for i in range(256)]
        menu.validate_config(c)
        c['tabs'][0]['items'][1]['options'].append('256')
        with self.assertRaises(ValueError): menu.validate_config(c)

    def test_disabled_reason_does_not_silently_disable_active_item(self):
        for change in ({'enabled': True}, {'enabled': 0}, {'enabled': 'false'}, {'disabled_reason': ' '},
                       {'disabled_reason': '\U0001f600' * 81}):
            c = config(); c['tabs'][0]['items'][2].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError): menu.validate_config(c)

    def test_appearance_range_and_style(self):
        c = config(); c['appearance'] = {'style': 'compact-dark', 'accent_color': '#22aaFF',
            'panel_width': 360, 'panel_height': 540, 'font_size': 16, 'bubble_size': 52}
        menu.validate_config(c)
        for key, value in (('style', 'arbitrary'), ('accent_color', 'blue'), ('accent_color', '#fff'),
                           ('panel_width', 259), ('panel_height', 801), ('font_size', True),
                           ('bubble_size', float('inf')), ('unknown', 1)):
            bad = copy.deepcopy(c); bad['appearance'][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError): menu.validate_config(bad)

    def test_published_size_cannot_exceed_native_reader_limit(self):
        c = config(); c['tabs'] = []
        for tab in range(4):
            c['tabs'].append({'id': 'tab' + str(tab), 'title': 'Tab', 'items': [
                {'id': 'c' + str(tab) + '_' + str(i), 'title': 'Choice', 'type': 'choice', 'default': 0,
                 'options': [str(j).zfill(3) + 'x' * 90 for j in range(256)]} for i in range(32)]})
        with self.assertRaisesRegex(ValueError, '1 MiB'): menu.validate_config(c)

    def test_primary_study_geometry_has_one_source_of_truth(self):
        c = config(); c['appearance'] = {'style': 'primary-study', 'font_size': 14}
        menu.validate_config(c)
        c['appearance']['panel_width'] = 400
        with self.assertRaisesRegex(ValueError, 'responsive'): menu.validate_config(c)


if __name__ == '__main__':
    unittest.main()
