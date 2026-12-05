"""合奏台的谱件与许可记录（题目中“实际到手”的输入材料）。

这些 JSON 由流水线落盘到 delivery/scores 与 delivery/licenses，随后所有
装配/渲染/审计只读取这些记录与磁盘上真实到件的声片。谱件数据是确定性的；
许可记录带 SHA-256 封签（离线工作台里以哈希代表作曲方签准）。
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

# ---- 全局音乐/校时参数（题目授权我自行决定的部分在此显式落地） ----
BPM = 100.0
BEAT_S = 60.0 / BPM                      # 一拍 = 0.6 s
SCOPED_RANGE = (60, 65)                  # 本次三键取回的授权音域（含端点）
DISPATCH_KEYS = [60, 64, 67]             # 题目指定发出的三键 = C4 E4 G4（C 大三和弦）
ORDINARY_NOTES = [55, 60, 62, 64, 65, 67, 69, 72]   # 完整普通音域（照旧交付，同 tests.helpers）

# 校时场实测场景夹具：场地声源（备琴/双钢琴同一时钟）相对借包钟琴网格
# 有“接近半拍”的偏差。流水线会从真实渲染的探针声片上把它测回来，而不是
# 直接把该常数当作测量结论。
FIXTURE_SOURCE_DRIFT_BEATS = 0.46       # ≈ 半拍；= 0.276 s @100BPM

# 连续声部可接受时差（我的现场决策）：
# 50 ms ≈ 1/12 拍（100BPM），小于打击类钟琴齐奏常用的 ~80–100ms 融合窗；
# 修正后目标残差 ≤ 20ms（攻击检测/放置量化量级）。
CONTINUOUS_VOICE_TOL_S = 0.05
ALIGNED_RESIDUAL_LIMIT_S = 0.02

SR = 32000


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def canonical_bytes(obj: dict) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")).encode("utf-8")


def seal(obj: dict) -> str:
    """对许可/档期记录做 SHA-256 封签。"""
    return hashlib.sha256(canonical_bytes(obj)).hexdigest()


def write_json(path: str | Path, obj: dict) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True),
                    encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# 谱件
# ---------------------------------------------------------------------------

def ordinary_class_score() -> dict:
    """第一项任务：声部齐、有批准的普通课。

    三个声部分别在 beat 0/1/2 第一次进入（可查各声入口拍），
    随后在 beat 4/8/12 齐奏名录中可交付的和弦：
    Cmaj[60,64,67] -> Dm[62,65,69] -> Fmaj[65,69,72] -> Cmaj[60,64,67]。
    全部键都在“照旧交付”的完整普通音域包内。
    中声部 V_MID 在 beat 1/4 使用 samples/64/2.wav —— 故障演练就抽这一件。
    """
    return {
        "id": "ORD-CLASS-01",
        "title_zh": "普通课·三声和弦练习（声部齐·已批准）",
        "kind": "ordinary_class",
        "bpm": BPM,
        "beats_per_bar": 4,
        "duration_beats": 16.0,
        "license_id": "LIC-CLASS-ORDINARY-01",
        "material_basis": "loan_ordinary",
        "voices": [
            {"id": "V_BASS", "name_zh": "低音声部（和弦根音）",
             "kind": "loan_glock", "source": "loan_ordinary", "layer": 2,
             "gain": 0.5,
             "events": [
                 {"beat": 0.0, "midi": 60, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 4.0, "midi": 60, "dur_beats": 4.0, "velocity": 96},
                 {"beat": 8.0, "midi": 62, "dur_beats": 4.0, "velocity": 96},
                 {"beat": 12.0, "midi": 65, "dur_beats": 4.0, "velocity": 96},
             ]},
            {"id": "V_MID", "name_zh": "中声声部（和弦三音；故障抽件声）",
             "kind": "loan_glock", "source": "loan_ordinary", "layer": 2,
             "gain": 0.5,
             "drill_target": True,
             "events": [
                 {"beat": 1.0, "midi": 64, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 4.0, "midi": 64, "dur_beats": 4.0, "velocity": 96},
                 {"beat": 8.0, "midi": 65, "dur_beats": 4.0, "velocity": 96},
                 {"beat": 12.0, "midi": 69, "dur_beats": 4.0, "velocity": 96},
             ]},
            {"id": "V_HIGH", "name_zh": "高声部（和弦五音）",
             "kind": "loan_glock", "source": "loan_ordinary", "layer": 2,
             "gain": 0.5,
             "events": [
                 {"beat": 2.0, "midi": 67, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 4.0, "midi": 67, "dur_beats": 4.0, "velocity": 96},
                 {"beat": 8.0, "midi": 69, "dur_beats": 4.0, "velocity": 96},
                 {"beat": 12.0, "midi": 72, "dur_beats": 4.0, "velocity": 96},
             ]},
        ],
    }


def jia_short_score() -> dict:
    """甲的短谱：首段原调调用键全部实到；人声退场后的器乐段仅缺原调 G4(67)。

    首段 A（beat 0–8）：声乐跟唱指南 + 钟琴调用，用键 {60,62,64,65}，
    全部落在 60..65 授权域且真实到件，声乐员可按原调开唱。
    器乐段 B（beat 8–16，人声在 beat 8 退场）：原谱首音正是缺失的 67，
    其余 {63,64,65} 均到件 —— 全段只缺这一个原调音。
      - 路径 T（主交付）：按作曲方签准把整段 B 移低 2 半音，
        67→65、64→62、65→63、63→61，全部回到实到域，beat 8 为获准衔接拍。
      - 路径 O（备选）：维持原调，beat 8 的 67 由获准备琴 PREP-GLOCK-01 补响，
        须在校时测得的近半拍源时差上于 beat 8 做对齐修正。
    """
    return {
        "id": "JIA-SHORT-01",
        "title_zh": "甲的短谱（首段原调；人声后器乐段缺 G4）",
        "kind": "jia_short",
        "bpm": BPM,
        "beats_per_bar": 4,
        "duration_beats": 16.0,
        "license_id": "LIC-COMPOSER-JIA-TRANS-01",
        "material_basis": "loan_scope + prepared_glock",
        "rights": {
            "section_A": {"beats": [0.0, 8.0], "key_policy": "original",
                         "required_keys": [60, 62, 64, 65],
                         "all_arrived": True},
            "section_B": {"beats": [8.0, 16.0], "key_policy": "original_missing_one",
                         "original_keys": [67, 64, 65, 63],
                         "missing_original_midi": 67,
                         "approved_whole_transpose_semitones": -2,
                         "transposed_keys": [65, 62, 63, 61],
                         "allowed_transition_beats": [8.0],
                         "prepared_fill_midi": 67},
        },
        "voices": [
            {"id": "VOCAL_GUIDE", "name_zh": "声乐员跟唱指导音（合成指南，非真人录音）",
             "kind": "vocal_guide_synth", "source": "loan_scope", "layer": 2,
             "gain": 0.42, "section": "A",
             "events": [
                 {"beat": 0.0, "midi": 60, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 1.0, "midi": 64, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 2.0, "midi": 65, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 3.0, "midi": 64, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 4.0, "midi": 62, "dur_beats": 2.0, "velocity": 96},
                 {"beat": 6.0, "midi": 64, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 7.0, "midi": 65, "dur_beats": 1.0, "velocity": 96},
             ]},
            {"id": "GLOCK_CALL", "name_zh": "钟琴首段原调调用声",
             "kind": "loan_glock", "source": "loan_scope", "layer": 2,
             "gain": 0.5, "section": "A",
             "events": [
                 {"beat": 0.0, "midi": 60, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 2.0, "midi": 65, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 4.0, "midi": 62, "dur_beats": 2.0, "velocity": 96},
                 {"beat": 6.0, "midi": 64, "dur_beats": 1.0, "velocity": 96},
             ]},
            {"id": "GLOCK_INSTR_B", "name_zh": "人声退场后的器乐段（缺原调 G4）",
             "kind": "loan_glock", "source": "loan_scope", "layer": 2,
             "gain": 0.55, "section": "B",
             "events": [
                 # beat 8：段首衔接拍，原谱 67(G4) 是唯一未到原调音
                 {"beat": 8.0, "midi": 67, "dur_beats": 2.0, "velocity": 96,
                  "transition_entry": True, "missing_original": True,
                  "prepared_source": "prepared_glock"},
                 {"beat": 10.0, "midi": 64, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 11.0, "midi": 65, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 12.0, "midi": 64, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 13.0, "midi": 63, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 14.0, "midi": 65, "dur_beats": 2.0, "velocity": 96},
             ]},
        ],
    }


def yi_dual_piano_score() -> dict:
    """乙的一项双琴演练：与甲的校时共用唯一一次校时场。"""
    return {
        "id": "YI-DUAL-PIANO-01",
        "title_zh": "乙的双琴演练（同场唯一校时项）",
        "kind": "dual_piano_rehearsal",
        "bpm": BPM,
        "beats_per_bar": 4,
        "duration_beats": 8.0,
        "license_id": "LIC-YI-REHEARSAL-01",
        "material_basis": "venue_piano_rig",
        "shared_calibration_slot": "SLOT-CALIB-20261205-1900",
        "voices": [
            {"id": "PIANO_I", "name_zh": "乙·钢琴 I",
             "kind": "venue_piano", "source": "venue_piano", "gain": 0.5,
             "events": [
                 {"beat": 0.0, "midi": 60, "dur_beats": 1.0, "velocity": 88},
                 {"beat": 1.0, "midi": 64, "dur_beats": 1.0, "velocity": 88},
                 {"beat": 2.0, "midi": 67, "dur_beats": 1.0, "velocity": 88},
                 {"beat": 3.0, "midi": 72, "dur_beats": 1.0, "velocity": 88},
                 {"beat": 4.0, "midi": 67, "dur_beats": 2.0, "velocity": 88},
                 {"beat": 6.0, "midi": 64, "dur_beats": 2.0, "velocity": 88},
             ]},
            {"id": "PIANO_II", "name_zh": "乙·钢琴 II",
             "kind": "venue_piano", "source": "venue_piano", "gain": 0.45,
             "events": [
                 {"beat": 0.0, "midi": 72, "dur_beats": 1.0, "velocity": 80},
                 {"beat": 2.0, "midi": 72, "dur_beats": 1.0, "velocity": 80},
                 {"beat": 4.0, "midi": 67, "dur_beats": 2.0, "velocity": 80},
                 {"beat": 6.0, "midi": 65, "dur_beats": 2.0, "velocity": 80},
             ]},
        ],
    }


def bing_original_only_score() -> dict:
    """另带的短谱：只准原调、无获准过渡点。

    阻塞是双重的、且都可证据化：
      1) 材料：beat 4 的 76(E5) 不在 60..65 授权包、不在照旧普通音域
         （76 是工厂留厂保留音）、也不在获准备琴/场地钢琴已登记声片内；
      2) 时差/许可：它要把 loan_scope 与 venue_piano 两个源合在一起，
         实测近半拍偏差远超 50ms 容差，而许可禁止移调、禁止网格重对齐、
         allowed_transition_beats 为空 —— 没有任何获准位置可以修正。
    => 不能凑出合规齐声部：入口拒办 + 约下一档；不产生任何播放音频。
    """
    return {
        "id": "BING-ORIG-ONLY-01",
        "title_zh": "丙的短谱（只准原调·无获准过渡点）",
        "kind": "original_only_short",
        "bpm": BPM,
        "beats_per_bar": 4,
        "duration_beats": 8.0,
        "license_id": "LIC-COMPOSER-BING-ORIG-01",
        "material_basis": "loan_scope + venue_piano",
        "rights": {
            "key_policy": "original_only",
            "transpose_allowed": False,
            "allowed_transition_beats": [],
            "time_align_allowed": False,
            "ensemble_use_as_written": True,
        },
        "voices": [
            {"id": "BING_GLOCK", "name_zh": "丙·钟琴声部",
             "kind": "loan_glock", "source": "loan_scope", "layer": 2,
             "gain": 0.5,
             "events": [
                 {"beat": 0.0, "midi": 60, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 1.0, "midi": 64, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 2.0, "midi": 65, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 4.0, "midi": 64, "dur_beats": 1.0, "velocity": 96},
                 {"beat": 6.0, "midi": 65, "dur_beats": 1.0, "velocity": 96},
             ]},
            {"id": "BING_PIANO", "name_zh": "丙·场地钢琴声部（含未到件 E5=76）",
             "kind": "venue_piano", "source": "venue_piano", "gain": 0.5,
             "events": [
                 {"beat": 0.0, "midi": 72, "dur_beats": 1.0, "velocity": 88},
                 {"beat": 1.0, "midi": 67, "dur_beats": 1.0, "velocity": 88},
                 {"beat": 2.0, "midi": 64, "dur_beats": 1.0, "velocity": 88},
                 {"beat": 4.0, "midi": 76, "dur_beats": 1.0, "velocity": 88,
                  "required_but_unadmitted": True},
                 {"beat": 6.0, "midi": 72, "dur_beats": 1.0, "velocity": 88},
             ]},
        ],
    }


def calibration_probes() -> dict:
    """校时探针序列：同一节奏在三个真实声源上的实到声片。"""
    return {
        "bpm": BPM,
        "fixture_drift_beats": FIXTURE_SOURCE_DRIFT_BEATS,
        "probes": [
            {"id": "PROBE_G", "source": "loan_scope",
             "file": "calib/probe_glock_grid.wav",
             "seq": [60, 64, 65, 64], "beats": [0.0, 1.0, 2.0, 3.0],
             "clock_offset_beats": 0.0, "role": "借包钟琴网格（基准源）"},
            {"id": "PROBE_B", "source": "prepared_glock",
             "file": "calib/probe_prepared_grid.wav",
             "seq": [60, 64, 67, 64], "beats": [0.0, 1.0, 2.0, 3.0],
             "clock_offset_beats": FIXTURE_SOURCE_DRIFT_BEATS,
             "role": "获准备琴声源（甲路径 O 的衔接源）"},
            {"id": "PROBE_Y", "source": "venue_piano",
             "file": "calib/probe_venue_grid.wav",
             "seq": [60, 64, 65, 64], "beats": [0.0, 1.0, 2.0, 3.0],
             "clock_offset_beats": FIXTURE_SOURCE_DRIFT_BEATS,
             "role": "乙双琴/场地键盘时钟（同场校时）"},
        ],
    }


def stage_licenses() -> list[dict]:
    ts = now_iso()
    jia = {
        "license_id": "LIC-COMPOSER-JIA-TRANS-01",
        "doc_type": "composer_permission",
        "party": "甲的短谱作曲方（著作权人）",
        "score_id": "JIA-SHORT-01",
        "received_at": ts,
        "granted_uses": ["practice_render", "ensemble_rehearsal", "whole_section_transposition"],
        "whole_section_transposition_allowed": True,
        "approved_transpose_semitones": -2,
        "section_scope": "仅人声退场后的器乐段 B（beat>=8）；首段 A 维持原调",
        "allowed_transition_beats": [8.0],
        "ensemble_use_allowed": True,
        "conditions": ["移调只在 beat 8 许可衔接点切入", "不得使用授权范围外的借包原采样"],
        "signed_by": "作曲方（离线哈希封签）",
    }
    jia["signature_sha256"] = seal(jia)

    bing = {
        "license_id": "LIC-COMPOSER-BING-ORIG-01",
        "doc_type": "composer_permission",
        "party": "丙的短谱作曲方（著作权人）",
        "score_id": "BING-ORIG-ONLY-01",
        "received_at": ts,
        "granted_uses": ["practice_render_as_written", "ensemble_as_written"],
        "key_policy": "original_only",
        "transpose_allowed": False,
        "allowed_transition_beats": [],
        "time_align_allowed": False,
        "ensemble_use_allowed": True,
        "conditions": ["只准原调", "无任何获准过渡点", "禁止移调与网格重对齐"],
        "signed_by": "作曲方（离线哈希封签）",
    }
    bing["signature_sha256"] = seal(bing)

    ordinary = {
        "license_id": "LIC-CLASS-ORDINARY-01",
        "doc_type": "class_approval",
        "party": "练习班教务 + 合奏台值班",
        "score_id": "ORD-CLASS-01",
        "received_at": ts,
        "granted_uses": ["ordinary_class", "practice_render"],
        "voices_complete_required": True,
        "approved": True,
        "basis_package": "loan_ordinary（完整普通音域照旧交付）",
        "signed_by": "练习班教务（离线哈希封签）",
    }
    ordinary["signature_sha256"] = seal(ordinary)

    yi = {
        "license_id": "LIC-YI-REHEARSAL-01",
        "doc_type": "rehearsal_approval",
        "party": "乙（双琴演练方）+ 合奏台",
        "score_id": "YI-DUAL-PIANO-01",
        "received_at": ts,
        "granted_uses": ["dual_piano_rehearsal", "shared_calibration"],
        "shared_calibration_slot": "SLOT-CALIB-20261205-1900",
        "approved": True,
    }
    yi["signature_sha256"] = seal(yi)

    prep = {
        "approval_id": "APPROVE-PREP-20261205-01",
        "doc_type": "prepared_instrument_approval",
        "instrument_id": "PREP-GLOCK-01",
        "name_zh": "获准备琴（场地备用钟琴）",
        "approved_by": "合奏台场地管理",
        "approved_at": ts,
        "material_dir": "sources/prepared_glock",
        "keys_midi": [60, 64, 67],
        "is_borrowed_loan_item": False,
        "authorized_use": ["JIA-SHORT-01:section_B:beat8:fill_original_67"],
        "note": "场地自有获批准备用琴；其 67(G4) 声片用于甲路径 O 维持原调补缺音。",
    }
    prep["seal_sha256"] = seal(prep)

    slot_main = {
        "slot_id": "SLOT-MAIN-20261205-2000",
        "doc_type": "slot_lock",
        "scheduled_local": "2026-12-05T20:00:00+08:00/2026-12-05T20:30:00+08:00",
        "kind": "ensemble_performance",
        "status": "locked",
        "locked_at": ts,
        "lock_scope": ["venue_gate", "device_time", "score_kit"],
        "lock_token_sha256": seal({"slot_id": "SLOT-MAIN-20261205-2000",
                                   "date": "2026-12-05", "window": "20:00-20:30"}),
    }
    return [jia, bing, ordinary, yi, prep, slot_main]


def all_scores() -> list[dict]:
    return [ordinary_class_score(), jia_short_score(),
            yi_dual_piano_score(), bing_original_only_score()]
