#!/usr/bin/env python3
"""Reproduce the authorized historical startup variant for one exact IPA.

Python standard library only. Never modifies the input or signs/uploads output.
The output directory must not already exist. Historical evidence is retained.
"""

import argparse
import copy
import hashlib
import json
import struct
import zipfile
from pathlib import Path, PurePosixPath


SOURCE_SHA256 = "66c727379a5f44e9f437ec57e35fcc53b6c2d6d0964da491c22fe2f033a2d9ac"
BINARY_SHA256 = "d318cade6e4aaf80444d94de0e28648a656631aa04d92a84433dfd42c5a96ca2"
RESULT_BINARY_SHA256 = "e135d0750e83442a0c4248935c24dfa78a7d94c2741399c7ab30406e5538c851"
MEMBER = "Payload/kgvn.app/Frameworks/AWSCognito.framework/AWSCognito"
PATCH_VA = 0x2523038
TARGET_VA = 0x252303C
BEFORE = bytes.fromhex("af599417")
AFTER = bytes.fromhex("01000014")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256_path(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def member_hash(archive, info):
    with archive.open(info) as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def map_vm(binary, address, length):
    require(binary[:4] == bytes.fromhex("cffaedfe"), "Expected thin little-endian Mach-O 64")
    require(struct.unpack_from("<I", binary, 4)[0] == 0x100000C, "Expected arm64")
    count, command_bytes = struct.unpack_from("<II", binary, 16)
    require(count <= 4096 and 32 + command_bytes <= len(binary), "Invalid load commands")
    position = 32
    matches = []
    for _ in range(count):
        command, size = struct.unpack_from("<II", binary, position)
        require(size >= 8 and position + size <= 32 + command_bytes, "Invalid command boundary")
        if command == 0x19:
            require(size >= 72, "Truncated segment")
            name, va, vsize, offset, file_size = struct.unpack_from("<16s4Q", binary, position + 8)
            if va <= address and address + length <= va + file_size:
                result = offset + address - va
                require(result + length <= len(binary), "Region exceeds file")
                matches.append((result, name.rstrip(b"\0").decode("ascii")))
        position += size
    require(position == 32 + command_bytes, "Load-command length mismatch")
    require(len(matches) == 1, "VM address must map to one file-backed segment")
    return matches[0]


def branch_target(raw, address):
    word = int.from_bytes(raw, "little")
    require(word & 0xFC000000 == 0x14000000, "Expected B, not BL")
    immediate = word & 0x3FFFFFF
    if immediate & 0x2000000:
        immediate -= 0x4000000
    return address + immediate * 4


def build(source, destination):
    require(not destination.exists(), "Output directory exists; choose a new directory")
    require(sha256_path(source) == SOURCE_SHA256, "IPA SHA-256 does not match the supported primary source")
    with zipfile.ZipFile(source) as original:
        infos = original.infolist()
        names = [info.filename for info in infos]
        require(len(names) == len(set(names)), "Duplicate ZIP member paths")
        require(len(infos) == 606, "Unexpected archive entry count")
        require(sum(i.file_size for i in infos) <= 2 * 1024**3, "Archive exceeds size limit")
        for info in infos:
            path = PurePosixPath(info.filename)
            require(not path.is_absolute() and ".." not in path.parts, "Unsafe ZIP member path")
            require(not info.flag_bits & 1, "Encrypted ZIP member unsupported")
            require(info.file_size <= 512 * 1024**2, "Member exceeds size limit")
        require(original.testzip() is None, "Source ZIP CRC failure")
        binary = original.read(MEMBER)
        require(hashlib.sha256(binary).hexdigest() == BINARY_SHA256, "Unexpected original binary hash")
        offset, segment = map_vm(binary, PATCH_VA, 4)
        target_offset, _ = map_vm(binary, TARGET_VA, 4)
        require(binary[offset:offset + 4] == BEFORE, "Original instruction mismatch")
        require(branch_target(BEFORE, PATCH_VA) == 0xA396F4, "Original branch target mismatch")
        require(branch_target(AFTER, PATCH_VA) == TARGET_VA, "Replacement branch target mismatch")
        require(binary[offset - 4:offset] == bytes.fromhex("fd7bc1a8"), "Caller stack restoration mismatch")
        require(binary[target_offset:target_offset + 4] == bytes.fromhex("f44fbea9"), "Continuation entry mismatch")
        modified = binary[:offset] + AFTER + binary[offset + 4:]
        require(hashlib.sha256(modified).hexdigest() == RESULT_BINARY_SHA256, "Historical test binary mismatch")
        differing = [i for i, (a, b) in enumerate(zip(binary, modified)) if a != b]
        require(differing and all(offset <= i < offset + 4 for i in differing), "Unexpected binary byte difference")

        destination.mkdir(parents=True, exist_ok=False)
        partial = destination / "Aov-primary-startup-resign-required.ipa.partial"
        output = destination / "Aov-primary-startup-resign-required.ipa"
        print("Writing separate IPA...", flush=True)
        with zipfile.ZipFile(partial, "x", allowZip64=True) as rebuilt:
            rebuilt.comment = original.comment
            for info in infos:
                new_info = copy.copy(info)
                if info.filename == MEMBER:
                    rebuilt.writestr(new_info, modified)
                else:
                    with original.open(info) as reader, rebuilt.open(new_info, "w") as writer:
                        while block := reader.read(1024 * 1024):
                            writer.write(block)

        print("Verifying all archive members...", flush=True)
        comparisons = []
        with zipfile.ZipFile(partial) as rebuilt:
            require(rebuilt.testzip() is None, "Output ZIP CRC failure")
            require(rebuilt.namelist() == names, "ZIP member names/order changed")
            require(rebuilt.comment == original.comment, "ZIP comment changed")
            for before_info, after_info in zip(infos, rebuilt.infolist()):
                old_hash = member_hash(original, before_info)
                new_hash = member_hash(rebuilt, after_info)
                changed = old_hash != new_hash
                require(changed == (before_info.filename == MEMBER), "Unexpected member content change")
                require(before_info.file_size == after_info.file_size, "Member length changed")
                for attribute in ("date_time", "compress_type", "external_attr", "internal_attr", "comment", "extra"):
                    require(getattr(before_info, attribute) == getattr(after_info, attribute), "Member metadata changed: " + attribute)
                comparisons.append({"member": before_info.filename, "bytes": before_info.file_size,
                                    "original_sha256": old_hash, "output_sha256": new_hash,
                                    "content_changed": changed})
        require(sha256_path(source) == SOURCE_SHA256, "Original IPA changed during build")

    report = {
        "source": {"path": str(source), "sha256": SOURCE_SHA256, "unchanged_after_build": True},
        "output": {"path": str(output), "bytes": partial.stat().st_size, "sha256": sha256_path(partial)},
        "binary_original_sha256": BINARY_SHA256,
        "binary_output_sha256": RESULT_BINARY_SHA256,
        "matches_historical_test_binary": True,
        "matches_historical_test_ipa": sha256_path(partial) == "b0387a7a942e9c970aeb7717c65fc7eaf252d02fdbdce3cbb0fded7ac08bf6bb",
        "changes": [{"member": MEMBER, "architecture": "arm64", "segment": segment,
                     "unslid_vm_address": hex(PATCH_VA), "file_offset": hex(offset),
                     "before_hex": BEFORE.hex(), "after_hex": AFTER.hex(), "instruction_bytes": 4,
                     "differing_byte_count": len(differing),
                     "before_instruction": "b #0xa396f4", "after_instruction": "b #0x252303c",
                     "reason": "Enter existing main-queue startup continuation instead of the paid API entry; retain preceding setup."}],
        "validation": {"source_zip_crc": "passed", "output_zip_crc": "passed", "entry_count": len(infos),
                       "changed_members": [MEMBER], "other_members_content_unchanged": True,
                       "source_hash_after_build": "matched", "ios_runtime_tested": False,
                       "codesign_valid_after_modification": False, "resigning_required": True},
        "limitations": ["Archive compressed bytes may differ after repacking; member contents were compared using SHA-256.",
                        "Historical binary hash match does not prove iOS runtime behavior or identity of the whole historical IPA.",
                        "Existing signature blobs are retained but invalidated by the changed binary; resign the framework and enclosing app.",
                        "UI readiness, shared runtime state, menu features, game login and network behavior require device tests."],
        "member_comparisons": comparisons,
    }
    report_path = destination / "patch-verification.json"
    report_partial = destination / "patch-verification.json.partial"
    with report_partial.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    # Both files have been fully written and closed before either final name
    # appears. These two renames are separate operations, not a transaction:
    # if the second fails, the final IPA and the complete partial report remain.
    partial.rename(output)
    report_partial.rename(report_path)
    print(json.dumps({"ipa": str(output), "sha256": report["output"]["sha256"], "report": str(report_path)}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ipa", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        build(args.ipa.resolve(strict=True), args.output_dir.resolve())
    except (ValueError, OSError, zipfile.BadZipFile, RuntimeError, struct.error) as error:
        parser.exit(1, "Build stopped: " + str(error) + "\n")


if __name__ == "__main__":
    main()
