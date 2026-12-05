#!/usr/bin/env python3
"""Publish a new complete JSON report without replacing any existing entry."""

import contextlib
import json
import os
import tempfile
from pathlib import Path


def publish_json(path, document):
    """Stage, flush and link exclusively; no final JSON on write/encode failure.

    Requires hard-link support in the destination filesystem. Cleanup failure
    may leave an owned .partial file, never an overwritten destination. This is
    one report publication, not a transaction covering any other artifacts.
    """
    path = Path(path)
    parent = path.parent.resolve(strict=True)
    destination = parent / path.name
    if destination.exists() or destination.is_symlink():
        raise FileExistsError('Report destination already exists')
    descriptor, name = tempfile.mkstemp(prefix='.' + path.name + '-', suffix='.partial', dir=parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            json.dump(document, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        # link() fails if another writer created the destination in the meantime.
        os.link(temporary, destination)
    finally:
        with contextlib.suppress(OSError):
            temporary.unlink()
