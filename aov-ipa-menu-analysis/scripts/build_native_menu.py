#!/usr/bin/env python3
"""Compile the original UIKit menu and public-API autoloader into an iOS framework.

Requires an existing compatible clang/Darwin linker and iPhoneOS SDK. Does not
download tools, use signing credentials, modify any IPA or claim device success.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys

import audit_installation as auditor
import inspect_ipa_menu as inspector
from prepare_native_menu import ID, read_config, validate_config
from report_io import publish_json


def require(condition, message):
    if not condition:
        raise ValueError(message)


def hash_path(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def validate_embedded_config(config):
    """The bundled demo adapter has real implementations for these IDs only."""
    validate_config(config)
    expected = {'gridVisible': 'toggle', 'gridOpacity': 'slider', 'gridSpacing': 'slider',
                'theme': 'choice', 'showModuleInfo': 'action', 'noteText': 'text',
                'noteVisible': 'toggle', 'noteTextSize': 'slider', 'noteColor': 'choice',
                'counterIncrement': 'action', 'counterReset': 'action', 'counterVisible': 'toggle'}
    for tab in config['tabs']:
        for item in tab['items']:
            if not item.get('enabled', True):
                continue
            require(item['id'] in expected and item['type'] == expected[item['id']],
                    'Bundled autoloader has no adapter for this item ID/type; provide your own --adapter-source')
            if item['id'] == 'gridOpacity':
                require(item['min'] >= 0.05 and item['max'] <= 0.8,
                        'Bundled grid adapter supports opacity only within 0.05..0.8')
            if item['id'] == 'theme':
                require(len(item['options']) == 3, 'Bundled theme adapter requires three choices: host/light/dark')
            if item['id'] == 'gridSpacing':
                require(item['min'] >= 8 and item['max'] <= 96, 'Grid spacing supports 8..96')
            if item['id'] == 'noteTextSize':
                require(item['min'] >= 12 and item['max'] <= 32, 'Note text size supports 12..32')
            if item['id'] == 'noteColor':
                require(len(item['options']) == 4, 'Note color requires four implemented choices')
            if item['id'] == 'noteText':
                require(item['max_length'] <= 160, 'Bundled note text adapter supports at most 160 UTF16 units')


def validate_feature_manifest(manifest):
    require(isinstance(manifest, dict) and set(manifest) == {'schema_version', 'features'},
            'Feature manifest needs only schema_version and features')
    require(type(manifest['schema_version']) is int and manifest['schema_version'] == 1,
            'Unsupported feature manifest schema')
    require(isinstance(manifest['features'], list) and len(manifest['features']) <= 128,
            'Feature manifest allows at most 128 feature entries')
    features = {}
    for entry in manifest['features']:
        require(isinstance(entry, dict) and set(entry) == {'id', 'type'}, 'Feature entry needs id and type only')
        identifier, kind = entry['id'], entry['type']
        require(isinstance(identifier, str) and ID.fullmatch(identifier), 'Invalid feature identifier')
        require(isinstance(kind, str) and kind in ('toggle', 'slider', 'choice', 'action', 'text'),
                'Invalid feature type')
        require(identifier not in features, 'Duplicate feature identifier')
        features[identifier] = kind
    return features


def validate_feature_bindings(config, manifest):
    summary = validate_config(config)
    features = validate_feature_manifest(manifest)
    for tab in config['tabs']:
        for item in tab['items']:
            if item.get('enabled', True):
                require(features.get(item['id']) == item['type'],
                        'Enabled item has no matching feature manifest ID/type: ' + item['id'])
    return {'declared_features': len(features), 'enabled_menu_items': summary['items'] - summary['disabled_items'],
            'disabled_menu_items': summary['disabled_items'],
            'native_registry_registration_checked_here': False}


def compile_framework(clang, sdk, config_path, output_dir, *, adapter_source=None,
                      features_source=None, features_manifest=None):
    config = read_config(config_path)
    summary = validate_config(config)
    clang = clang.resolve(strict=True)
    sdk = sdk.resolve(strict=True)
    require(os.access(clang, os.X_OK), 'Compiler is not executable')
    require((sdk / 'System/Library/Frameworks/UIKit.framework').is_dir(), 'SDK is missing UIKit')
    require((sdk / 'usr/include/objc/runtime.h').is_file(), 'SDK is missing Objective-C runtime headers')
    assets = Path(__file__).resolve().parents[1] / 'assets/NativeMenuKit'
    bundled_adapter = adapter_source is None
    adapter = assets / 'NMKAutoLoader.m' if bundled_adapter else adapter_source.absolute()
    require(adapter.is_file() and not adapter.is_symlink(), 'Adapter source is missing or symlinked')
    require(not adapter_source or not (features_source or features_manifest),
            '--adapter-source is a full bootstrap override; do not mix it with feature factory flags')
    require((features_source is None) == (features_manifest is None),
            '--features-source and --features-manifest must be supplied together')
    feature_path = None; manifest_path = None; manifest = None; bindings = None
    if bundled_adapter:
        feature_path = assets / 'NMKDemoFeatures.m' if features_source is None else features_source.absolute()
        manifest_path = assets / 'features.example.json' if features_manifest is None else features_manifest.absolute()
        require(feature_path.is_file() and not feature_path.is_symlink(), 'Feature factory source is missing or symlinked')
        manifest = read_config(manifest_path)
        bindings = validate_feature_bindings(config, manifest)
        if features_source is None:
            validate_embedded_config(config)
    names = ('NMKMenuController.h', 'NMKMenuController.m', 'PrivacyInfo.xcprivacy')
    if bundled_adapter:
        names += ('NMKFeatureRegistry.h', 'NMKFeatureRegistry.m')
    require(all((assets / name).is_file() and not (assets / name).is_symlink() for name in names),
            'Original menu/loader source assets are missing or symlinked')
    source_hashes = {name: hash_path(assets / name) for name in names}
    adapter_sha = hash_path(adapter)
    features_sha = hash_path(feature_path) if feature_path else None
    manifest_sha = hash_path(manifest_path) if manifest_path else None
    config_sha = hash_path(config_path)
    require(not output_dir.exists() and not output_dir.is_symlink(), 'Build output directory already exists')
    version = subprocess.run([str(clang), '--version'], capture_output=True, text=True, check=True, timeout=30)
    output_dir.mkdir(parents=True, exist_ok=False)
    framework = output_dir / 'NativeMenuKit.framework'
    framework.mkdir()
    binary = framework / 'NativeMenuKit'
    command = [str(clang), '-target', 'arm64-apple-ios13.0', '-isysroot', str(sdk),
               '-fobjc-arc', '-fblocks', '-O2', '-Wall', '-Wextra',
               '-Werror=return-type', '-Werror=implicit-function-declaration',
               '-dynamiclib',
               '-I', str(assets), str(assets / 'NMKMenuController.m'), str(adapter)]
    if bundled_adapter:
        command += [str(assets / 'NMKFeatureRegistry.m'), str(feature_path)]
    command += [
               '-framework', 'UIKit', '-framework', 'Foundation', '-framework', 'CoreFoundation',
               '-framework', 'CoreGraphics',
               '-Wl,-install_name,@rpath/NativeMenuKit.framework/NativeMenuKit',
               '-Wl,-dead_strip', '-Wl,-undefined,error', '-o', str(binary)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=180)
    log = {'command': command, 'compiler_version': version.stdout.strip(),
           'returncode': result.returncode, 'stdout': result.stdout, 'stderr': result.stderr}
    publish_json(output_dir / 'compiler-log.json', log)
    require(result.returncode == 0, 'Native compilation/linking failed; see compiler-log.json')
    image = binary.read_bytes()
    macho, signatures, rpaths, platforms = auditor.commands(image)
    require(macho.cpu == 0x100000c and macho.subtype == 0 and macho.filetype == 6,
            'Compiler did not produce the expected ARM64 dylib')
    require(platforms and all(p['platform'] == 2 and auditor.version(p['minimum_os']) == (13, 0, 0)
                              for p in platforms), 'Compiler output is not iOS-device minimum 13.0')
    require(not any(e['cryptid'] for e in macho.encryption), 'Unexpected encryption marker in original module')
    plist = {'CFBundleIdentifier': 'org.example.NativeMenuKit', 'CFBundleExecutable': 'NativeMenuKit',
             'CFBundleName': 'NativeMenuKit', 'CFBundlePackageType': 'FMWK',
             'CFBundleShortVersionString': '1.0', 'CFBundleVersion': '1',
             'MinimumOSVersion': '13.0', 'CFBundleSupportedPlatforms': ['iPhoneOS']}
    with (framework / 'Info.plist').open('xb') as stream:
        plistlib.dump(plist, stream, fmt=plistlib.FMT_XML, sort_keys=True)
    publish_json(framework / 'menu.json', config)
    if manifest is not None:
        publish_json(framework / 'features.json', manifest)
    with (assets / 'PrivacyInfo.xcprivacy').open('rb') as reader, (framework / 'PrivacyInfo.xcprivacy').open('xb') as writer:
        shutil.copyfileobj(reader, writer)
    headers = framework / 'Headers'; headers.mkdir()
    with (assets / 'NMKMenuController.h').open('rb') as reader, (headers / 'NMKMenuController.h').open('xb') as writer:
        shutil.copyfileobj(reader, writer)
    if bundled_adapter:
        with (assets / 'NMKFeatureRegistry.h').open('rb') as reader, (headers / 'NMKFeatureRegistry.h').open('xb') as writer:
            shutil.copyfileobj(reader, writer)
    require(config_sha == hash_path(config_path), 'Configuration changed during build')
    require(source_hashes == {name: hash_path(assets / name) for name in names}, 'Menu source changed during build')
    require(adapter_sha == hash_path(adapter), 'Adapter source changed during build')
    if feature_path:
        require(features_sha == hash_path(feature_path) and manifest_sha == hash_path(manifest_path),
                'Feature factory or manifest changed during build')
    records = [{'relative_path': p.relative_to(framework).as_posix(), 'bytes': p.stat().st_size,
                'sha256': hash_path(p)} for p in sorted(framework.rglob('*')) if p.is_file()]
    report = {'schema_version': 1, 'tool': 'original-native-menu-framework-builder',
              'framework_directory': str(framework.resolve()), 'architecture': 'arm64', 'minimum_ios': '13.0',
              'configuration': summary, 'input_config_sha256': config_sha, 'source_sha256': source_hashes,
              'adapter_source': {'path': str(adapter.resolve()), 'sha256': adapter_sha,
                                 'bundled_demo_adapter': bundled_adapter,
                                 'item_contract': 'feature_manifest_and_runtime_registry' if bundled_adapter else 'custom_full_bootstrap_requires_own_behavior_review'},
              'feature_factory': ({'path': str(feature_path.resolve()), 'sha256': features_sha,
                                   'manifest_path': str(manifest_path.resolve()), 'manifest_sha256': manifest_sha,
                                   'contract': bindings, 'bundled_examples': features_source is None} if feature_path else None),
              'compiler_version': version.stdout.strip(), 'compiler_sha256': hash_path(clang),
              'sdk_directory': str(sdk), 'compiler_log': str((output_dir / 'compiler-log.json').resolve()),
              'binary_sha256': hash_path(binary), 'filetype': 'MH_DYLIB', 'platforms': platforms,
              'dependencies': macho.dependencies, 'rpaths': rpaths,
              'code_signature_blob_present': bool(signatures),
              'framework_files': records,
              'completion': {'native_compilation_succeeded': True, 'native_link_succeeded': True,
                             'ipa_modified': False, 'signing_identity_or_device_trust_verified': False,
                             'native_xctest_executed': False, 'ios_runtime_tested': False},
              'behavior': 'Visible configurable UIKit menu with typed source-defined feature handlers and public-API lifecycle notifications.',
              'limits': ['Link/format verification is not iOS execution or code-signing trust.',
                         'The autoloader uses bounded scene/window retries; readiness and input routing still require device tests.',
                         'This framework contains original demo behavior, not recovered game feature implementations.']}
    publish_json(output_dir / 'native-build.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--clang', type=Path, required=True)
    parser.add_argument('--sdk', type=Path, required=True)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--adapter-source', type=Path, help='Custom loader/feature adapter source; defaults to bundled visible demo')
    parser.add_argument('--features-source', type=Path, help='Custom source implementing NMKCreateFeatureRegistry')
    parser.add_argument('--features-manifest', type=Path, help='Declared feature IDs/types for the chosen custom factory')
    args = parser.parse_args()
    try:
        report = compile_framework(args.clang, args.sdk, args.config.absolute(), args.output_dir.absolute(),
                                   adapter_source=args.adapter_source, features_source=args.features_source,
                                   features_manifest=args.features_manifest)
        print(json.dumps({'framework': report['framework_directory'], 'sha256': report['binary_sha256'],
                          'completion': report['completion']}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
        print(json.dumps({'error_type': type(error).__name__, 'message': str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
