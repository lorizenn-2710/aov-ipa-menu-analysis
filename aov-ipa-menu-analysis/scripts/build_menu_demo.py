#!/usr/bin/env python3
"""Build two original unsigned iOS hosts to test NativeMenuKit's actual linkage.

Needs an existing clang/Darwin linker, iPhoneOS SDK and built dynamic framework.
Does not modify another IPA, sign, install, collect credentials or run iOS code.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import zipfile

from report_io import publish_json


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def inspect_macho(data):
    require(len(data) >= 32 and data[:4] == bytes.fromhex('cffaedfe'), 'Expected thin little-endian Mach-O 64')
    _, cpu, subtype, filetype, count, command_bytes, flags, _ = struct.unpack_from('<8I', data)
    require(count <= 4096 and 32 + command_bytes <= len(data), 'Invalid Mach-O command bounds')
    result = {'cpu': cpu, 'subtype': subtype, 'filetype': filetype, 'flags': flags,
              'dependencies': [], 'rpaths': [], 'build_versions': [], 'code_signatures': []}
    position = 32
    for _ in range(count):
        command, size = struct.unpack_from('<II', data, position)
        require(size >= 8 and position + size <= 32 + command_bytes, 'Invalid load command')
        if command in (0xc, 0x80000018, 0x8000001f, 0x20, 0x80000023, 0xd):
            name_offset, = struct.unpack_from('<I', data, position + 8)
            require(24 <= name_offset < size, 'Invalid library name offset')
            name = data[position + name_offset:position + size].split(b'\0', 1)[0].decode('utf-8')
            if command == 0xd:
                result['install_name'] = name
            else:
                result['dependencies'].append(name)
        elif command == 0x8000001c:
            name_offset, = struct.unpack_from('<I', data, position + 8)
            require(12 <= name_offset < size, 'Invalid rpath offset')
            result['rpaths'].append(data[position + name_offset:position + size].split(b'\0', 1)[0].decode())
        elif command == 0x32:
            platform, minimum, sdk, _ = struct.unpack_from('<4I', data, position + 8)
            result['build_versions'].append({'platform': platform,
                                            'minimum': [minimum >> 16, minimum >> 8 & 255, minimum & 255],
                                            'sdk': [sdk >> 16, sdk >> 8 & 255, sdk & 255]})
        elif command == 0x1d:
            result['code_signatures'].append(list(struct.unpack_from('<II', data, position + 8)))
        elif command == 2:
            result['symbol_table'] = list(struct.unpack_from('<4I', data, position + 8))
        position += size
    require(position == 32 + command_bytes, 'Mismatched load command byte count')
    result['undefined_symbols'] = []
    if 'symbol_table' in result:
        offset, number, string_offset, string_size = result['symbol_table']
        require(offset + number * 16 <= len(data) and string_offset + string_size <= len(data), 'Invalid symbol table')
        for i in range(number):
            name_index, kind, _, desc, _ = struct.unpack_from('<IBBHQ', data, offset + i * 16)
            require(name_index < string_size, 'Invalid symbol name offset')
            if kind & 0xe == 0 and kind & 1:
                name = data[string_offset + name_index:string_offset + string_size].split(b'\0', 1)[0].decode('utf-8')
                ordinal = desc >> 8 & 255
                result['undefined_symbols'].append({'name': name, 'ordinal': ordinal,
                    'provider': result['dependencies'][ordinal - 1] if 1 <= ordinal <= len(result['dependencies']) else None})
    return result


def framework_inventory(framework):
    require(framework.name == 'NativeMenuKit.framework' and framework.is_dir() and not framework.is_symlink(),
            'Expected a real NativeMenuKit.framework directory')
    require(not any(p.is_symlink() for p in framework.rglob('*')), 'Framework symlinks are not accepted')
    files = sorted(p for p in framework.rglob('*') if p.is_file())
    require(files and len(files) <= 128 and sum(p.stat().st_size for p in files) <= 16 * 1024**2,
            'Framework exceeds the demo build limits')
    for name in ('NativeMenuKit', 'Info.plist', 'menu.json', 'Headers/NMKMenuController.h'):
        require((framework / name).is_file(), 'Required framework material missing: ' + name)
    image = inspect_macho((framework / 'NativeMenuKit').read_bytes())
    require(image['cpu'] == 0x100000c and image['filetype'] == 6 and
            image.get('install_name') == '@rpath/NativeMenuKit.framework/NativeMenuKit', 'Incompatible framework binary')
    require(image['build_versions'] and all(v['platform'] == 2 and v['minimum'] == [13, 0, 0]
                                           for v in image['build_versions']),
            'Demo framework must target iOS device minimum 13.0')
    return {p.relative_to(framework).as_posix(): {'bytes': p.stat().st_size, 'sha256': digest(p)} for p in files}


def make_plist(scene, app_prefix='NativeMenuDemo'):
    require(isinstance(app_prefix, str) and re.fullmatch(r'[A-Za-z][A-Za-z0-9]{0,47}', app_prefix),
            'App prefix must be 1..48 ASCII letters/digits beginning with a letter')
    name = app_prefix + ('Scene' if scene else 'Legacy')
    result = {'CFBundleIdentifier': 'org.example.' + name, 'CFBundleExecutable': name,
              'CFBundleName': name, 'CFBundleDisplayName': app_prefix + (' Scene' if scene else ' Legacy'),
              'CFBundlePackageType': 'APPL', 'CFBundleShortVersionString': '1.0', 'CFBundleVersion': '1',
              'MinimumOSVersion': '13.0', 'CFBundleSupportedPlatforms': ['iPhoneOS'],
              'LSRequiresIPhoneOS': True, 'UIDeviceFamily': [1, 2], 'UIRequiredDeviceCapabilities': ['arm64'],
              'UIRequiresFullScreen': True,
              'UISupportedInterfaceOrientations': ['UIInterfaceOrientationPortrait',
                  'UIInterfaceOrientationLandscapeLeft', 'UIInterfaceOrientationLandscapeRight'],
              'UILaunchScreen': {}}
    if scene:
        result['UIApplicationSceneManifest'] = {'UIApplicationSupportsMultipleScenes': False,
            'UISceneConfigurations': {'UIWindowSceneSessionRoleApplication': [
                {'UISceneConfigurationName': 'NativeMenuDemoScene', 'UISceneDelegateClassName': 'NMKDemoSceneDelegate'}]}}
    return result


def build(clang, sdk, framework, output, *, app_prefix='NativeMenuDemo'):
    make_plist(False, app_prefix)  # Validate before creating any output.
    clang = clang.resolve(strict=True); sdk = sdk.resolve(strict=True)
    require(not framework.is_symlink(), 'Framework path must not be a symlink')
    framework = framework.resolve(strict=True)
    require(os.access(clang, os.X_OK), 'Compiler is not executable')
    require((sdk / 'System/Library/Frameworks/UIKit.framework').is_dir(), 'SDK is missing UIKit')
    inventory = framework_inventory(framework)
    source = Path(__file__).resolve().parents[1] / 'assets/NativeMenuKit/NMKDemoApp.m'
    require(source.is_file() and not source.is_symlink(), 'Original demo source is missing or symlinked')
    source_hash = digest(source)
    require(not output.exists() and not output.is_symlink(), 'Output directory already exists')
    version = subprocess.run([str(clang), '--version'], capture_output=True, text=True, timeout=30, check=True)
    require(not output.is_relative_to(framework), 'Output must not be inside the input framework')
    output.mkdir(parents=True, exist_ok=False)
    logs = []; results = []
    for scene in (False, True):
        variant = 'scene' if scene else 'legacy'; info = make_plist(scene, app_prefix); name = info['CFBundleExecutable']
        stage = output / variant; app = stage / 'Payload' / (name + '.app'); app.mkdir(parents=True)
        binary = app / name
        command = [str(clang), '-target', 'arm64-apple-ios13.0', '-isysroot', str(sdk),
                   '-fobjc-arc', '-fblocks', '-O2', '-Wall', '-Wextra', '-Werror=return-type',
                   '-Werror=implicit-function-declaration', '-DNMK_DEMO_SCENE=' + str(int(scene)),
                   str(source), '-F', str(framework.parent), '-framework', 'NativeMenuKit',
                   '-framework', 'UIKit', '-framework', 'Foundation',
                   '-Wl,-rpath,@executable_path/Frameworks', '-Wl,-undefined,error', '-o', str(binary)]
        compiled = subprocess.run(command, capture_output=True, text=True, timeout=180)
        log = {'variant': variant, 'command': command, 'returncode': compiled.returncode,
               'stdout': compiled.stdout, 'stderr': compiled.stderr}
        logs.append(log); publish_json(output / (variant + '-compiler-log.json'), log)
        require(compiled.returncode == 0, variant + ' demo compilation/linking failed; see compiler log')
        image = inspect_macho(binary.read_bytes())
        dependency = '@rpath/NativeMenuKit.framework/NativeMenuKit'
        require(image['cpu'] == 0x100000c and image['filetype'] == 2, 'Demo is not an ARM64 executable')
        require(image['build_versions'] and all(v['platform'] == 2 and v['minimum'] == [13, 0, 0]
                                               for v in image['build_versions']), 'Demo deployment platform mismatch')
        require(dependency in image['dependencies'] and '@executable_path/Frameworks' in image['rpaths'],
                'Demo lacks the actual framework dependency/rpath')
        require(any(s['name'] == '_OBJC_CLASS_$_NMKMenuController' and s['provider'] == dependency
                    for s in image['undefined_symbols']), 'Demo does not link the public menu controller class')
        require(not image['code_signatures'], 'Unexpected demo signature; toolchain output differs from expected unsigned build')
        (app / 'Info.plist').write_bytes(plistlib.dumps(info, sort_keys=True))
        (app / 'Frameworks').mkdir()
        copied = app / 'Frameworks' / framework.name
        shutil.copytree(framework, copied)
        require(framework_inventory(framework) == inventory, 'Source framework changed during the build')
        require(framework_inventory(copied) == inventory, 'Copied framework does not match source bytes')
        partial = output / (name + '.ipa.partial'); ipa = output / (name + '.ipa')
        with zipfile.ZipFile(partial, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for p in sorted(stage.rglob('*')):
                if p.is_file(): archive.write(p, p.relative_to(stage).as_posix())
        with zipfile.ZipFile(partial) as archive:
            names = archive.namelist()
            require(archive.testzip() is None and len(names) == len(set(names)), 'Demo archive integrity failure')
            archive_prefix = 'Payload/' + name + '.app/'
            require(archive.read(archive_prefix + name) == binary.read_bytes(), 'Archived executable mismatch')
            require(plistlib.loads(archive.read(archive_prefix + 'Info.plist')) == info, 'Archived plist mismatch')
            for rel, record in inventory.items():
                raw = archive.read(archive_prefix + 'Frameworks/NativeMenuKit.framework/' + rel)
                require(len(raw) == record['bytes'] and hashlib.sha256(raw).hexdigest() == record['sha256'],
                        'Archived framework differs from verified build: ' + rel)
        partial.rename(ipa)
        results.append({'variant': variant, 'ipa': str(ipa.resolve()), 'bytes': ipa.stat().st_size,
                        'sha256': digest(ipa), 'bundle_identifier': info['CFBundleIdentifier'],
                        'scene_manifest_present': 'UIApplicationSceneManifest' in info,
                        'archive_entries': len(names), 'archive_crc': 'passed', 'native_link': image,
                        'exact_framework_embedded': True, 'unsigned': True})
    require(digest(source) == source_hash and framework_inventory(framework) == inventory,
            'Source material changed during verification')
    report = {'schema_version': 1, 'tool': 'native-menu-demo-builder', 'app_prefix': app_prefix,
              'source': {'path': str(source), 'sha256': source_hash},
              'compiler_version': version.stdout.strip(), 'framework': {'path': str(framework), 'inventory': inventory},
              'variants': results, 'native_compile_and_link_passed': True,
              'public_class_reference_link_verified': True, 'signing_performed': False,
              'ios_execution_performed': False, 'bubble_visibility_verified': False,
              'purpose': 'Original test apps isolate module linkage/lifecycle from another app runtime.'}
    publish_json(output / 'demo-verification.json', report)
    publish_json(output / 'COMPLETE.json', {'report': 'demo-verification.json', 'variants': [r['ipa'] for r in results]})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--clang', type=Path, required=True)
    parser.add_argument('--sdk', type=Path, required=True)
    parser.add_argument('--framework-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--app-prefix', default='NativeMenuDemo', help='Own demo app name/ID prefix; use distinct names to install studies side by side')
    args = parser.parse_args()
    try:
        report = build(args.clang, args.sdk, args.framework_dir, args.output_dir.absolute(), app_prefix=args.app_prefix)
        print(json.dumps({'report': str(args.output_dir.absolute() / 'demo-verification.json'),
                          'variants': [{'variant': v['variant'], 'ipa': v['ipa'], 'sha256': v['sha256']}
                                       for v in report['variants']], 'ios_execution_performed': False}))
        return 0
    except (OSError, ValueError, KeyError, TypeError, struct.error, subprocess.SubprocessError, zipfile.BadZipFile) as error:
        print(json.dumps({'error_type': type(error).__name__, 'message': str(error)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
