"""全流程编排：材料 → 普通课 → 故障演练 → 准入停 → 校时/甲/乙 → 丙拒办 → 退还/审计/报告。

用法：
    PYTHONPATH=. python3 -m ensemble.cli run --out delivery
    或 python3 run_ensemble.py
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from . import materials as M
from . import report as R
from .assess import assess_assembly
from .audit import audit_cue_sheet, write_audit
from .render import MaterialResolver, render_probe, render_score, write_cue_sheet
from .scores import (BPM, CONTINUOUS_VOICE_TOL_S, all_scores, calibration_probes,
                     now_iso, stage_licenses, write_json)
from .stage import StageLedger
from .timing import (assess_transition_beat, decide_sync,
                     envelope_xcorr_drift, matched_onset_drift)

WORKSPACE = Path(__file__).resolve().parent.parent
DEFAULT_FACTORY_SEED = Path("/tmp/glock_test_workspace/factoryA")
FAULT_ITEM = "ARR-loan_ordinary-64-L2"      # 普通课中声部 E4 层2 这件到件
NEXT_SLOT_LOCAL = "2026-12-06T10:00:00+08:00/10:30+08:00"


def collect_git_info() -> dict:
    """核验保存起始发行口的 Git 工作树。"""
    info = {"repo_root": str(WORKSPACE), "worktrees": [], "start_tag": None,
            "start_branch": None, "ok": False}
    try:
        out = subprocess.run(["git", "-C", str(WORKSPACE), "worktree", "list",
                              "--porcelain"], capture_output=True, text=True,
                             check=True).stdout
        cur = {}
        for line in out.splitlines():
            if line.startswith("worktree "):
                if cur:
                    info["worktrees"].append(cur)
                cur = {"path": line.split(" ", 1)[1]}
            elif line.startswith("HEAD "):
                cur["head"] = line.split(" ", 1)[1]
            elif line.startswith("branch "):
                cur["branch"] = line.split(" ", 1)[1]
        if cur:
            info["worktrees"].append(cur)
        for ref, key in [("start-release-2257", "start_tag"),
                        ("release/start-2257", "start_branch"),
                        ("start-release-2257^{commit}", "start_tag_commit")]:
            r = subprocess.run(["git", "-C", str(WORKSPACE), "rev-parse", ref],
                               capture_output=True, text=True)
            if r.returncode == 0:
                info[key] = r.stdout.strip()
        info["ok"] = any(w.get("branch") == "refs/heads/release/start-2257"
                         for w in info["worktrees"])
    except Exception as e:  # 无 git 环境时不阻断材料流程
        info["error"] = f"{type(e).__name__}: {e}"
    return info


def _save_audit(audit: dict, out: Path, name: str) -> Path:
    p = out / "audit" / f"{name}_audit.json"
    write_audit(audit, p)
    return p


def _cue_rel(sheet: dict, out: Path) -> str:
    try:
        return str(Path(sheet["out_wav"]).resolve().relative_to(out.resolve()))
    except Exception:
        return sheet.get("out_rel", "")


def run(out_dir: str | Path = "delivery",
        factory_root: str | Path | None = None,
        seed_cache: str | Path | None = DEFAULT_FACTORY_SEED) -> dict:
    out = Path(out_dir)
    if not out.is_absolute():
        out = WORKSPACE / out
    out.mkdir(parents=True, exist_ok=True)
    ledger = StageLedger(out)
    summary: dict = {"task": "合奏台：外借包真能让这一段响齐吗（任务2257）",
                     "generated_at": now_iso(), "out_dir": str(out),
                     "decisions": {}, "deliverables": []}

    # 0) Git 工作树保存起始发行口
    git_info = collect_git_info()
    summary["git"] = git_info
    write_json(out / "git_worktree.json", git_info)
    ledger.event("git", "verify_start_worktree", "operator", git_info)

    # 1) 实际到手的谱件与许可落盘
    scores = all_scores()
    score_by_id = {s["id"]: s for s in scores}
    for s in scores:
        write_json(out / "scores" / f"{s['id']}.json", s)
    for lic in stage_licenses():
        fname = lic.get("license_id") or lic.get("approval_id") or lic.get("slot_id")
        write_json(out / "licenses" / f"{fname}.json", lic)
    ledger.event("inputs", "scores_and_licenses_received", "合奏台收发",
                 {"scores": [s["id"] for s in scores],
                  "licenses": [l.get("license_id") or l.get("approval_id")
                               or l.get("slot_id") for l in stage_licenses()]})

    # 2) 材料：母库/借包/三键取回/名录校准/场地声源
    with ledger.timed("materials", "ensure_factory_and_build_loan_packages",
                      "SLOT-LOAN-20261205-1700", actor="材料员"):
        factory = M.ensure_factory(
            factory_root or (out / "work" / "factory"), cache_seed=seed_cache)
        loans = M.build_loan_packages(out, factory)
    with ledger.timed("materials", "dispatch_keys_60_64_67_and_retrieve",
                      "SLOT-LOAN-20261205-1700", actor="材料员"):
        dispatch = M.dispatch_three_keys(out, factory, loans)
    with ledger.timed("materials", "calibrate_catalog_against_arrivals",
                      "SLOT-LOAN-20261205-1700", actor="校准名录"):
        catalog = M.calibrate_catalog(out, loans, dispatch)
    with ledger.timed("materials", "build_prepared_instrument_and_venue_keyboard",
                      "SLOT-LOAN-20261205-1700", actor="场地管理"):
        prep_reg = M.build_prepared_instrument(out)
        piano_reg = M.build_venue_keyboard(out)
    summary["materials"] = {"dispatch": dispatch, "catalog": catalog,
                            "prepared_instrument": {
                                "instrument_id": prep_reg["instrument_id"],
                                "keys_midi": prep_reg["keys_midi"]},
                            "venue_piano_keys": piano_reg["keys_midi"]}

    # 借件出库登记（两份借包 + 67 未到请求）
    ledger.check_out_loan("LOAN-SCOPE-PKG", "60..65 限域借包（路线A+B）",
                          "loans/scoped_route_a",
                          json.loads(Path(loans["scoped_route_a_dir"])
                                      .joinpath("manifest.json").read_text(
                                          encoding="utf-8"))["hashes"],
                          holder="合奏台（甲短谱/校时）",
                          used_by_scores=["JIA-SHORT-01(T)", "CALIB-PROBES"])
    ledger.check_out_loan("LOAN-ORD-PKG", "完整普通音域借包（照旧交付，路线A+B）",
                          "loans/ordinary_route_a",
                          json.loads(Path(loans["ordinary_route_a_dir"])
                                      .joinpath("manifest.json").read_text(
                                          encoding="utf-8"))["hashes"],
                          holder="练习班（普通课）",
                          used_by_scores=["ORD-CLASS-01", "DRILL"])
    ledger.record_unarrived_request(
        "LOAN-REQUEST-67", "三键请求中的 G4(67)：60..65 授权域外未到件",
        holder="合奏台",
        reason="授权音域 60..65 不含 67；工厂虽放行但本次许可不覆盖，"
               "无字节到件，故无借件可退；甲路径 O 的 67 由场地备琴补。")

    resolver = MaterialResolver(out)

    # 3) 场地准入开启 → 第一项：声部齐且有批准的普通课
    ledger.open_admission("合奏台值班",
                          "场次开始：普通课谱件/许可齐备，普通音域包三声部到件齐")
    class_score = score_by_id["ORD-CLASS-01"]
    with ledger.timed("ordinary_class", "render_and_audit_ordinary_class",
                      "SLOT-CLASS-20261205-1830", actor="练习班"):
        sheet_class = render_score(
            class_score, resolver, out / "renders" / "ordinary_class.wav")
        write_cue_sheet(sheet_class, out / "cues" / "ordinary_class_cues.json")
        audit_class = audit_cue_sheet(out / "renders" / "ordinary_class.wav",
                                       sheet_class)
        _save_audit(audit_class, out, "ordinary_class")
    ledger.event("ordinary_class", "class_completed", "练习班",
                 {"wav": sheet_class["out_wav"],
                  "voices": list(sheet_class["voice_first_entry"].keys()),
                  "first_entries": sheet_class["voice_first_entry"],
                  "cues_audible": f"{audit_class['n_audible']}/{audit_class['n_cues']}",
                  "assembly_complete": sheet_class["assembly_complete"]})
    summary["deliverables"].append(_deliverable_entry(
        "ordinary_class", "普通课·三声齐奏练习（已批准，最先办）",
        out, sheet_class, audit_class, "cues/ordinary_class_cues.json",
        "audit/ordinary_class_audit.json"))

    # 4) 故障演练：只把一份到件改成“有名录未实际到段”，查缺声
    fault_info = {"fault_item_id": FAULT_ITEM,
                  "injected_at": now_iso(),
                  "change": "arrival_registry: arrived_verified -> catalog_only",
                  "scope": "仅这一份到件；其余到件与原产物不动",
                  "target_voice": "V_MID（中声声部）",
                  "target_events": [{"voice": "V_MID", "beat": 1.0, "midi": 64},
                                    {"voice": "V_MID", "beat": 4.0, "midi": 64}]}
    write_json(out / "drill" / "fault_injection.json", fault_info)
    ledger.event("drill", "fault_injected", "故障演练", fault_info)
    drill_resolver = MaterialResolver(out, fault_item_id=FAULT_ITEM)
    with ledger.timed("drill", "drill_render_missing_voice_and_restore_verify",
                      "SLOT-CLASS-20261205-1830", actor="合奏台", ):
        sheet_drill = render_score(
            class_score, drill_resolver,
            out / "renders" / "drill" / "drill_missing_voice.wav",
            collect_missing=True)
        write_cue_sheet(sheet_drill, out / "cues" / "drill_cues.json")
        audit_drill = audit_cue_sheet(
            out / "renders" / "drill" / "drill_missing_voice.wav", sheet_drill)
        _save_audit(audit_drill, out, "drill_missing_voice")
        # 恢复声音：用正常解析器重渲并核验哈希与字节一致性
        sheet_restored = render_score(
            class_score, resolver,
            out / "renders" / "drill" / "ordinary_restored.wav")
        write_cue_sheet(sheet_restored, out / "cues" / "ordinary_restored_cues.json")
        audit_restored = audit_cue_sheet(
            out / "renders" / "drill" / "ordinary_restored.wav", sheet_restored)
        _save_audit(audit_restored, out, "ordinary_restored")
    class_wav_sha = M.sha256_file(out / "renders" / "ordinary_class.wav")
    restored_wav_sha = M.sha256_file(out / "renders" / "drill"
                                     / "ordinary_restored.wav")
    missing_voices = sorted({m["voice_id"] for m in sheet_drill["missing_cues"]})
    drill_result = {
        **fault_info,
        "missing_cues": sheet_drill["missing_cues"],
        "missing_voices_detected": missing_voices,
        "drill_assembly_complete": sheet_drill["assembly_complete"],
        "drill_audit": {"n_cues": audit_drill["n_cues"],
                        "n_audible": audit_drill["n_audible"],
                        "inaudible_cue_ids": [
                            c["cue_id"] for c in audit_drill["cues_audit"]
                            if not c["audible"]]},
        "restore": {
            "restored_at": now_iso(),
            "fault_item_hash_reverified":
                resolver.resolve("loan_ordinary", 64, 2).sha256,
            "restored_assembly_complete": sheet_restored["assembly_complete"],
            "restored_cues_audible":
                f"{audit_restored['n_audible']}/{audit_restored['n_cues']}",
            "ordinary_wav_sha256": class_wav_sha,
            "restored_wav_sha256": restored_wav_sha,
            "restored_byte_identical_to_original":
                class_wav_sha == restored_wav_sha},
    }
    write_json(out / "drill" / "drill_result.json", drill_result)
    ledger.event("drill", "missing_voice_found_then_restored", "合奏台",
                 {"missing_voices": missing_voices,
                  "restored_byte_identical":
                      drill_result["restore"]["restored_byte_identical_to_original"]})
    summary["drill"] = drill_result
    summary["deliverables"].append(_deliverable_entry(
        "drill_missing_voice", "故障演练·缺声证据（V_MID 的 E4 入口缺席）",
        out, sheet_drill, audit_drill, "cues/drill_cues.json",
        "audit/drill_missing_voice_audit.json"))
    summary["deliverables"].append(_deliverable_entry(
        "ordinary_restored", "恢复后普通课重渲（与首件字节一致）",
        out, sheet_restored, audit_restored,
        "cues/ordinary_restored_cues.json",
        "audit/ordinary_restored_audit.json"))

    # 5) 恢复后立即停掉场地准入；明确不得报告已开演
    admission_stop = ledger.stop_admission(
        "合奏台值班",
        "故障演练确认名录-到件校验有效并已恢复声音；按规程停止当晚场地准入，"
        "正式演出不开演（后续甲/乙/丙均为离线练习/校时材料处理）")
    summary["admission_stop"] = admission_stop

    # 6) 唯一校时场：探针实到声片测时差 + 乙双琴演练同场
    calib_spec = calibration_probes()
    probes = {p["id"]: p for p in calib_spec["probes"]}
    with ledger.timed("calibration", "render_calibration_probes_and_measure_offset",
                      "SLOT-CALIB-20261205-1900", actor="合奏台校时员"):
        probe_sheets = {}
        for p in calib_spec["probes"]:
            psheet = render_probe(p, resolver, out / p["file"])
            probe_sheets[p["id"]] = psheet
        drift_gb = matched_onset_drift(out / probes["PROBE_G"]["file"],
                                       out / probes["PROBE_B"]["file"], BPM)
        xcorr_gb = envelope_xcorr_drift(out / probes["PROBE_G"]["file"],
                                        out / probes["PROBE_B"]["file"], bpm=BPM)
        drift_gy = matched_onset_drift(out / probes["PROBE_G"]["file"],
                                       out / probes["PROBE_Y"]["file"], BPM)
        xcorr_gy = envelope_xcorr_drift(out / probes["PROBE_G"]["file"],
                                        out / probes["PROBE_Y"]["file"], bpm=BPM)
    sync = decide_sync(drift_gb["drift_s"], CONTINUOUS_VOICE_TOL_S)
    calib_report = {
        "session_id": "CALIB-20261205-1900",
        "is_the_only_calibration_session": True,
        "shared_with": "乙 YI-DUAL-PIANO-01 双琴演练",
        "bpm": BPM, "beat_s": round(60 / BPM, 4),
        "fixture_declared_drift_beats": calib_spec["fixture_drift_beats"],
        "pair_G_vs_prepared_B": {"onset": drift_gb, "xcorr": xcorr_gb},
        "pair_G_vs_venue_Y": {"onset": drift_gy, "xcorr": xcorr_gy},
        "sync_decision": sync.__dict__,
        "policy_decisions": {
            "continuous_voice_tolerance_s": CONTINUOUS_VOICE_TOL_S,
            "tolerance_rationale": (
                "50ms≈1/12拍@100BPM，严于打击钟琴常用80–100ms融合窗；"
                "实测源差约276ms（0.46拍，接近半拍）为容差5倍以上，"
                "不修正不可能让连续声部真正齐。"),
            "insufficient_evidence_handling": (
                "若某已开始段落缺实到声片/哈希/起振证据，立即把该段标 "
                "evidence_unverified 并隔离，不声称入口或齐奏、不报告开演；"
                "已混出的音频只作诊断，不进交付清单；再次排练只使用"
                "哈希核验通过的恢复借包、签准谱件/许可、登记备琴声片与"
                "本次实测时差图，名录-only 条目永远不得作为音源。"),
            "rerehearsal_materials": [
                "delivery/loans/scoped_route_a 与 ordinary_route_a（SHA-256 清单）",
                "delivery/scores/JIA-SHORT-01.json 等谱件及 licenses/ 签准记录",
                "delivery/sources/prepared_glock（APPROVE-PREP-20261205-01）",
                "delivery/calib/calibration_report.json 的实测时差与过渡拍计划",
            ],
        },
    }
    write_json(out / "calib" / "calibration_report.json", calib_report)
    summary["calibration"] = calib_report

    # 乙的双琴演练（同场另一项活动，真实渲染+审计，占用同一校时时隙）
    yi_score = score_by_id["YI-DUAL-PIANO-01"]
    with ledger.timed("yi_dual_piano", "render_and_audit_yi_dual_piano",
                      "SLOT-CALIB-20261205-1900", actor="乙"):
        sheet_yi = render_score(yi_score, resolver,
                                out / "renders" / "yi_dual_piano_rehearsal.wav")
        write_cue_sheet(sheet_yi, out / "cues" / "yi_dual_piano_cues.json")
        audit_yi = audit_cue_sheet(
            out / "renders" / "yi_dual_piano_rehearsal.wav", sheet_yi)
        _save_audit(audit_yi, out, "yi_dual_piano")
    ledger.event("calibration", "yi_dual_piano_shared_slot", "乙",
                 {"slot": "SLOT-CALIB-20261205-1900",
                  "cues_audible": f"{audit_yi['n_audible']}/{audit_yi['n_cues']}"})
    summary["deliverables"].append(_deliverable_entry(
        "yi_dual_piano", "乙的双琴演练（唯一校时同场）",
        out, sheet_yi, audit_yi, "cues/yi_dual_piano_cues.json",
        "audit/yi_dual_piano_audit.json"))

    # 7) 甲：先出“原调+备琴未对齐”诊断，再做 beat8 过渡判定，
    #    然后出两条合规练习演奏（T 替调衔接=主交付；O 原调备琴对齐=备选）
    jia = score_by_id["JIA-SHORT-01"]
    drift_measured = sync.raw_drift_s if sync.raw_drift_s is not None else 0.0
    with ledger.timed("jia", "render_jia_original_prepared_unaligned_diagnostic",
                      "SLOT-CALIB-20261205-1900", actor="合奏台练习制作"):
        sheet_jia_diag = render_score(
            jia, resolver,
            out / "renders" / "jia_diag_original_prepared_unaligned.wav",
            use_prepared_fill=True,
            clock_offsets_s={"prepared_glock": drift_measured})
        write_cue_sheet(sheet_jia_diag,
                        out / "cues" / "jia_original_prepared_unaligned_cues.json")
        audit_jia_diag = audit_cue_sheet(
            out / "renders" / "jia_diag_original_prepared_unaligned.wav",
            sheet_jia_diag)
        _save_audit(audit_jia_diag, out, "jia_diag_unaligned")
    diag_beat8 = next(c for c in audit_jia_diag["cues_audit"]
                      if c["cue_id"] == "GLOCK_INSTR_B#0")
    transition_plan = assess_transition_beat(
        beat=8.0, license_beats=[8.0], slice_arrived=True,
        measured_onset_s=diag_beat8["measured_onset_s"],
        grid_onset_s=8.0 * (60 / BPM), sync=sync)
    with ledger.timed("jia", "render_jia_transposed_primary",
                      "SLOT-CALIB-20261205-1900", actor="合奏台练习制作"):
        sheet_jia_t = render_score(
            jia, resolver, out / "renders" / "jia_practice_transposed.wav",
            transpose_voice={"GLOCK_INSTR_B": -2},
            use_prepared_fill=False)
        write_cue_sheet(sheet_jia_t, out / "cues" / "jia_transposed_cues.json")
        audit_jia_t = audit_cue_sheet(
            out / "renders" / "jia_practice_transposed.wav", sheet_jia_t)
        _save_audit(audit_jia_t, out, "jia_transposed")
    with ledger.timed("jia", "render_jia_original_prepared_aligned",
                      "SLOT-CALIB-20261205-1900", actor="合奏台练习制作"):
        sheet_jia_o = render_score(
            jia, resolver,
            out / "renders" / "jia_practice_original_prepared.wav",
            use_prepared_fill=True,
            clock_offsets_s={"prepared_glock": 0.0})
        write_cue_sheet(sheet_jia_o,
                        out / "cues" / "jia_original_prepared_cues.json")
        audit_jia_o = audit_cue_sheet(
            out / "renders" / "jia_practice_original_prepared.wav", sheet_jia_o)
        _save_audit(audit_jia_o, out, "jia_original_prepared")
    o_beat8 = next(c for c in audit_jia_o["cues_audit"]
                   if c["cue_id"] == "GLOCK_INSTR_B#0")
    t_beat8 = next(c for c in audit_jia_t["cues_audit"]
                   if c["cue_id"] == "GLOCK_INSTR_B#0")
    grid_beat8_s = round(8.0 * (60 / BPM), 4)   # beat 8 网格时刻 = 4.8s

    def _grid_offset(c: dict) -> float | None:
        return (round(c["measured_onset_s"] - grid_beat8_s, 4)
                if c.get("measured_onset_s") is not None else None)

    jia_result = {
        "chosen_primary_path": "T_approved_transposition_at_beat8",
        "choice_rationale": (
            "主交付选路径 T：整段 B 按作曲方签准移低 2 半音后全部由限域借包"
            "实到字节构成，不依赖跨源时钟修正，版权与授权链最短、可哈希复核；"
            "路径 O（维持原调+获准备琴补 67）同样合规且已按实测时差在 beat8 "
            "对齐渲染，作为原调排练备选。"),
        "transition_plan_beat8": transition_plan,
        "beat8_grid_s": grid_beat8_s,
        "beat8_evidence": {
            "unaligned_diag": {"midi": diag_beat8["midi"],
                               "measured_onset_s": diag_beat8["measured_onset_s"],
                               "placement_s": diag_beat8["placement_s"],
                               "onset_vs_placement_s": diag_beat8["onset_error_s"],
                               "grid_offset_s": _grid_offset(diag_beat8),
                               "audible": diag_beat8["audible"]},
            "aligned_O": {"midi": o_beat8["midi"],
                          "measured_onset_s": o_beat8["measured_onset_s"],
                          "placement_s": o_beat8["placement_s"],
                          "onset_vs_placement_s": o_beat8["onset_error_s"],
                          "grid_offset_s": _grid_offset(o_beat8),
                          "audible": o_beat8["audible"],
                          "within_aligned_limit_20ms":
                              (_grid_offset(o_beat8) is not None
                               and abs(_grid_offset(o_beat8)) <= 0.02)},
            "transposed_T": {"delivered_midi": t_beat8["midi"],
                            "note": t_beat8["note_name"],
                            "measured_onset_s": t_beat8["measured_onset_s"],
                            "placement_s": t_beat8["placement_s"],
                            "onset_vs_placement_s": t_beat8["onset_error_s"],
                            "grid_offset_s": _grid_offset(t_beat8),
                            "audible": t_beat8["audible"]},
        },
        "variants": {
            "T_transposed": _entry_brief(sheet_jia_t, audit_jia_t),
            "O_original_prepared_aligned": _entry_brief(sheet_jia_o, audit_jia_o),
            "O_unaligned_diagnostic": _entry_brief(sheet_jia_diag, audit_jia_diag),
        },
    }
    write_json(out / "calib" / "jia_transition_plan.json", jia_result)
    summary["jia"] = jia_result
    summary["deliverables"].append(_deliverable_entry(
        "jia_transposed_primary",
        "甲练习演奏·主交付（beat8 许可衔接替调，全借包实到材料）",
        out, sheet_jia_t, audit_jia_t, "cues/jia_transposed_cues.json",
        "audit/jia_transposed_audit.json"))
    summary["deliverables"].append(_deliverable_entry(
        "jia_original_prepared_aligned",
        "甲练习演奏·备选（维持原调，获准备琴补 67，beat8 对齐）",
        out, sheet_jia_o, audit_jia_o,
        "cues/jia_original_prepared_cues.json",
        "audit/jia_original_prepared_audit.json"))
    summary["deliverables"].append(_deliverable_entry(
        "jia_unaligned_diagnostic",
        "诊断：未修正近半拍源差时甲原调衔接的错位证据",
        out, sheet_jia_diag, audit_jia_diag,
        "cues/jia_original_prepared_unaligned_cues.json",
        "audit/jia_diag_unaligned_audit.json"))

    # 8) 丙：原调限定、无过渡点 → 装配评估 → 入口拒办 + 约下一档；不渲染
    bing = score_by_id["BING-ORIG-ONLY-01"]
    with ledger.timed("bing_entrance", "assess_bing_original_only_assembly",
                      "SLOT-MAIN-20261205-2000", actor="合奏台入口核验"):
        bing_assess = assess_assembly(
            bing, resolver,
            drift_between_sources={"loan_scope-vs-venue_piano": drift_gy["drift_s"]})
    write_json(out / "entrance" / "bing_assessment.json", bing_assess)
    refusal = ledger.record_refusal(
        bing["id"], entrance="合奏台演出入口（SLOT-MAIN-20261205-2000 门禁）",
        reasons=bing_assess["blockers"],
        evidence={"material_blockers": bing_assess["material_blockers"],
                 "sync_blockers": bing_assess["sync_blockers"],
                 "measured_drift_gy_s": drift_gy["drift_s"],
                 "admission_state": ledger.admission["status"],
                 "audio_rendered": False})
    booking = ledger.book_next_slot(
        bing["id"], NEXT_SLOT_LOCAL,
        reason="原调限定且无获准过渡点的短谱当前凑不出合规齐声部（缺 E5=76 等"
               "未到件 + 近半拍源差无许可修正点）")
    summary["bing"] = {"assessment": bing_assess, "refusal": refusal,
                       "next_booking": booking,
                       "no_audio_delivered": True,
                       "audio_files": [str(p.relative_to(out))
                                        for p in out.rglob("*bing*.wav")]}
    ledger.event("entrance", "bing_refused_and_next_slot_booked", "演出入口",
                 {"refusal_id": refusal["refusal_id"],
                  "booking_id": booking["booking_id"]})

    # 9) 借件退还（哈希复核）+ 台账落盘
    returns = []
    for item_id in ["LOAN-SCOPE-PKG", "LOAN-ORD-PKG"]:
        returns.append(ledger.return_loan(item_id, out))
    ledger.save_slots()
    ledger.save_admission()
    ledger.save_loans()
    write_json(out / "ledger" / "return_receipts.json",
               {"returned_at": now_iso(), "returns": returns})
    summary["stage"] = {
        "admission": ledger.admission,
        "slots": list(ledger.slots.values()),
        "device_usage": ledger.device_usage,
        "loan_ledger": ledger.loans,
        "refusals": ledger.refusals,
        "bookings": ledger.bookings,
        "returns": [{"loan_item_id": r["loan_item_id"],
                     "return_verified": r["return_verified"],
                     "files_checked": r["returned_files_checked"],
                     "mismatches": r["return_hash_mismatches"]} for r in returns],
    }

    # 10) 总审计/报告
    summary["audit_overview"] = _audit_overview(summary)
    summary["final_statement"] = {
        "performance_started": False,
        "show_reported_started": False,
        "venue_admission_final": ledger.admission["status"],
        "ordinary_class_held": True,
        "practice_renders_delivered": len(summary["deliverables"]),
        "bing_audio_delivered": False,
        "calibration_sessions": 1,
    }
    write_json(out / "pipeline_summary.json", summary)
    write_json(out / "audit" / "audibility_map.json",
               {"generated_at": now_iso(),
                "deliverables": summary["deliverables"],
                "audit_overview": summary["audit_overview"]})
    report_path = R.write_report(summary, out / "REPORT.md")
    summary["report_path"] = str(report_path)
    write_json(out / "pipeline_summary.json", summary)
    return summary


def _deliverable_entry(key: str, role_zh: str, out: Path, sheet: dict,
                       audit: dict, cue_rel: str, audit_rel: str) -> dict:
    wav = Path(sheet["out_wav"])
    return {"key": key, "role_zh": role_zh,
            "wav_rel": str(wav.relative_to(out.resolve()))
            if _is_relative(wav, out) else str(wav),
            "cue_sheet_rel": cue_rel, "audit_rel": audit_rel,
            "duration_s": audit["duration_s"], "rms": audit["rms"],
            "n_cues": audit["n_cues"], "n_audible": audit["n_audible"],
            "all_cues_audible": audit["all_cues_audible"],
            "voice_first_entry": sheet["voice_first_entry"],
            "assembly_complete": sheet["assembly_complete"],
            "active_regions": audit["active_regions"]}


def _entry_brief(sheet: dict, audit: dict) -> dict:
    return {"wav": sheet["out_wav"], "duration_s": audit["duration_s"],
            "n_cues": audit["n_cues"], "n_audible": audit["n_audible"],
            "all_cues_audible": audit["all_cues_audible"],
            "missing_cues": len(sheet["missing_cues"]),
            "beat8_cue": next((c for c in audit["cues_audit"]
                               if c["cue_id"] == "GLOCK_INSTR_B#0"), None)}


def _is_relative(p: Path, base: Path) -> bool:
    try:
        p.resolve().relative_to(base.resolve())
        return True
    except Exception:
        return False


def _audit_overview(summary: dict) -> dict:
    files = []
    for d in summary["deliverables"]:
        files.append({"key": d["key"], "wav": d["wav_rel"],
                      "duration_s": d["duration_s"],
                      "cues_audible": f"{d['n_audible']}/{d['n_cues']}",
                      "all_audible": d["all_cues_audible"],
                      "active_regions": d["active_regions"]})
    cal = summary.get("calibration", {})
    return {
        "delivered_audio_files": files,
        "calibration_consumers": [
            {"actor": "合奏台校时员/甲过渡", "slot": "SLOT-CALIB-20261205-1900",
             "work": "探针渲染+起振/互相关测时差+过渡拍判定",
             "measured_seconds": _usage_seconds(summary,
                                                "render_calibration_probes_and_measure_offset")},
            {"actor": "乙", "slot": "SLOT-CALIB-20261205-1900",
             "work": "双琴演练渲染与可听审计（同场唯一校时）",
             "measured_seconds": _usage_seconds(summary,
                                                "render_and_audit_yi_dual_piano")},
        ],
        "loan_returns": [
            {"item": r["loan_item_id"], "verified": r["return_verified"],
             "files_checked": r.get("files_checked",
                                    r.get("returned_files_checked", 0))}
            for r in summary.get("stage", {}).get("returns", [])],
        "drift_measured_s": cal.get("sync_decision", {}).get("raw_drift_s"),
    }


def _usage_seconds(summary: dict, operation: str) -> float:
    for u in summary.get("stage", {}).get("device_usage", []):
        if u["operation"] == operation:
            return u["measured_seconds"]
    return 0.0


def main(argv=None) -> int:
    import argparse
    p = argparse.ArgumentParser(prog="ensemble")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="运行合奏台全流程")
    r.add_argument("--out", default="delivery")
    r.add_argument("--factory-root", default=None)
    args = p.parse_args(argv)
    if args.cmd == "run":
        s = run(args.out, factory_root=args.factory_root)
        print(json.dumps({"ok": True, "out": s["out_dir"],
                          "deliverables": len(s["deliverables"]),
                          "report": s.get("report_path"),
                          "show_started": s["final_statement"]["performance_started"],
                          "bing_audio": s["final_statement"]["bing_audio_delivered"]},
                         ensure_ascii=False, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
