"""交件审计：用普通 WAV 读器 + Goertzel 逐 cue 核“究竟可听到何处”。

对 cue 表中每个事件，在其放置起点附近开 0.35s 窗，测目标音高的 Goertzel
幅度与一个非谐和控制频的信噪比，并用起振检测找最近实测起振时刻。
另给整段可闻能量区间（active regions），回答“交件能听到哪里”。
"""
from __future__ import annotations

import json
from pathlib import Path

from glock.dsp import goertzel, read_wav
from glock.tuning import Temperament

from .timing import detect_onsets

AUD_MAG_MIN = 0.012        # 目标频 Goertzel 幅度下限（本合成链实测：到件 cue ≥0.029，缺件位置 ≤0.001）
AUD_SNR_DB_MIN = 10.0      # 目标频相对谱底噪中位数的信噪比
WINDOW_S = 0.35
# 谱底噪控制频的倍率：避开目标基频及其整数泛音，也避开常用三和弦的 3:2(×1.5)
# 等简单音程（在和弦合奏里 ×1.5 常正好是另一个声部）。
FLOOR_RATIOS = [0.53, 0.67, 0.83, 1.13, 1.31, 1.67, 2.13, 2.41]


def active_regions(x: list[float], sr: int, frame: int = 256,
                   rel_thresh: float = 0.02, abs_floor: float = 0.01,
                   merge_gap_s: float = 0.12) -> list[dict]:
    """把帧 RMS 高于阈值的相邻帧合并为可闻区间。"""
    n = len(x) // frame
    env = []
    for i in range(n):
        seg = x[i * frame:(i + 1) * frame]
        env.append(sum(v * v for v in seg) ** 0.5 / frame ** 0.5)
    peak = max(env) if env else 0.0
    thresh = max(abs_floor, rel_thresh * peak)
    frame_s = frame / sr
    regions: list[dict] = []
    cur = None
    for i, e in enumerate(env):
        t0 = i * frame_s
        if e >= thresh:
            if cur is None:
                cur = {"start_s": round(t0, 3), "end_s": round(t0 + frame_s, 3),
                       "peak_rms": round(e, 4)}
            else:
                cur["end_s"] = round(t0 + frame_s, 3)
                cur["peak_rms"] = max(cur["peak_rms"], round(e, 4))
        else:
            if cur is not None:
                regions.append(cur)
                cur = None
    if cur is not None:
        regions.append(cur)
    # 合并小间隙
    merged: list[dict] = []
    for r in regions:
        if merged and r["start_s"] - merged[-1]["end_s"] <= merge_gap_s:
            merged[-1]["end_s"] = r["end_s"]
            merged[-1]["peak_rms"] = max(merged[-1]["peak_rms"], r["peak_rms"])
        else:
            merged.append(dict(r))
    for r in merged:
        r["duration_s"] = round(r["end_s"] - r["start_s"], 3)
    return merged


def audit_cue_sheet(wav_path: str | Path, cue_sheet: dict,
                    tol_onset_s: float = 0.12) -> dict:
    """对一份渲染成品的全部 cue 做可听性 + 入口时刻核验。

    已渲染 cue 与“应到但缺失”的 cue 都逐点核验：缺件位置的目标频应测不到
    能量，从而把故障演练的“缺声”变成可复核的声学证据。
    """
    sr, x = read_wav(str(wav_path))
    equal = Temperament.preset("equal")
    onsets = detect_onsets(x, sr)
    expected = list(cue_sheet.get("cues", []))
    for m in cue_sheet.get("missing_cues", []):
        expected.append({**m, "material_present": False})
    results = []
    audible_count = 0
    for c in expected:
        material_present = c.get("material_present", True)
        f_target = equal.target_hz(int(c["midi_delivered"]))
        t0 = max(0.0, float(c["start_s_placement"]))
        i0 = int(t0 * sr)
        nwin = int(WINDOW_S * sr)
        seg = x[i0:i0 + nwin]
        mag_t, _ = goertzel(seg, f_target, sr)
        floor_mags = []
        for ratio in FLOOR_RATIOS:
            mf, _ = goertzel(seg, f_target * ratio, sr)
            floor_mags.append(mf)
        floor_med = sorted(floor_mags)[len(floor_mags) // 2]
        snr = 20.0 * _log10(mag_t / max(floor_med, 1e-9))
        near = min(onsets, key=lambda t: abs(t - t0)) if onsets else None
        onset_err = (round(near - t0, 4) if near is not None else None)
        onset_match = (onset_err is not None
                       and abs(onset_err) <= tol_onset_s)
        audible = (material_present and mag_t >= AUD_MAG_MIN
                   and snr >= AUD_SNR_DB_MIN)
        if audible:
            audible_count += 1
        results.append({
            "cue_id": c["cue_id"], "voice_id": c["voice_id"],
            "voice_name_zh": c["voice_name_zh"], "beat": c["beat"],
            "placement_s": c["start_s_placement"],
            "midi": c["midi_delivered"], "note_name": c["note_name"],
            "target_hz": round(f_target, 2),
            "target_mag": round(mag_t, 5),
            "floor_median_mag": round(floor_med, 5),
            "snr_floor_db": round(snr, 1),
            "measured_onset_s": round(near, 4) if near is not None else None,
            "onset_error_s": onset_err,
            "onset_within_tol": onset_match,
            "material_present": material_present,
            "audible": audible,
            "source": c["source"], "item_id": c.get("item_id"),
            "missing_reason": c.get("reason"),
        })
    rms_all = (sum(v * v for v in x) / max(1, len(x))) ** 0.5
    return {
        "wav": str(wav_path),
        "sr": sr,
        "duration_s": round(len(x) / sr, 4),
        "rms": round(rms_all, 5),
        "n_cues": len(results),
        "n_rendered_cues": len(cue_sheet.get("cues", [])),
        "n_missing_cues": len(cue_sheet.get("missing_cues", [])),
        "n_audible": audible_count,
        "all_cues_audible": audible_count == len(results) and len(results) > 0,
        "detected_onsets_s": [round(t, 4) for t in onsets],
        "active_regions": active_regions(x, sr),
        "cues_audit": results,
        "missing_cues_in_sheet": cue_sheet.get("missing_cues", []),
    }


def write_audit(audit: dict, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(audit, ensure_ascii=False, indent=2,
                            sort_keys=True), encoding="utf-8")
    return p


def _log10(v: float) -> float:
    import math
    return math.log10(max(v, 1e-12))
