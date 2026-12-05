"""合奏台流水线不变量测试：把题目叙事的关键合规点全部钉死。

运行：python3 -m unittest tests.test_ensemble_stage -v
（整套件复用 tests.helpers 的确定性工厂缓存，流水线在临时目录中跑一遍。）
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
import wave
from pathlib import Path

from ensemble import pipeline
from ensemble.errors import MissingArrival
from ensemble.render import MaterialResolver
from ensemble.scores import CONTINUOUS_VOICE_TOL_S
from ensemble.timing import decide_sync
from tests.helpers import build_once


class EnsemblePipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.factory_root = os.path.join(build_once().name, "factoryA")
        cls.tmp = tempfile.TemporaryDirectory(prefix="ensemble_stage_test_")
        cls.out = Path(cls.tmp.name) / "delivery"
        cls.summary = pipeline.run(str(cls.out),
                                   factory_root=cls.factory_root,
                                   seed_cache=None)
        cls.s = cls.summary

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    # ---- 0) Git 工作树保存起始发行口 ----
    def test_01_start_release_worktree_recorded(self):
        g = self.s["git"]
        self.assertTrue(g["ok"], g.get("error"))
        self.assertEqual(g["start_tag_commit"][:7], "7fd9267")
        paths = [w["path"] for w in g["worktrees"]]
        self.assertTrue(any(p.endswith("worktrees/start-release") for p in paths),
                        paths)
        self.assertTrue((self.out / "git_worktree.json").exists())

    # ---- 1) 三键发送：60/64 到件，67 超域拒付 ----
    def test_02_three_key_dispatch_boundary(self):
        d = self.s["materials"]["dispatch"]
        by_midi = {r["requested_midi"]: r for r in d["rows"]}
        self.assertEqual(d["arrived_keys"], [60, 64])
        self.assertEqual(d["not_arrived_keys"], [67])
        for m in (60, 64):
            r = by_midi[m]
            self.assertEqual(r["arrival_status"], "arrived_verified")
            self.assertTrue(r["actually_arrived"])
            self.assertEqual(len(r["sha256"]), 64)
            self.assertGreater(r["rms"], 1e-3)
            self.assertTrue((self.out / r["path"]).exists())
        r67 = by_midi[67]
        self.assertFalse(r67["actually_arrived"])
        self.assertEqual(r67["arrival_status"], "denied_out_of_scope")
        self.assertFalse(d["chord_fully_deliverable_under_scope"])
        self.assertTrue(d["ordinary_package_still_delivers_chord"])

    # ---- 2) 名录校准：哈希全验、限域无和弦、普通域含 Cmaj ----
    def test_03_catalog_calibration(self):
        cal = self.s["materials"]["catalog"]
        for key, pkg in cal["packages"].items():
            self.assertTrue(pkg["all_files_present"], key)
            self.assertTrue(pkg["all_hashes_verified"], key)
        scoped = cal["packages"]["scoped_route_a"]["selectable_chords"]
        self.assertEqual(scoped, [])
        ordinary = cal["packages"]["ordinary_route_a"]["selectable_chords"]
        self.assertTrue(any(c["root"] == 60 and c["shape"] == "maj"
                             and c["tones"] == [60, 64, 67]
                             for c in ordinary))
        # 解析器对限域包索要 67 必须报缺件（授权边界）
        res = MaterialResolver(self.out)
        with self.assertRaises(MissingArrival):
            res.resolve("loan_scope", 67, 2)

    # ---- 3) 最先办的普通课：声部齐、12 cue 全可听、入口拍正确 ----
    def test_04_ordinary_class_full_voices(self):
        dl = next(d for d in self.s["deliverables"]
                  if d["key"] == "ordinary_class")
        wav = self.out / dl["wav_rel"]
        self.assertTrue(wav.exists())
        with wave.open(str(wav), "rb") as w:
            self.assertEqual(w.getframerate(), 32000)
            self.assertEqual(w.getsampwidth(), 2)
            self.assertEqual(w.getnchannels(), 1)
        self.assertEqual((dl["n_audible"], dl["n_cues"]), (12, 12))
        self.assertTrue(dl["all_cues_audible"])
        fe = dl["voice_first_entry"]
        self.assertEqual(fe["V_BASS"]["beat"], 0.0)
        self.assertEqual(fe["V_MID"]["beat"], 1.0)
        self.assertEqual(fe["V_HIGH"]["beat"], 2.0)
        self.assertTrue((self.out / "cues" / "ordinary_class_cues.json").exists())
        audit = json.loads((self.out / "audit" /
                            "ordinary_class_audit.json").read_text(encoding="utf-8"))
        self.assertEqual(audit["n_cues"], 12)

    # ---- 4) 故障演练：唯一抽件 → 查出 V_MID 缺两声；恢复字节一致 ----
    def test_05_fault_drill_missing_voice_then_restore(self):
        dr = self.s["drill"]
        self.assertEqual(dr["fault_item_id"], "ARR-loan_ordinary-64-L2")
        self.assertEqual(dr["missing_voices_detected"], ["V_MID"])
        self.assertEqual(len(dr["missing_cues"]), 2)
        self.assertEqual(dr["drill_audit"]["inaudible_cue_ids"],
                         ["V_MID#0", "V_MID#1"])
        self.assertEqual(dr["drill_audit"]["n_audible"], 10)
        self.assertFalse(dr["drill_assembly_complete"])
        self.assertTrue(dr["restore"]["restored_assembly_complete"])
        self.assertTrue(dr["restore"]["restored_byte_identical_to_original"])
        self.assertEqual(dr["restore"]["restored_cues_audible"], "12/12")
        drill_wav = self.out / "renders" / "drill" / "drill_missing_voice.wav"
        self.assertTrue(drill_wav.exists())

    # ---- 5) 校时：实测近半拍时差；容差决策；对齐残差达标 ----
    def test_06_calibration_drift_and_alignment(self):
        cal = self.s["calibration"]
        self.assertTrue(cal["is_the_only_calibration_session"])
        drift = cal["pair_G_vs_prepared_B"]["onset"]["drift_s"]
        self.assertIsNotNone(drift)
        self.assertAlmostEqual(drift, 0.272, delta=0.03)
        beats = cal["sync_decision"]["raw_drift_beats"]
        self.assertGreater(beats, 0.40)
        self.assertLess(beats, 0.55)          # 接近半拍
        self.assertFalse(cal["sync_decision"]["acceptable_without_correction"])
        self.assertAlmostEqual(cal["sync_decision"]["correction_s"], -drift,
                               places=3)
        b8 = self.s["jia"]["beat8_evidence"]
        self.assertLessEqual(abs(b8["aligned_O"]["grid_offset_s"]), 0.02)
        self.assertTrue(b8["aligned_O"]["within_aligned_limit_20ms"])
        self.assertGreater(abs(b8["unaligned_diag"]["grid_offset_s"]), 0.20)
        self.assertEqual(b8["transposed_T"]["delivered_midi"], 65)
        self.assertTrue(b8["transposed_T"]["audible"])
        tp = self.s["jia"]["transition_plan_beat8"]
        self.assertTrue(tp["transition_valid"])
        self.assertTrue(tp["license_permits_transition"])

    def test_07_sync_policy_pure_decisions(self):
        ok = decide_sync(0.01)
        self.assertTrue(ok.acceptable_without_correction)
        self.assertAlmostEqual(ok.tol_s, CONTINUOUS_VOICE_TOL_S)
        bad = decide_sync(0.30)
        self.assertFalse(bad.acceptable_without_correction)
        self.assertEqual(bad.correction_s, -0.30)

    # ---- 6) 甲三条成品全部可听；主路径为签准替调 ----
    def test_08_jia_variants_all_playable(self):
        for key, expect in [("jia_transposed_primary", 17),
                             ("jia_original_prepared_aligned", 17),
                             ("jia_unaligned_diagnostic", 17)]:
            dl = next(d for d in self.s["deliverables"] if d["key"] == key)
            self.assertEqual((dl["n_audible"], dl["n_cues"]), (expect, expect), key)
            self.assertTrue(dl["all_cues_audible"], key)
        self.assertEqual(self.s["jia"]["chosen_primary_path"],
                         "T_approved_transposition_at_beat8")
        # 主交付 WAV 中 beat8 是移调后的 F4(65)，且不依赖备琴
        t_audit = json.loads((self.out / "audit" /
                              "jia_transposed_audit.json").read_text(encoding="utf-8"))
        beat8 = next(c for c in t_audit["cues_audit"]
                     if c["cue_id"] == "GLOCK_INSTR_B#0")
        self.assertEqual(beat8["midi"], 65)
        self.assertTrue(beat8["audible"])

    # ---- 7) 乙双琴同场 ----
    def test_09_yi_dual_piano_shared_slot(self):
        dl = next(d for d in self.s["deliverables"] if d["key"] == "yi_dual_piano")
        self.assertEqual((dl["n_audible"], dl["n_cues"]), (10, 10))
        self.assertTrue((self.out / "renders" /
                         "yi_dual_piano_rehearsal.wav").exists())
        consumers = {c["actor"]: c for c in self.s["audit_overview"]
                     ["calibration_consumers"]}
        self.assertIn("乙", consumers)
        self.assertIn("合奏台校时员/甲过渡", consumers)

    # ---- 8) 丙：无法合规凑齐 → 拒办+约档，且无音频 ----
    def test_10_bing_refused_without_audio(self):
        b = self.s["bing"]
        self.assertFalse(b["assessment"]["assemblable"])
        self.assertTrue(any("76" in x["item_id"]
                            for x in b["assessment"]["material_blockers"]))
        self.assertTrue(b["assessment"]["sync_blockers"])
        self.assertTrue(b["refusal"]["no_playable_audio_delivered"])
        self.assertEqual(b["refusal"]["decision"], "refuse_at_entrance")
        self.assertEqual(b["next_booking"]["status"],
                         "booked_pending_confirmation")
        self.assertTrue(b["no_audio_delivered"])
        bing_wavs = list(self.out.rglob("*bing*.wav"))
        self.assertEqual(bing_wavs, [])
        self.assertTrue((self.out / "ledger" / "bing_refusal.json").exists())
        self.assertTrue((self.out / "ledger" / "next_slot_booking.json").exists())

    # ---- 9) 场地准入停掉、全程未开演 ----
    def test_11_admission_stopped_never_started(self):
        a = self.s["stage"]["admission"]
        self.assertEqual(a["status"], "admission_stopped")
        self.assertFalse(a["venue_admission_open"])
        self.assertFalse(a["show_started"])
        self.assertFalse(a["show_reported_started"])
        to_states = [h["to"] for h in a["history"]]
        self.assertEqual(to_states, ["admission_open", "admission_stopped"])
        self.assertFalse(self.s["final_statement"]["performance_started"])

    # ---- 10) 设备时隙实测 + 借件退还哈希 ----
    def test_12_device_slots_and_loan_returns(self):
        usage = self.s["stage"]["device_usage"]
        self.assertTrue(any(u["measured_seconds"] > 0 for u in usage))
        slots = {x["slot_id"]: x for x in self.s["stage"]["slots"]}
        self.assertIn("SLOT-CALIB-20261205-1900", slots)
        self.assertEqual(slots["SLOT-CALIB-20261205-1900"]["calibration_sessions"], 1)
        returns = {r["loan_item_id"]: r for r in self.s["stage"]["returns"]}
        self.assertTrue(returns["LOAN-SCOPE-PKG"]["return_verified"])
        self.assertEqual(returns["LOAN-SCOPE-PKG"]["files_checked"], 42)
        self.assertTrue(returns["LOAN-ORD-PKG"]["return_verified"])
        self.assertEqual(returns["LOAN-ORD-PKG"]["files_checked"], 56)
        events = (self.out / "ledger" / "events.jsonl").read_text(
            encoding="utf-8").splitlines()
        kinds = " ".join(events)
        for needle in ["admission_open", "fault_injected", "admission_stopped",
                       "refuse", "return"]:
            self.assertIn(needle, kinds)

    # ---- 11) 报告与机器摘要可交差 ----
    def test_13_report_and_summary(self):
        report = (self.out / "REPORT.md").read_text(encoding="utf-8")
        for phrase in ["真正到件", "各声首次入口", "缺声", "admission_stopped",
                       "未开演", "拒办", "退还", "0.272"]:
            self.assertIn(phrase, report, phrase)
        json.loads((self.out / "pipeline_summary.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
