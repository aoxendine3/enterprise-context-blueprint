#!/usr/bin/env python3
"""Acceptance test for core/ops/scripts/dart_recovery_demo.py."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core" / "ops" / "scripts"))

import dart_recovery_demo as drd  # noqa: E402


class DartRecoveryDemoTests(unittest.TestCase):
    def test_end_to_end_dart_recovery_demo(self) -> None:
        res = drd.run_demo()
        self.assertEqual(res["stage_2_lifo_recalled_seqs"], sorted(res["stage_2_recorded_seqs"], reverse=True))
        self.assertTrue(res["stage_3_wal_sidecar_present_before_rollback"])
        self.assertEqual(res["stage_3_pre_restore_handoff_verdict"], "HANDOFF_REJECTED")
        self.assertFalse(res["stage_4_wal_sidecar_present_after_rollback"])
        self.assertTrue(res["stage_4_sqlite_tables_restored_exact"])
        self.assertEqual(res["stage_5_post_restore_handoff_verdict"], "HANDOFF_VALID")
        self.assertEqual(len(res["stage_5_achieved_levels"]), 3)
        self.assertEqual(res["stage_5_ledger_state"]["consumed_count"], 1)
        self.assertEqual(res["stage_5_standalone_spki_verdict"], "STANDALONE_VERIFIED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
