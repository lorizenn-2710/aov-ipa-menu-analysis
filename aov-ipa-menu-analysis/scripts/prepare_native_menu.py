#!/usr/bin/env python3
"""Validate a custom menu and prepare original UIKit sources; never modify an IPA.

An optional target IPA is inspected to document integration prerequisites.
Compilation, linking, signing and device execution remain separate host build steps.
"""

import argparse
import hashlib
import json
import math
import re
import shutil
import struct
import sys
import zipfile
import zlib
from pathlib import Path

import analyze_variants as variants
import audit_installation as auditor
import inspect_ipa_menu as inspector
from report_io import publish_json
import validate_package


MAX_CONFIG = 1024 * 1024
ID = re.compile(r'[A-Za-z][A-Za-z0-9_.-]{0,63}\Z')
NAMESPACE = re.compile(r'[A-Za-z][A-Za-z0-9_.-]{2,127}\Z')
ASSET_NAMES = ('NMKMenuController.h', 'NMKMenuController.m',
               'HostExample.m', 'PrivacyInfo.xcprivacy')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'Duplicate JSON object key')
        result[key] = value
    return result


def read_config(path):
    require(not path.is_symlink(), 'Configuration must be a regular non-symlink file')
    require(path.stat().st_size <= MAX_CONFIG, 'Configuration exceeds 1 MiB')
    with path.open('rb') as stream:
        raw = stream.read(MAX_CONFIG + 1)
    require(len(raw) <= MAX_CONFIG, 'Configuration exceeds 1 MiB')
    def invalid_constant(_):
        raise ValueError('Non-finite JSON number')
    value = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_pairs,
                       parse_constant=invalid_constant)
    stack = [(value, 1)]
    while stack:
        item, depth = stack.pop()
        require(depth <= 32, 'Configuration exceeds nesting limit')
        if isinstance(item, dict):
            stack.extend((child, depth + 1) for child in item.values())
        elif isinstance(item, list):
            stack.extend((child, depth + 1) for child in item)
    return value


def _keys(value, required, optional, scope):
    require(isinstance(value, dict), scope + ' must be an object')
    require(set(required) <= value.keys(), scope + ' is missing required fields')
    require(value.keys() <= set(required) | set(optional), scope + ' has unknown fields')


def _title(value):
    require(isinstance(value, str) and bool(value.strip()) and len(value.encode('utf-16-le')) // 2 <= 100,
            'Titles/options must be nonempty strings of at most 100 characters')


def _number(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _utf16_length(value):
    return len(value.encode('utf-16-le')) // 2


def _single_line(value):
    return isinstance(value, str) and all(not (ord(c) < 32 or 127 <= ord(c) <= 159 or c in '\u2028\u2029')
                                         for c in value)


def validate_appearance(appearance):
    ranges = {'panel_width': (260, 600), 'panel_height': (240, 800),
              'font_size': (12, 24), 'bubble_size': (40, 80)}
    _keys(appearance, (), ('style', 'accent_color', *ranges), 'Appearance')
    if 'style' in appearance:
        require(appearance['style'] in ('system', 'compact-dark', 'primary-study'), 'Unknown appearance style')
    if appearance.get('style') == 'primary-study':
        require(not ({'panel_width', 'panel_height'} & appearance.keys()),
                'primary-study uses recovered responsive panel dimensions, not explicit width/height')
    if 'accent_color' in appearance:
        value = appearance['accent_color']
        require(isinstance(value, str) and re.fullmatch(r'#[0-9A-Fa-f]{6}', value),
                'Accent color must be #RRGGBB')
    for key, (lo, hi) in ranges.items():
        if key in appearance:
            require(_number(appearance[key]) and lo <= appearance[key] <= hi,
                    'Appearance ' + key + ' is outside its supported range')


def validate_config(config):
    """Strict schema shared with NativeMenuKit. Returns structural counts only."""
    _keys(config, ('schema_version', 'namespace', 'title', 'tabs'), ('appearance',), 'Menu')
    require(type(config['schema_version']) is int and config['schema_version'] == 1,
            'Unsupported schema_version')
    namespace = config['namespace']
    require(isinstance(namespace, str) and NAMESPACE.fullmatch(namespace) and '.' in namespace,
            'Invalid preference namespace')
    _title(config['title'])
    if 'appearance' in config:
        validate_appearance(config['appearance'])
    tabs = config['tabs']
    require(isinstance(tabs, list) and 1 <= len(tabs) <= 8, 'Menu needs 1..8 tabs')
    tab_ids, item_ids = set(), set()
    counts = {kind: 0 for kind in ('toggle', 'slider', 'choice', 'action', 'text')}
    disabled = 0
    for tab in tabs:
        _keys(tab, ('id', 'title', 'items'), (), 'Tab')
        identifier = tab['id']
        require(isinstance(identifier, str) and ID.fullmatch(identifier), 'Invalid tab ID')
        require(identifier not in tab_ids, 'Duplicate tab ID')
        tab_ids.add(identifier)
        _title(tab['title'])
        require(isinstance(tab['items'], list) and 1 <= len(tab['items']) <= 40,
                'Each tab needs 1..40 items')
        for item in tab['items']:
            require(isinstance(item, dict), 'Item must be an object')
            kind = item.get('type')
            require(isinstance(kind, str) and kind in counts, 'Unknown item type')
            additional = {'toggle': ('default',), 'slider': ('min', 'max', 'default'),
                          'choice': ('options', 'default'), 'action': (),
                          'text': ('default', 'max_length')}[kind]
            _keys(item, ('id', 'title', 'type', *additional), ('enabled', 'disabled_reason'), 'Item')
            identifier = item['id']
            require(isinstance(identifier, str) and ID.fullmatch(identifier), 'Invalid item ID')
            require(identifier not in item_ids, 'Duplicate item ID across menu')
            item_ids.add(identifier)
            require(len(item_ids) <= 128, 'Menu exceeds 128 items')
            _title(item['title'])
            require(type(item.get('enabled', True)) is bool, 'Item enabled must be a boolean')
            if not item.get('enabled', True):
                disabled += 1
            if 'disabled_reason' in item:
                reason = item['disabled_reason']
                require(item.get('enabled') is False and isinstance(reason, str) and
                        bool(reason.strip()) and _utf16_length(reason) <= 160,
                        'disabled_reason needs a disabled item and a nonblank string <=160 UTF16 units')
            if kind == 'toggle':
                require(type(item['default']) is bool, 'Toggle default must be a boolean')
            elif kind == 'slider':
                require(all(_number(item[key]) for key in ('min', 'max', 'default')),
                        'Slider values must be finite numbers, not booleans')
                require(item['min'] < item['max'] and item['min'] <= item['default'] <= item['max'],
                        'Invalid slider range/default')
                # UISlider stores float values, even though JSON/Foundation numbers use doubles.
                require(all(abs(item[key]) <= 3.4028234663852886e38 for key in ('min', 'max', 'default')),
                        'Slider values exceed UISlider float range')
                floats = {key: struct.unpack('f', struct.pack('f', item[key]))[0]
                          for key in ('min', 'max', 'default')}
                require(floats['min'] < floats['max'], 'Slider range collapses at float32 precision')
            elif kind == 'choice':
                options = item['options']
                require(isinstance(options, list) and 2 <= len(options) <= 256,
                        'Choice needs 2..256 options')
                for option in options:
                    _title(option)
                require(len(set(options)) == len(options), 'Duplicate choice option')
                require(type(item['default']) is int and 0 <= item['default'] < len(options),
                        'Choice default must be a valid integer index')
            elif kind == 'text':
                require(type(item['max_length']) is int and 1 <= item['max_length'] <= 256,
                        'Text max_length must be an integer in 1..256')
                require(_single_line(item['default']) and _utf16_length(item['default']) <= item['max_length'],
                        'Text default exceeds max_length or contains a control/line separator')
            counts[kind] += 1
    encoded = (json.dumps(config, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode('utf-8')
    require(len(encoded) <= MAX_CONFIG, 'Published configuration exceeds the native 1 MiB limit')
    return {'schema_version': 1, 'tabs': len(tabs), 'items': len(item_ids),
            'disabled_items': disabled, 'control_types': counts}


def assess_target(path, manifest, app_root=None):
    discovery = variants.scan(path, manifest, app_root)
    audit = auditor.audit(path, app_root)
    sha = discovery['source']['sha256']
    require(sha == audit['source']['sha256'] and sha == inspector.file_hash(path),
            'Target IPA changed during inspection')
    require(discovery['source']['app_root'] == audit['app']['root'], 'Target app-root mismatch')
    slices = [s for c in discovery['components'] for s in c.get('slices', [])]
    parsed = [s for s in slices if s.get('status') == 'parsed']
    return {
        'source': discovery['source'], 'app': audit['app'],
        'component_count': len(discovery['components']),
        'architectures_observed': sorted({s['architecture'] for s in parsed}),
        'unsupported_slice_count': sum(s.get('status') != 'parsed' for s in slices),
        'active_encryption_marker_observed': any(e.get('cryptid') for s in parsed for e in s.get('encryption_commands', [])),
        'menu_metadata_candidates': discovery['candidate_members'],
        'installation_summary': audit['summary'],
        'static_findings': audit['findings'],
        'integration_status': 'requires_host_build_integration_and_device_verification',
        'menu_kit_minimum_ios': '13.0',
        'deployment_target_assessment': ('host_deployment_target_below_kit_minimum_needs_source_build_decision'
            if auditor.version(audit['app'].get('minimum_os')) and auditor.version(audit['app']['minimum_os']) < (13, 0, 0)
            else 'declared_minimum_not_below_kit_or_unknown_not_runtime_proof'),
        'host_source_availability': 'not_assessed', 'host_feature_adapter': 'not_implemented_for_target',
        'binary_load_or_link_change_performed': False, 'target_ipa_modified': False,
        'installability_or_runtime_proven': False,
        'limits': ['Archive metadata cannot supply missing host source, feature implementations or signing identities.',
                   'Matching UIKit/CPU metadata does not prove a compatible UI lifecycle or feature adapter.',
                   'Encryption markers are reported, never removed or bypassed.'],
    }


def prepare(config, destination, *, target=None, skill_root=None):
    summary = validate_config(config)
    root = skill_root or Path(__file__).resolve().parents[1]
    require(validate_package.verify(root)['valid'], 'Skill package inventory/hash validation failed')
    assets = root / 'assets/NativeMenuKit'
    sources = [assets / name for name in ASSET_NAMES]
    require(all(p.is_file() and not p.is_symlink() for p in sources), 'Menu source assets are missing or symlinked')
    require(not destination.exists() and not destination.is_symlink(), 'Output directory already exists')
    # mkdir is exclusive. A failed preparation retains an incomplete owned directory;
    # the completed manifest is published last and is the only completion marker.
    destination.mkdir(parents=True, exist_ok=False)
    records = []
    for source in sources:
        output = destination / source.name
        with source.open('rb') as reader, output.open('xb') as writer:
            shutil.copyfileobj(reader, writer)
        records.append({'file': source.name, 'bytes': output.stat().st_size,
                        'sha256': inspector.file_hash(output)})
    publish_json(destination / 'menu.json', config)
    records.append({'file': 'menu.json', 'bytes': (destination / 'menu.json').stat().st_size,
                    'sha256': inspector.file_hash(destination / 'menu.json')})
    result = {'schema_version': 1, 'tool': 'native-menu-source-preparer',
              'configuration': summary, 'generated_files': records,
              'target_assessment': target,
              'completion': {'original_source_prepared': True, 'ios_compile_verified': False,
                             'ipa_modified': False, 'ios_runtime_verified': False,
                             'host_feature_implementation_included': False},
              'next_steps': ['Integrate NMKMenuController.h/.m and menu.json in the host app source target with ARC and UIKit (iOS 13+).',
                             'Adapt HostExample.m to the actual host scene/controller and implement the callback using host-owned APIs.',
                             'Review/merge the privacy manifest, build/archive/sign with Xcode, then test lifecycle, controls and feature effects on device.'],
              'limits': ['This is original menu source, not recovered game source or an automatically injected IPA.',
                         'HostExample.m is an integration example, not a replacement app delegate or scene delegate.',
                         'Default/restored values are exposed by currentValues; the host explicitly decides when to apply them.']}
    publish_json(destination / 'menu-preparation.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--check-only', action='store_true')
    group.add_argument('--output-dir', type=Path)
    parser.add_argument('--target-ipa', type=Path)
    parser.add_argument('--app-root')
    args = parser.parse_args()
    try:
        require(not args.app_root or args.target_ipa, '--app-root needs --target-ipa')
        require(not args.check_only or not args.target_ipa, 'Target assessment needs --output-dir')
        config = read_config(args.config.absolute())
        summary = validate_config(config)
        if args.check_only:
            print(json.dumps({'valid': True, **summary}))
            return 0
        destination = args.output_dir.absolute()
        require(not destination.exists() and not destination.is_symlink(), 'Output directory already exists')
        root = Path(__file__).resolve().parents[1]
        target = None
        if args.target_ipa:
            require(validate_package.verify(root)['valid'], 'Skill package inventory/hash validation failed')
            manifest = json.loads((root / 'references/evidence-manifest.json').read_text())
            target = assess_target(args.target_ipa.resolve(strict=True), manifest, args.app_root)
        result = prepare(config, destination, target=target)
        print(json.dumps({'directory': str(destination), 'configuration': summary,
                          'completion': result['completion']}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, RecursionError,
            struct.error, zipfile.BadZipFile, zlib.error) as error:
        print(json.dumps({'error_type': type(error).__name__, 'message': str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
