import copy
import unittest
from pathlib import Path
from unittest import mock

import review_case as cases


def discovery(supported=False):
    return {'tool': 'ipa-variant-discovery', 'schema_version': 1,
            'source': {'sha256': 'a' * 64, 'known_profile': 'primary_original' if supported else None},
            'archive': {'crc': 'passed'}, 'candidate_members': ['Payload/Test.app/F'],
            'compatibility': {'primary_rebuilder_supported_input': supported},
            'components': [{'slices': [{'status': 'parsed', 'objc_metadata': {'selected_classes': [], 'unresolved_class_count': 0}}]}]}


def audit(errors=False):
    return {'tool': 'ipa-installation-auditor', 'schema_version': 1,
            'source': {'sha256': 'a' * 64}, 'findings':
            [{'code': 'code_page_hash_mismatch', 'member': 'Payload/Test.app/F', 'severity': 'error'}] if errors else []}


class CaseReviewTests(unittest.TestCase):
    def test_research_report_is_not_an_ipa_or_runtime_result(self):
        r = cases.evaluate(discovery(), None, 'research')
        self.assertEqual(r['verdict'], 'static_research_report_with_explicit_limits')
        self.assertFalse(r['actions']['ipa_modified'])
        self.assertFalse(r['completion']['ipa_created_by_this_tool'])
        rows = {row['requirement']: row['status'] for row in r['acceptance_matrix']}
        self.assertEqual(rows['installation_static_audit'], 'not_applicable')
        self.assertEqual(rows['game_login_current_device'], 'unverified')

    def test_zero_static_errors_do_not_prove_installation_cause_or_trust(self):
        r = cases.evaluate(discovery(), audit(), 'diagnose')
        self.assertEqual(r['verdict'], 'no_proven_installation_cause_in_checked_scope')
        row = next(v for v in r['acceptance_matrix'] if v['requirement'] == 'cms_certificate_and_device_trust')
        self.assertEqual(row['status'], 'unverified')

    def test_detected_static_issue_is_not_a_device_root_cause_claim(self):
        r = cases.evaluate(discovery(), audit(True), 'diagnose')
        self.assertEqual(r['verdict'], 'static_issues_identified_device_cause_not_proven')
        self.assertEqual(r['issue_register'][0]['code'], 'code_page_hash_mismatch')
        self.assertFalse(r['completion']['current_device_behavior_verified'])

    def test_unknown_source_cannot_inherit_primary_eligibility(self):
        r = cases.evaluate(discovery(), audit(), 'prepare_rebuild')
        self.assertFalse(r['input_eligibility']['exact_primary_rebuild_input_verified'])

    def test_known_input_eligibility_does_not_authorize_or_start_mutation(self):
        r = cases.evaluate(discovery(True), audit(), 'prepare_rebuild')
        self.assertTrue(r['input_eligibility']['exact_primary_rebuild_input_verified'])
        self.assertTrue(r['input_eligibility']['current_request_and_authorization_still_required'])
        self.assertFalse(r['actions']['authorization_inferred_from_historical_files'])
        self.assertFalse(r['actions']['mutation_step_automatically_started'])
        self.assertFalse(r['completion']['whole_rebuild_and_runtime_goal_complete'])

    def test_wrong_explicit_identity_pin_blocks_preparation(self):
        r = cases.evaluate(discovery(True), audit(), 'prepare_rebuild', expected_source_sha256='b' * 64)
        self.assertEqual(r['verdict'], 'intended_source_mismatch_stop_before_modification')
        self.assertFalse(r['input_eligibility']['exact_primary_rebuild_input_verified'])

    def test_cross_source_reports_cannot_be_combined(self):
        other = audit();other['source']['sha256'] = 'b' * 64
        with self.assertRaisesRegex(ValueError, 'different source hashes'):
            cases.evaluate(discovery(), other, 'diagnose')

    def test_same_archive_reports_for_different_apps_cannot_be_combined(self):
        d = discovery();d['source']['app_root'] = 'Payload/First.app'
        other = audit();other['app'] = {'root': 'Payload/Second.app'}
        with self.assertRaisesRegex(ValueError, 'different selected app roots'):
            cases.evaluate(d, other, 'diagnose')

    def test_historical_runtime_flags_do_not_change_current_acceptance(self):
        d = discovery();d['user_reported_app_usable'] = True;d['all_regression_tests_passed'] = True
        r = cases.evaluate(d, audit(), 'prepare_rebuild')
        self.assertFalse(r['completion']['current_device_behavior_verified'])
        self.assertTrue(all(row['status'] == 'unverified' for row in r['acceptance_matrix']
                            if row['scope'] == 'requires_current_device_evidence'))

    def test_unsupported_slice_preserved_as_partial_coverage(self):
        d = discovery();d['components'][0]['slices'].append({'status': 'unsupported'})
        d['candidate_members'] = []
        r = cases.evaluate(d, None, 'research')
        rows = {row['requirement']: row['status'] for row in r['acceptance_matrix']}
        self.assertEqual(rows['binary_and_metadata_coverage'], 'partially_verified')
        self.assertEqual(rows['menu_candidate_discovery'], 'unverified')

    def test_research_mode_never_runs_installation_or_rebuild(self):
        with mock.patch.object(cases.validate_package, 'verify', return_value={'valid': True}), \
             mock.patch.object(cases.variants, 'scan', return_value=discovery()), \
             mock.patch.object(cases.installation_auditor, 'audit') as inspected, \
             mock.patch.object(cases.inspector, 'file_hash', return_value='a' * 64):
            r = cases.review(Path('/not-read-by-fixture.ipa'), 'research')
        inspected.assert_not_called()
        self.assertFalse(r['actions']['ipa_modified'])

    def test_input_changed_during_stages_rejected(self):
        with mock.patch.object(cases.validate_package, 'verify', return_value={'valid': True}), \
             mock.patch.object(cases.variants, 'scan', return_value=discovery()), \
             mock.patch.object(cases.inspector, 'file_hash', return_value='b' * 64):
            with self.assertRaisesRegex(ValueError, 'Input changed'):
                cases.review(Path('/fixture.ipa'), 'research')

    def test_bad_package_prevents_analysis(self):
        with mock.patch.object(cases.validate_package, 'verify', return_value={'valid': False}), \
             mock.patch.object(cases.variants, 'scan') as inspected:
            with self.assertRaisesRegex(ValueError, 'package inventory'):
                cases.review(Path('/fixture.ipa'), 'research')
        inspected.assert_not_called()

    def test_required_audit_missing_is_not_silently_ignored(self):
        with self.assertRaises(ValueError):
            cases.evaluate(discovery(), None, 'diagnose')

    def test_invalid_mode_and_identity_pin(self):
        for mode in ('rebuild_now', '', 'skill_update'):
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                cases.evaluate(discovery(), None, mode)
        for value in ('wrong', 4):
            with self.subTest(pin=value), self.assertRaises(ValueError):
                cases.evaluate(discovery(), None, 'research', expected_source_sha256=value)


if __name__ == '__main__':
    unittest.main()
