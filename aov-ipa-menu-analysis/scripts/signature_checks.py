#!/usr/bin/env python3
"""Bounded code-signature hash diagnostics, not CMS/trust verification or signing."""

import hashlib
import plistlib
import struct
from xml.parsers.expat import ExpatError


class UnsupportedSignature(ValueError):
    pass


def region(data, offset, size):
    if offset < 0 or size < 0 or offset > len(data) or size > len(data) - offset:
        raise UnsupportedSignature('Signature field exceeds bounded input')
    return memoryview(data)[offset:offset + size]


def unpack(fmt, data, offset):
    return struct.unpack(fmt, region(data, offset, struct.calcsize(fmt)))


def blobs(signature):
    magic, length = unpack('>II', signature, 0)
    signature = region(signature, 0, length)
    if magic == 0xfade0c02:
        return {0: signature}
    if magic != 0xfade0cc0:
        raise UnsupportedSignature('Unsupported embedded-signature magic')
    count, = unpack('>I', signature, 8)
    if count > 64:
        raise UnsupportedSignature('Too many signature blobs')
    region(signature, 12, count * 8)
    result, spans = {}, []
    for index in range(count):
        kind, offset = unpack('>II', signature, 12 + index * 8)
        blob_magic, size = unpack('>II', signature, offset)
        if kind in result or offset < 12 + count * 8 or size < 8:
            raise UnsupportedSignature('Ambiguous signature blob index')
        if any(offset < end and start < offset + size for start, end in spans):
            raise UnsupportedSignature('Overlapping signature blobs')
        expected_magic = {0: 0xfade0c02, 2: 0xfade0c01, 5: 0xfade7171, 7: 0xfade7172, 0x10000: 0xfade0b01}.get(kind)
        if expected_magic is not None and blob_magic != expected_magic:
            raise UnsupportedSignature('Signature slot does not contain its expected blob format')
        result[kind] = region(signature, offset, size)
        spans.append((offset, offset + size))
    return result


def hash_function(kind, size):
    algorithms = {1: ('sha1', 20), 2: ('sha256', 32), 3: ('sha256', 20), 4: ('sha384', 48)}
    if kind not in algorithms or algorithms[kind][1] != size:
        raise UnsupportedSignature('Unsupported CodeDirectory hash format')
    algorithm, _ = algorithms[kind]
    return lambda data: hashlib.new(algorithm, data).digest()[:size]


def check_directory(directory, image, signature_offset, embedded, external, encrypted=False):
    magic, length, version, flags, hash_offset, _, special_count, page_count, limit = unpack('>9I', directory, 0)
    if magic != 0xfade0c02 or length != len(directory) or not 0x20000 <= version <= 0x20600:
        raise UnsupportedSignature('Unsupported CodeDirectory version or length')
    hash_size, hash_type, _, exponent = unpack('4B', directory, 36)
    hashing = hash_function(hash_type, hash_size)
    if special_count > 64 or page_count > 262144 or exponent > 20:
        raise UnsupportedSignature('CodeDirectory hash limits exceeded')
    minimum = 44
    for threshold, size in [(0x20100, 48), (0x20200, 52), (0x20300, 64), (0x20400, 88), (0x20500, 96), (0x20600, 108)]:
        if version >= threshold:
            minimum = size
    region(directory, 0, minimum)
    if version >= 0x20100 and unpack('>I', directory, 44)[0]:
        raise UnsupportedSignature('Scatter CodeDirectory requires a separate layout parser')
    if version >= 0x20300:
        limit64, = unpack('>Q', directory, 56)
        if limit64:
            limit = limit64
    if hash_offset - special_count * hash_size < minimum:
        raise UnsupportedSignature('Hash slots overlap CodeDirectory header')
    region(directory, hash_offset - special_count * hash_size, (special_count + page_count) * hash_size)
    if not limit or not page_count or limit > len(image) or limit > signature_offset:
        raise UnsupportedSignature('Signed code limit overlaps or exceeds signature')
    page_size = (1 << exponent) if exponent else max(limit, 1)
    if page_count != (limit + page_size - 1) // page_size:
        raise UnsupportedSignature('Code-page count does not cover declared code limit')
    mismatches = []
    if not encrypted:
        for index in range(page_count):
            start = index * page_size
            actual = hashing(region(image, start, min(page_size, limit - start)))
            expected = bytes(region(directory, hash_offset + index * hash_size, hash_size))
            if actual != expected:
                mismatches.append(index)
    specials = []
    for slot in [1, 2, 3, 5, 7]:
        if slot > special_count:
            continue
        expected = bytes(region(directory, hash_offset - slot * hash_size, hash_size))
        content = external.get(slot) if slot in {1, 3} else embedded.get(slot)
        if not any(expected):
            status = 'not_sealed'
        elif content is None:
            # A present external key with None means the caller checked the
            # bundle and knows this sealed file is missing. An absent key only
            # means external material was not supplied to this API.
            status = 'not_supplied' if slot in {1, 3} and slot not in external else 'missing'
        else:
            status = 'matched' if hashing(content) == expected else 'mismatch'
        specials.append({'slot': slot, 'status': status})
    return {'version': hex(version), 'ad_hoc_flag': bool(flags & 2), 'hash_type': hash_type,
            'page_size': page_size, 'code_limit': limit, 'page_count': page_count,
            'unsigned_pre_signature_bytes': signature_offset - limit,
            'page_hash_status': 'not_verified_encrypted_code' if encrypted else 'mismatch' if mismatches else 'matched',
            'mismatch_count': len(mismatches), 'mismatch_page_indices': mismatches[:32],
            'mismatch_indices_truncated': len(mismatches) > 32, 'special_slots': specials,
            'der_entitlement_blob_present': 7 in embedded,
            'cms_trust_verified': False}


def inspect_signature(image, offset, size, external=None, encrypted=False):
    if size > 32 * 1024**2:
        raise UnsupportedSignature('Signature blob exceeds diagnostic limit')
    embedded = blobs(region(image, offset, size))
    directories = []
    for slot, content in embedded.items():
        if unpack('>I', content, 0)[0] == 0xfade0c02:
            try:
                item = check_directory(content, image, offset, embedded, external or {}, encrypted)
                item['slot'] = slot
            except UnsupportedSignature as error:
                item = {'slot': slot, 'status': 'unsupported', 'reason': str(error)}
            directories.append(item)
    entitlements = None
    entitlement_status = 'xml_absent_der_unparsed' if 7 in embedded else 'absent'
    if 5 in embedded:
        if len(embedded[5]) > 1024**2:
            entitlement_status = 'unsupported_size'
        else:
            try:
                value = plistlib.loads(bytes(embedded[5][8:]))
                if not isinstance(value, dict):
                    raise ValueError('Entitlement plist is not a dictionary')
                entitlements, entitlement_status = value, 'xml_plist_parsed_untrusted'
            except (ValueError, plistlib.InvalidFileException, ExpatError) as error:
                # Only parsing; never display raw entitlement payloads or parser data.
                entitlement_status = 'unreadable_' + type(error).__name__
    result = {'status': 'directories_present' if directories else 'no_supported_code_directory',
              'code_directories': directories, 'cms_blob_present': 0x10000 in embedded,
              'cms_trust_verified': False, 'entitlements_status': entitlement_status,
              'der_entitlement_blob_present': 7 in embedded,
              'scope': 'Page/special-slot hash diagnostics only; not cryptographic signer or installation acceptance verification.'}
    return result, entitlements
