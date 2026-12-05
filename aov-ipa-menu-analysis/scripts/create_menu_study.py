#!/usr/bin/env python3
"""Build an evidence-labelled original-menu UI study, not recovered gameplay.

Only catalog labels/topology with the matching component SHA are reused. Game
controls are disabled, unknown ranges/providers stay unknown, and every preview
default or inferred widget type is recorded separately from observed evidence.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace
import zipfile
import zlib

import inspect_ipa_menu as inspector
from prepare_native_menu import read_config, validate_config
from report_io import publish_json


def require(condition, message):
    if not condition:
        raise ValueError(message)


def make_study(catalog):
    require(isinstance(catalog, dict) and isinstance(catalog.get('source_binary_sha256'), str) and
            re.fullmatch('[0-9a-f]{64}', catalog['source_binary_sha256']),
            'Catalog needs its exact source binary SHA-256')
    require(isinstance(catalog.get('page_cfg'), dict), 'Missing page CFG catalog')
    pages = catalog['page_cfg'].get('pages')
    bindings = catalog.get('control_bindings')
    require(isinstance(pages, list) and 1 <= len(pages) <= 8 and isinstance(bindings, list), 'Missing page/binding catalog')
    tabs, records, skipped = [], [], []
    titles = [p.get('title') for p in pages if isinstance(p, dict)]
    require(len(titles) == len(pages) and all(isinstance(v, str) for v in titles) and len(set(titles)) == len(titles),
            'Page titles must be distinct strings')
    for index, title in enumerate(titles):
        tab = {'id': 'page' + str(index), 'title': title, 'items': []}
        for number, binding in enumerate(bindings):
            if not isinstance(binding, dict):
                raise ValueError('Invalid control binding')
            candidates = binding.get('page_candidates')
            if candidates != [title]:
                continue
            label = binding.get('label')
            require(isinstance(label, str) and label.strip(), 'Binding label missing')
            key, kind = binding.get('setting_key'), binding.get('control_kind')
            item = {'id': 'reference' + str(number), 'title': label, 'type': 'action',
                    'enabled': False, 'disabled_reason': 'UI study only: original game handler not reconstructed.'}
            origin = 'disabled_action_placeholder_for_unresolved_widget_or_provider'
            if kind == 'toggle_or_action' and isinstance(key, str):
                item.update(type='toggle', default=False)
                origin = 'toggle_inferred_from_row_factory; could_be_action; false_is_preview_default'
            if kind == 'slider' and key == 'CameraHeight':
                item.update(type='slider', min=0, max=5, default=0)
                origin = 'range_0_5_from_independent_code_review; zero_is_preview_default'
            tab['items'].append(item)
            records.append({'preview_id': item['id'], 'label': label, 'page': title,
                            'original_setting_key': key, 'original_control_kind': kind,
                            'factory_selector': binding.get('factory_selector'),
                            'call_unslid_vm_address': binding.get('call_address'),
                            'evidence': binding.get('evidence'), 'preview_widget_origin': origin,
                            'original_runtime_value': None, 'original_feature_implemented': False})
        if not tab['items']:
            tab['items'].append({'id': 'unresolvedPage' + str(index), 'title': 'Dynamic page content not reconstructed',
                                'type': 'action', 'enabled': False,
                                'disabled_reason': 'Runtime provider/catalog unresolved; no invented entries.'})
        # One genuine action documents the build; it is clearly new, not an
        # original game operation and does not write any game preference key.
        if index == 0:
            tab['items'].append({'id': 'showModuleInfo', 'title': 'About this UI study', 'type': 'action'})
        tabs.append(tab)
    for number, binding in enumerate(bindings):
        if binding.get('page_candidates') not in [[title] for title in titles]:
            skipped.append({'binding_index': number, 'reason': 'Page ownership is missing or ambiguous'})
    config = {'schema_version': 1, 'namespace': 'org.example.NativeMenuOriginalUIStudyV8',
              'title': 'Original menu · UI study',
              'appearance': {'style': 'primary-study', 'font_size': 14, 'bubble_size': 48}, 'tabs': tabs}
    summary = validate_config(config)
    return config, {'catalog_source_binary_sha256': catalog['source_binary_sha256'], 'configuration': summary,
                    'bindings': records, 'skipped': skipped,
                    'semantics': 'Independent UI reconstruction from catalog evidence. Original gameplay controls disabled.',
                    'pixel_identity_verified': False, 'original_source_recovered': False,
                    'standalone_original_feature_module_created': False,
                    'limits': ['Some original row factories do not yet distinguish toggle from action.',
                               'Preview defaults are not measured original settings.',
                               'Only independently reviewed CameraHeight bounds are used; unknown sliders become disabled placeholders.',
                               'Fonts, images, dynamic providers and exact visual output need further reference/device comparison.']}


def create(ipa, member, catalog_path, output, *, copy_component=False):
    require(not output.exists() and not output.is_symlink(), 'Output directory already exists')
    require(catalog_path.is_file() and not catalog_path.is_symlink() and catalog_path.stat().st_size <= 16 * 1024**2,
            'Catalog is missing, symlinked or exceeds 16 MiB')
    catalog = json.loads(catalog_path.read_text(encoding='utf-8'))
    config, study = make_study(catalog)
    image, source = inspector.load_input(SimpleNamespace(ipa=ipa, binary=None, member=member))
    binary_sha = hashlib.sha256(image).hexdigest()
    require(binary_sha == catalog['source_binary_sha256'], 'Catalog does not describe this component hash')
    require(inspector.file_hash(ipa) == source['source_sha256'], 'Source IPA changed during inspection')
    output.mkdir(parents=True, exist_ok=False)
    publish_json(output / 'menu.json', config)
    default_manifest = Path(__file__).resolve().parents[1] / 'assets/NativeMenuKit/features.example.json'
    publish_json(output / 'features.json', read_config(default_manifest))
    if copy_component:
        with (output / 'source-component.bin').open('xb') as stream:
            stream.write(image)
        study['unchanged_component_copy'] = {'file': 'source-component.bin', 'bytes': len(image), 'sha256': binary_sha,
                                           'contains_original_auth_and_other_code': True,
                                           'not_an_independent_menu_library': True}
    require(inspector.file_hash(ipa) == source['source_sha256'], 'Source IPA changed during study publication')
    study.update(source=source, catalog_sha256=hashlib.sha256(catalog_path.read_bytes()).hexdigest(),
                 component_sha256=binary_sha, source_ipa_modified=False)
    publish_json(output / 'menu-study.json', study)
    return study


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ipa', type=Path, required=True)
    parser.add_argument('--member', required=True)
    parser.add_argument('--catalog', type=Path, default=Path(__file__).resolve().parents[1] / 'references/menu-catalog.json')
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--copy-component', action='store_true', help='Copy exact whole source component for local analysis, including its non-menu code')
    args = parser.parse_args()
    try:
        study = create(args.ipa.resolve(strict=True), args.member, args.catalog.absolute(), args.output_dir.absolute(),
                       copy_component=args.copy_component)
        print(json.dumps({'directory': str(args.output_dir.absolute()), 'configuration': study['configuration'],
                          'original_game_features_implemented': False, 'pixel_identity_verified': False}))
        return 0
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, zipfile.BadZipFile, zlib.error) as error:
        print(json.dumps({'error_type': type(error).__name__, 'message': str(error)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
