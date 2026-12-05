"""Read-only, redacted provisioning-profile diagnostics using only stdlib.

CMS extraction checks structure, not signatures, certificates or trust. Nothing
here establishes that an IPA will install. Plain plists are accepted for tests
and explicitly identified as untrusted input.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import plistlib

_MAX_BYTES = 16 * 1024 * 1024
_MAX_NODES = 100_000
_SOURCE_KEY = "__profile_checks_source"
_SIGNED_DATA_OID = bytes.fromhex("2a864886f70d010702")
_DATA_OID = bytes.fromhex("2a864886f70d010701")


@dataclass
class _Node:
    tag: int
    start: int
    end: int
    children: list["_Node"]


def _der_tree(data: bytes) -> _Node:
    count = 0

    def read(pos: int, limit: int, depth: int) -> tuple[_Node, int]:
        nonlocal count
        count += 1
        if depth > 32 or count > _MAX_NODES or pos + 2 > limit:
            raise ValueError("Malformed or excessive DER structure")
        tag = data[pos]
        pos += 1
        if tag == 0 or tag & 31 == 31:
            raise ValueError("Unsupported DER tag")
        length = data[pos]
        pos += 1
        if length & 128:
            size = length & 127
            if size == 0 or size > 4 or pos + size > limit:
                raise ValueError("Unsupported or malformed DER length")
            if data[pos] == 0:
                raise ValueError("Nonminimal DER length")
            length = int.from_bytes(data[pos:pos + size], "big")
            pos += size
            if length < 128:
                raise ValueError("Nonminimal DER length")
        end = pos + length
        if end > limit:
            raise ValueError("Truncated DER content")
        children = []
        if tag & 32:
            child_pos = pos
            while child_pos < end:
                child, child_pos = read(child_pos, end, depth + 1)
                children.append(child)
        return _Node(tag, pos, end, children), end

    root, end = read(0, len(data), 0)
    if end != len(data):
        raise ValueError("Trailing DER content")
    return root


def decode_profile(data: bytes) -> dict:
    """Extract a plist from CMS SignedData without verifying CMS trust.

    Only attached, primitive OCTET STRING id-data payloads are supported. BER
    indefinite lengths, detached payloads and arbitrary byte searching are not.
    The returned dict includes a reserved source marker for summarize_profile.
    """
    if not isinstance(data, bytes) or not data or len(data) > _MAX_BYTES:
        raise ValueError("Invalid or excessive profile input")
    stripped = data.lstrip()
    if data.startswith(b"bplist00") or stripped.startswith((b"<?xml", b"<plist")):
        payload = data
        source = "plain_plist_untrusted"
    else:
        root = _der_tree(data)
        if root.tag != 0x30 or len(root.children) != 2:
            raise ValueError("Unsupported CMS ContentInfo")
        oid, explicit = root.children
        if (oid.tag != 0x06 or data[oid.start:oid.end] != _SIGNED_DATA_OID
                or explicit.tag != 0xA0 or len(explicit.children) != 1):
            raise ValueError("Unsupported CMS content type")
        signed = explicit.children[0]
        fields = signed.children
        if (signed.tag != 0x30 or len(fields) < 4 or fields[0].tag != 0x02
                or fields[1].tag != 0x31 or fields[2].tag != 0x30
                or fields[-1].tag != 0x31):
            raise ValueError("Unsupported CMS SignedData")
        version = data[fields[0].start:fields[0].end]
        if version not in (b"\x01", b"\x03", b"\x04", b"\x05"):
            raise ValueError("Unsupported CMS version")
        optional_tags = [field.tag for field in fields[3:-1]]
        if optional_tags not in ([], [0xA0], [0xA1], [0xA0, 0xA1]):
            raise ValueError("Unsupported CMS optional fields")
        encap = fields[2].children
        if (len(encap) != 2 or encap[0].tag != 0x06
                or data[encap[0].start:encap[0].end] != _DATA_OID
                or encap[1].tag != 0xA0 or len(encap[1].children) != 1
                or encap[1].children[0].tag != 0x04):
            raise ValueError("Unsupported CMS encapsulated content")
        octets = encap[1].children[0]
        payload = data[octets.start:octets.end]
        source = "cms_signed_data_unverified"
    try:
        profile = plistlib.loads(payload)
    except Exception as exc:
        raise ValueError("Invalid provisioning-profile plist") from None
    if not isinstance(profile, dict) or _SOURCE_KEY in profile:
        raise ValueError("Unsupported provisioning-profile dictionary")
    profile[_SOURCE_KEY] = source
    return profile


def _allows(pattern: object, value: object) -> bool | None:
    if not isinstance(pattern, str) or not isinstance(value, str):
        return None
    if "*" not in pattern:
        return pattern == value
    if pattern.count("*") != 1 or not pattern.endswith("*"):
        return None
    # The signed value must be concrete; never interpret it as a pattern.
    return "*" not in value and value.startswith(pattern[:-1])


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _identifier_matches_bundle(identifier: object, bundle_id: str,
                               allow_wildcard: bool = False) -> bool | None:
    if not isinstance(identifier, str) or "." not in identifier or not bundle_id:
        return None
    _, suffix = identifier.split(".", 1)
    if allow_wildcard:
        return _allows(suffix, bundle_id)
    # A signed application identifier names one app, even when its profile
    # allows several apps. Profile membership alone does not check this.
    return "*" not in identifier and suffix == bundle_id


def summarize_profile(profile: dict, bundle_id: str,
                      signed_entitlements: dict | None,
                      now: datetime | None = None) -> dict:
    """Return only counts, booleans and fixed diagnostic labels, never IDs.

    The caller supplies signed entitlements; their signature authenticity is
    not established here. Expiration and entitlement consistency do not imply
    installation eligibility or profile/device/certificate trust.
    """
    if not isinstance(profile, dict):
        raise ValueError("Profile must be a dictionary")
    if signed_entitlements is not None and not isinstance(signed_entitlements, dict):
        raise ValueError("Signed entitlements must be a dictionary or None")
    if not isinstance(bundle_id, str):
        raise ValueError("Bundle identifier must be a string")
    expiry = profile.get("ExpirationDate")
    expiry_iso = None
    expired = None
    if isinstance(expiry, datetime):
        expiry = _utc(expiry)
        expiry_iso = expiry.isoformat().replace("+00:00", "Z")
        expired = expiry <= _utc(now or datetime.now(timezone.utc))
        status = "expired" if expired else "not_expired"
    else:
        status = "missing_expiration" if expiry is None else "invalid_expiration"
    entitlements = profile.get("Entitlements")
    entitlements = entitlements if isinstance(entitlements, dict) else {}
    app_id = entitlements.get("application-identifier")
    app_match = _identifier_matches_bundle(app_id, bundle_id, allow_wildcard=True)
    signed_app_match = _identifier_matches_bundle(
        signed_entitlements.get("application-identifier") if signed_entitlements is not None else None,
        bundle_id)
    devices = profile.get("ProvisionedDevices", [])
    certs = profile.get("DeveloperCertificates", [])
    checks = {}
    keys = ("application-identifier", "com.apple.developer.team-identifier",
            "keychain-access-groups", "get-task-allow")
    if signed_entitlements is not None:
        for key in keys:
            if key not in entitlements and key not in signed_entitlements:
                continue
            matches = None
            if key not in entitlements:
                result = "missing_profile_entitlement"
            elif key not in signed_entitlements:
                result = "missing_signed_entitlement"
            else:
                permitted, actual = entitlements[key], signed_entitlements[key]
                if key == "application-identifier":
                    matches = _allows(permitted, actual)
                elif key == "keychain-access-groups":
                    if (isinstance(permitted, list) and isinstance(actual, list)
                            and all(isinstance(x, str) for x in permitted + actual)):
                        comparisons = [[_allows(p, a) for p in permitted] for a in actual]
                        if any(None in row and True not in row for row in comparisons):
                            matches = None
                        else:
                            matches = all(True in row for row in comparisons)
                elif key == "get-task-allow":
                    if type(permitted) is bool and type(actual) is bool:
                        # A profile permitting debugging also permits a release signature.
                        matches = permitted or not actual
                elif isinstance(permitted, str) and isinstance(actual, str):
                    matches = permitted == actual
                result = "match" if matches is True else "mismatch" if matches is False else "unsupported_value"
            checks[key] = {"status": result, "matches": matches}
    source = profile.get(_SOURCE_KEY)
    if source not in ("cms_signed_data_unverified", "plain_plist_untrusted"):
        source = "unverified_dictionary"
    return {
        "status": status,
        "expiry": expiry_iso,
        "expired": expired,
        "device_count": len(devices) if isinstance(devices, list) else None,
        "has_all_devices": profile.get("ProvisionsAllDevices") is True,
        "certificate_count": len(certs) if isinstance(certs, list) else None,
        "app_identifier_matches_bundle": app_match,
        "signed_app_identifier_matches_bundle": signed_app_match,
        "entitlement_checks": checks,
        "source": source,
        "cms_signature_verified": False,
        "payload_trust_verified": False,
        "installation_eligibility": "not_determined",
    }
