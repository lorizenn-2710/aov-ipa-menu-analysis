import unittest

from build_menu_demo import make_plist


class OriginalDemoIdentityTests(unittest.TestCase):
    def test_own_demo_prefixes_produce_distinct_side_by_side_apps(self):
        first = make_plist(False, 'MenuV8Func'); second = make_plist(False, 'MenuV8Study')
        self.assertNotEqual(first['CFBundleIdentifier'], second['CFBundleIdentifier'])
        self.assertNotEqual(first['CFBundleExecutable'], second['CFBundleExecutable'])
        self.assertEqual(first['MinimumOSVersion'], '13.0')

    def test_scene_and_legacy_lifecycle_are_explicit(self):
        self.assertNotIn('UIApplicationSceneManifest', make_plist(False))
        scene = make_plist(True)['UIApplicationSceneManifest']
        entries = scene['UISceneConfigurations']['UIWindowSceneSessionRoleApplication']
        self.assertEqual(entries[0]['UISceneDelegateClassName'], 'NMKDemoSceneDelegate')

    def test_invalid_identity_prefix_rejected(self):
        for prefix in ('', '../x', 'a/b', 'bad.name', '9name', 'a' * 49):
            with self.subTest(prefix=prefix), self.assertRaises(ValueError): make_plist(False, prefix)


if __name__ == '__main__':
    unittest.main()
