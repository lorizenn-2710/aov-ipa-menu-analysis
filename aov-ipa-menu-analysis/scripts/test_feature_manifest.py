import copy
import unittest

from build_native_menu import validate_feature_bindings, validate_feature_manifest


def config():
    return {'schema_version': 1, 'namespace': 'org.example.customFeatures', 'title': 'Custom', 'tabs': [
        {'id': 'custom', 'title': 'Custom', 'items': [
            {'id': 'my.message', 'title': 'Message', 'type': 'text', 'default': '', 'max_length': 80},
            {'id': 'my.counter', 'title': 'Count', 'type': 'action'},
            {'id': 'unimplemented', 'title': 'Needs host integration', 'type': 'action',
             'enabled': False, 'disabled_reason': 'No host implementation'}]}]}


def manifest():
    return {'schema_version': 1, 'features': [{'id': 'my.message', 'type': 'text'},
                                           {'id': 'my.counter', 'type': 'action'}]}


class FeatureManifestTests(unittest.TestCase):
    def test_new_identifiers_and_disabled_unbound_row_are_supported(self):
        c, m = config(), manifest(); before = copy.deepcopy((c, m))
        result = validate_feature_bindings(c, m)
        self.assertEqual(result['enabled_menu_items'], 2)
        self.assertEqual(result['disabled_menu_items'], 1)
        self.assertFalse(result['native_registry_registration_checked_here'])
        self.assertEqual((c, m), before)

    def test_enabled_unknown_feature_is_rejected(self):
        c = config(); c['tabs'][0]['items'][2]['enabled'] = True
        del c['tabs'][0]['items'][2]['disabled_reason']
        with self.assertRaisesRegex(ValueError, 'no matching feature'): validate_feature_bindings(c, manifest())

    def test_wrong_type_is_not_treated_as_a_valid_binding(self):
        m = manifest(); m['features'][0]['type'] = 'toggle'
        with self.assertRaisesRegex(ValueError, 'ID/type'): validate_feature_bindings(config(), m)

    def test_manifest_duplicates_unknown_fields_and_invalid_types(self):
        cases = []
        m = manifest(); m['features'].append(copy.deepcopy(m['features'][0])); cases.append(m)
        m = manifest(); m['features'][0]['code'] = 'ignored'; cases.append(m)
        m = manifest(); m['features'][0]['type'] = 'eval'; cases.append(m)
        m = manifest(); m['schema_version'] = True; cases.append(m)
        m = manifest(); m['features'][0]['id'] = '../bad'; cases.append(m)
        m = manifest(); m['features'] = {}; cases.append(m)
        for m in cases:
            with self.subTest(manifest=m), self.assertRaises(ValueError): validate_feature_manifest(m)

    def test_empty_manifest_is_valid_for_all_disabled_structural_preview(self):
        c = config()
        for item in c['tabs'][0]['items']:
            item['enabled'] = False
        result = validate_feature_bindings(c, {'schema_version': 1, 'features': []})
        self.assertEqual(result['enabled_menu_items'], 0)

    def test_manifest_budget_is_enforced(self):
        m = manifest(); m['features'] = [{'id': 'f' + str(i), 'type': 'action'} for i in range(129)]
        with self.assertRaises(ValueError): validate_feature_manifest(m)


if __name__ == '__main__':
    unittest.main()
