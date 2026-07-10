#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for the platform registry-path resolver (P1a).

Mechanism-only: resolution order, dir derivation, loud failure. No registry
file is opened (that is case_registry_loader's job, tested separately).
"""

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]   # _platform
sys.path.insert(0, str(ROOT / "src"))

import registry_paths  # noqa: E402


class ResolveRegistryTests(unittest.TestCase):
    def test_explicit_path_wins_and_derives_dir(self):
        rel = os.path.join("foo", "bar.json")
        p = registry_paths.resolve_registry(rel)
        self.assertEqual(p.registry_file, os.path.abspath(rel))
        self.assertEqual(p.registry_dir, os.path.dirname(p.registry_file))

    def test_explicit_beats_env(self):
        old = os.environ.get("KUMA_CASE_REGISTRY")
        os.environ["KUMA_CASE_REGISTRY"] = os.path.join("envdir", "env.json")
        try:
            p = registry_paths.resolve_registry(
                os.path.join("cli", "cli.json"))
            self.assertEqual(p.registry_file,
                             os.path.abspath(os.path.join("cli", "cli.json")))
        finally:
            if old is None:
                os.environ.pop("KUMA_CASE_REGISTRY", None)
            else:
                os.environ["KUMA_CASE_REGISTRY"] = old

    def test_env_fallback_when_no_explicit(self):
        old = os.environ.get("KUMA_CASE_REGISTRY")
        os.environ["KUMA_CASE_REGISTRY"] = os.path.join("envdir", "reg.json")
        try:
            p = registry_paths.resolve_registry(None)
            self.assertEqual(p.registry_file,
                             os.path.abspath(os.path.join("envdir",
                                                          "reg.json")))
        finally:
            if old is None:
                os.environ.pop("KUMA_CASE_REGISTRY", None)
            else:
                os.environ["KUMA_CASE_REGISTRY"] = old

    def test_neither_raises_ascii(self):
        old = os.environ.get("KUMA_CASE_REGISTRY")
        os.environ.pop("KUMA_CASE_REGISTRY", None)
        try:
            with self.assertRaises(registry_paths.RegistryPathError) as cm:
                registry_paths.resolve_registry(None)
            self.assertTrue(str(cm.exception).isascii())
        finally:
            if old is not None:
                os.environ["KUMA_CASE_REGISTRY"] = old


if __name__ == "__main__":
    unittest.main()
