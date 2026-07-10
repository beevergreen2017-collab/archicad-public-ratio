#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Platform atomic sidecar publish (P1b).

One place for the atomic, ASCII-safe write of a published result envelope to
``<registry_dir>/published/<case_id>.result.json``. Mechanism only: the
caller owns the envelope's content and schema (e.g. the public-ratio
``pr-result-1`` shape); this module just writes it so a reader never observes
a half-written file.

temp-then-os.replace + ensure_ascii=True (the non-ASCII goes out as \\u
escapes, cp950-safe for the Windows MCP reader). Identical byte output to the
prior inline writer in live_pipeline.publish_result_sidecar.
"""

import json
import os
import tempfile


def publish_sidecar(registry_dir, case_id, envelope):
    """Atomically write ``envelope`` (a JSON-serializable dict) to
    ``<registry_dir>/published/<case_id>.result.json`` and return the path.

    ensure_ascii output, temp file in the same dir then os.replace, so a
    concurrent reader sees either the old file or the new one, never a
    partial write. On any failure the temp file is removed and the error
    re-raised."""
    pub_dir = os.path.join(registry_dir, "published")
    os.makedirs(pub_dir, exist_ok=True)
    path = os.path.join(pub_dir, "%s.result.json" % case_id)
    text = json.dumps(envelope, ensure_ascii=True, indent=2) + "\n"
    fd, tmp = tempfile.mkstemp(dir=pub_dir, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="ascii", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return path
