#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Platform registry-path resolver (P1a).

One place to turn "where is the case registry?" into concrete paths, so the
panel and the live diagnostic scripts stop each hand-rolling
``dirname(abspath(--registry))``. Mechanism only: it resolves and validates
a path, it does NOT open or parse the registry (that stays with
case_registry_loader, the public-ratio hard gate).

Resolution order (first wins):
  1. explicit_path - the caller's value (repo entry points pass CLI
     ``--registry`` here, so they always take this branch; the derived
     registry_dir is byte-identical to the old inline
     ``dirname(abspath(reg_path))``).
  2. env KUMA_CASE_REGISTRY - fallback only when the caller passes None.
  3. neither -> RegistryPathError (ASCII message), never a guessed path.

registry_dir is always ``dirname(abspath(registry_file))``.

NOTE (deferred, out of P1 scope): the MCP server reads the SAME env var
KUMA_CASE_REGISTRY as the published-sidecar *directory*
(archicad-mcp/server/server.py:570); this resolver's env fallback treats it
as a registry *file* path. Repo entry points never hit the env branch, so
the two contracts never collide today. Harmonizing the env-var meaning is
left to a later pass and intentionally NOT decided here.
"""

import os
from dataclasses import dataclass


class RegistryPathError(Exception):
    """No registry path could be resolved - a loud, ASCII-only failure."""


@dataclass
class RegistryPaths:
    registry_file: str
    registry_dir: str


def resolve_registry(explicit_path=None):
    """Resolve a case-registry location to RegistryPaths(registry_file,
    registry_dir). See the module docstring for the resolution order."""
    path = explicit_path
    if not path:
        path = os.environ.get("KUMA_CASE_REGISTRY") or None
    if not path:
        raise RegistryPathError(
            "no registry path: pass --registry or set KUMA_CASE_REGISTRY")
    registry_file = os.path.abspath(path)
    registry_dir = os.path.dirname(registry_file)
    return RegistryPaths(registry_file, registry_dir)
