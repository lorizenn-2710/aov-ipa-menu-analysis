import copy
import unittest

from build_native_menu import validate_embedded_config


def menu():
    return {'schema_version': 1, 'namespace': 'org.example.build.test', 'title': 'Own title', 'tabs': [
        {'id': 'ownTab', 'title': 'Own tab', 'items': [
            {'id': 'gridVisible', 'title': 'Visible', 'type': 'toggle', 'default': False},
            {'id': 'gridOpacity', 'title': 'Opacity', 'type': 'slider', 'min': 0.1, 'max': 0.5, 'default': 0.2},
            {'id': 'theme', 'title': 'Theme', 'type': 'choice', 'options': ['Host', 'Light', 'Dark'], 'default': 0},
            {'id': 'showModuleInfo', 'title': 'Info', 'type': 'action'}]}]}


class EmbeddedAdapterContractTests(unittest.TestCase):
    def test_custom_labels_tabs_namespace_supported_without_mutation(self):
        config = menu(); before = copy.deepcopy(config)
        validate_embedded_config(config)
        self.assertEqual(before, config)

    def test_schema_valid_unknown_feature_rejected_before_native_build(self):
        config = menu(); config['tabs'][0]['items'][0]['id'] = 'unimplementedFeature'
        with self.assertRaisesRegex(ValueError, 'no adapter'): validate_embedded_config(config)

    def test_supported_id_with_wrong_type_rejected(self):
        config = menu(); config['tabs'][0]['items'][0] = {'id': 'gridVisible', 'title': 'Wrong', 'type': 'action'}
        with self.assertRaisesRegex(ValueError, 'no adapter'): validate_embedded_config(config)

    def test_slider_range_must_be_accepted_by_real_adapter(self):
        for lo, hi in ((0, 0.5), (0.1, 1)):
            config = menu(); config['tabs'][0]['items'][1].update(min=lo, max=hi)
            with self.subTest(lo=lo, hi=hi), self.assertRaisesRegex(ValueError, 'opacity'):
                validate_embedded_config(config)

    def test_theme_options_match_the_implemented_states(self):
        config = menu(); config['tabs'][0]['items'][2]['options'].append('Unsupported')
        with self.assertRaisesRegex(ValueError, 'three choices'): validate_embedded_config(config)


if __name__ == '__main__':
    unittest.main()
