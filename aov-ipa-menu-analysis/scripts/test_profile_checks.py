import json
import plistlib
import unittest
from datetime import datetime, timezone

from profile_checks import decode_profile, summarize_profile


def tlv(tag, value):
    length = len(value)
    encoded = bytes([length]) if length < 128 else bytes([0x80 | ((length.bit_length() + 7) // 8)]) + length.to_bytes((length.bit_length() + 7) // 8, "big")
    return bytes([tag]) + encoded + value


def cms(payload, content_oid=bytes.fromhex("2a864886f70d010701")):
    encap = tlv(0x30, tlv(0x06, content_oid) + tlv(0xA0, tlv(0x04, payload)))
    signed = tlv(0x30, tlv(2, b"\x01") + tlv(0x31, b"") + encap + tlv(0x31, b""))
    return tlv(0x30, tlv(6, bytes.fromhex("2a864886f70d010702")) + tlv(0xA0, signed))


class ProfileChecksTest(unittest.TestCase):
    def profile(self):
        return {
            "Name": "PRIVATE_PROFILE_NAME", "UUID": "PRIVATE_UUID",
            "ExpirationDate": datetime(2027, 1, 1),
            "ProvisionedDevices": ["PRIVATE_UDID_1", "PRIVATE_UDID_2"],
            "DeveloperCertificates": [b"PRIVATE_CERTIFICATE"],
            "Entitlements": {
                "application-identifier": "PRIVATE_TEAM.com.example.*",
                "com.apple.developer.team-identifier": "PRIVATE_TEAM",
                "keychain-access-groups": ["PRIVATE_TEAM.*"],
                "get-task-allow": False,
            },
        }

    def test_cms_and_plain_source(self):
        for fmt in (plistlib.FMT_XML, plistlib.FMT_BINARY):
            payload = plistlib.dumps(self.profile(), fmt=fmt)
            decoded = decode_profile(cms(payload))
            self.assertEqual(decoded["Name"], "PRIVATE_PROFILE_NAME")
            summary = summarize_profile(decoded, "com.example.app", None)
            self.assertEqual(summary["source"], "cms_signed_data_unverified")
            self.assertFalse(summary["cms_signature_verified"])
            self.assertEqual(summarize_profile(decode_profile(payload), "com.example.app", None)["source"], "plain_plist_untrusted")

    def test_malformed_der_rejected_without_searching(self):
        payload = plistlib.dumps(self.profile())
        good = cms(payload)
        bad = [b"", good[:-1], good + b"\x00", b"\x30\x80" + good + b"\x00\x00",
               b"\x30\x81\x00", b"\x30\x84\xff\xff\xff\xff",
               cms(payload, b"wrong"), b"junk" + payload,
               tlv(0x30, tlv(4, payload)), cms(b"not a plist")]
        nested = b"\x04\x00"
        for _ in range(35):
            nested = tlv(0x30, nested)
        bad.append(nested)
        for data in bad:
            with self.subTest(length=len(data)):
                with self.assertRaises(ValueError):
                    decode_profile(data)

    def test_expiry_boundaries_and_timezone(self):
        profile = self.profile()
        for now, expected in ((datetime(2026, 1, 1), False),
                              (datetime(2027, 1, 1, tzinfo=timezone.utc), True)):
            summary = summarize_profile(profile, "com.example.app", None, now)
            self.assertEqual(summary["expired"], expected)
            self.assertEqual(summary["expiry"], "2027-01-01T00:00:00Z")
        profile.pop("ExpirationDate")
        self.assertEqual(summarize_profile(profile, "x", None)["status"], "missing_expiration")
        profile["ExpirationDate"] = "PRIVATE_INVALID_DATE"
        self.assertEqual(summarize_profile(profile, "x", None)["status"], "invalid_expiration")

    def test_redaction_and_counts(self):
        profile = self.profile()
        profile["ProvisionsAllDevices"] = True
        summary = summarize_profile(profile, "com.example.app", profile["Entitlements"])
        rendered = json.dumps(summary)
        for secret in ("PRIVATE_TEAM", "PRIVATE_UDID", "PRIVATE_CERTIFICATE", "PRIVATE_UUID", "PRIVATE_PROFILE_NAME"):
            self.assertNotIn(secret, rendered)
        self.assertEqual(summary["device_count"], 2)
        self.assertEqual(summary["certificate_count"], 1)
        self.assertTrue(summary["has_all_devices"])
        self.assertEqual(summary["installation_eligibility"], "not_determined")

    def test_wildcard_is_only_trailing_profile_star(self):
        profile = self.profile()
        for pattern, bundle, result in (("TEAM.com.example.*", "com.example.app", True),
                                        ("TEAM.com.example.*", "org.other.app", False),
                                        ("TEAM.com.*.app", "com.example.app", None),
                                        ("TEAM.com.example.a?", "com.example.ab", False),
                                        ("TEAM.com.example.[ab]", "com.example.a", False)):
            profile["Entitlements"]["application-identifier"] = pattern
            self.assertIs(summarize_profile(profile, bundle, None)["app_identifier_matches_bundle"], result)

    def test_entitlement_mismatch_and_missing(self):
        profile = self.profile()
        signed = {
            "application-identifier": "PRIVATE_TEAM.com.example.app",
            "com.apple.developer.team-identifier": "OTHER_PRIVATE_TEAM",
            "keychain-access-groups": ["OTHER_PRIVATE_TEAM.group"],
            "get-task-allow": True,
        }
        checks = summarize_profile(profile, "com.example.app", signed)["entitlement_checks"]
        self.assertEqual(checks["application-identifier"]["status"], "match")
        for key in ("com.apple.developer.team-identifier", "keychain-access-groups", "get-task-allow"):
            self.assertEqual(checks[key]["status"], "mismatch")
        signed["application-identifier"] = "PRIVATE_TEAM.com.example.*"
        self.assertFalse(summarize_profile(profile, "com.example.app", signed)["entitlement_checks"]["application-identifier"]["matches"])
        checks = summarize_profile(profile, "com.example.app", {})["entitlement_checks"]
        self.assertEqual(checks["get-task-allow"]["status"], "missing_signed_entitlement")
        self.assertEqual(summarize_profile(profile, "x", None)["entitlement_checks"], {})

    def test_signed_app_identifier_must_name_the_actual_bundle(self):
        profile = self.profile()
        for identifier, expected in (("PRIVATE_TEAM.com.example.app", True),
                                      ("PRIVATE_TEAM.com.example.other", False),
                                      ("PRIVATE_TEAM.com.example.*", False),
                                      (None, None)):
            signed = {} if identifier is None else {"application-identifier": identifier}
            summary = summarize_profile(profile, "com.example.app", signed)
            self.assertTrue(summary["app_identifier_matches_bundle"])
            self.assertIs(summary["signed_app_identifier_matches_bundle"], expected)
        wrong_app = summarize_profile(profile, "com.example.app",
                                      {"application-identifier": "PRIVATE_TEAM.com.example.other"})
        self.assertTrue(wrong_app["entitlement_checks"]["application-identifier"]["matches"])
        self.assertFalse(wrong_app["signed_app_identifier_matches_bundle"])
        self.assertNotIn("PRIVATE_TEAM", json.dumps(wrong_app))


if __name__ == "__main__":
    unittest.main()
