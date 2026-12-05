"""校时：从实到声片测各声源网格时差，决定连续声部容差与过渡拍。

不使用任何“标称时间”当作测量结果：探针/成品 WAV 都经 glock.dsp 读回，
用分帧 RMS 能量包络 + 起振点配对 + 包络互相关三种手段互相印证，
输出实测时差（秒/拍）。
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from glock.dsp import read_wav

from .scores import BEAT_S, CONTINUOUS_VOICE_TOL_S, ALIGNED_RESIDUAL_LIMIT_S


# ---------------- 包络与起振 ----------------

def rms_envelope(x: list[float], sr: int, frame: int = 256) -> list[float]:
    """分帧 RMS 包络（256 样本 @32kHz = 8ms 一帧）。"""
    n = len(x) // frame
    env = []
    for i in range(n):
        seg = x[i * frame:(i + 1) * frame]
        env.append(math.sqrt(sum(v * v for v in seg) / frame))
    return env


def _median(vals: list[float]) -> float:
    s = sorted(vals)
    n = len(s)
    if n == 0:
        return 0.0
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


def detect_onsets(x: list[float], sr: int, frame: int = 256,
                   min_gap_s: float = 0.08,
                   rel_thresh: float = 0.35,
                   flux_rel: float = 0.05,
                   local_ratio: float = 1.7,
                   abs_floor: float = 0.015) -> list[float]:
    """能量通量起振检测：返回起振时刻（秒）。

    三道门限抑制衰减尾音的相位起伏误报：
      1) 帧 RMS ≥ 相对全片段峰值的能量门（真实攻击帧约为尾音地板 3–5 倍）；
      2) 帧间正向跃升 ≥ 峰值的一定比例；
      3) 当前帧能量 ≥ 前 192ms 局部中位数的 local_ratio 倍（攻击是数量级跃升，
         尾音内的小幅波动通常 <1.5 倍）。
    随后沿上升沿定位局部最强帧并强制最小间隔；文件首帧的攻击也纳入。
    """
    env = rms_envelope(x, sr, frame)
    if not env:
        return []
    peak = max(env) or 1e-9
    energy_thresh = max(abs_floor, rel_thresh * peak)
    flux_thresh = flux_rel * peak
    frame_s = frame / sr
    min_gap_frames = max(1, int(min_gap_s / frame_s))
    onsets: list[float] = []
    i = 0
    while i < len(env):
        if i == 0:
            flux = env[0]
            local = 0.0
            contrast = 1e9
        else:
            flux = env[i] - env[i - 1]
            local = _median(env[max(0, i - 24):i])
            contrast = env[i] / max(local, abs_floor)
        if (env[i] >= energy_thresh and flux > flux_thresh
                and contrast >= local_ratio):
            # 沿上升沿找到本次攻击的局部最强帧（最多看 6 帧 ≈ 48ms）
            j = i
            while j + 1 < len(env) and env[j + 1] >= env[j] and j - i < 6:
                j += 1
            t = j * frame_s
            if not onsets or t - onsets[-1] >= min_gap_s:
                onsets.append(t)
            elif env[j] > env[max(0, int(onsets[-1] / frame_s))]:
                onsets[-1] = t  # 同一攻击窗内保留更强的帧
            i = j + min_gap_frames
        else:
            i += 1
    return onsets


def onsets_of_wav(path: str) -> tuple[int, list[float]]:
    sr, x = read_wav(str(path))
    return sr, detect_onsets(x, sr)


def matched_onset_drift(path_ref: str, path_other: str,
                         bpm: float = 100.0) -> dict:
    """对两条同节奏探针做按序起振配对，测 other 相对 ref 的时差。

    正值 = other 声源起振更晚（其时钟落后/播放偏移）。
    """
    sr_a, oa = onsets_of_wav(path_ref)
    sr_b, ob = onsets_of_wav(path_other)
    pairs = []
    n = min(len(oa), len(ob))
    deltas = [ob[i] - oa[i] for i in range(n)]
    for i in range(n):
        pairs.append({"index": i, "ref_onset_s": round(oa[i], 4),
                      "other_onset_s": round(ob[i], 4),
                      "delta_s": round(ob[i] - oa[i], 4)})
    if deltas:
        # 中位数对个别漏检/误检稳健
        ds = sorted(deltas)
        drift_s = ds[len(ds) // 2]
    else:
        drift_s = float("nan")
    return {
        "method": "onset_pair_median",
        "sr_ref": sr_a, "sr_other": sr_b,
        "ref_onsets_s": [round(t, 4) for t in oa],
        "other_onsets_s": [round(t, 4) for t in ob],
        "matched_pairs": pairs,
        "drift_s": round(drift_s, 4) if math.isfinite(drift_s) else None,
        "drift_beats": round(drift_s / (60.0 / bpm), 4)
        if math.isfinite(drift_s) else None,
    }


def envelope_xcorr_drift(path_ref: str, path_other: str,
                         max_lag_beats: float = 1.0,
                         bpm: float = 100.0, frame: int = 256) -> dict:
    """包络互相关佐证：在 ±1 拍内找包络平移峰值。"""
    sr_a, xa = read_wav(str(path_ref))
    sr_b, xb = read_wav(str(path_other))
    ea, eb = rms_envelope(xa, sr_a, frame), rms_envelope(xb, sr_b, frame)
    if not ea or not eb:
        return {"method": "envelope_xcorr", "drift_s": None}
    # 去均值并归一化，避免响度差异主导
    ma = sum(ea) / len(ea)
    mb = sum(eb) / len(eb)
    ea = [v - ma for v in ea]
    eb = [v - mb for v in eb]
    max_lag = int(max_lag_beats * (60.0 / bpm) / (frame / sr_a))
    best = (None, -1e18)
    for lag in range(-max_lag, max_lag + 1):
        # b 相对 a 平移 lag 帧：比较 ea[i] 与 eb[i+lag]
        lo = max(0, -lag)
        hi = min(len(ea), len(eb) - lag)
        if hi <= lo:
            continue
        c = sum(ea[i] * eb[i + lag] for i in range(lo, hi))
        if c > best[1]:
            best = (lag, c)
    lag_frames, corr = best
    drift_s = lag_frames * frame / sr_a
    return {"method": "envelope_xcorr", "lag_frames": lag_frames,
            "drift_s": round(drift_s, 4),
            "drift_beats": round(drift_s / (60.0 / bpm), 4),
            "correlation": round(corr, 1)}


@dataclass
class SyncDecision:
    tol_s: float
    raw_drift_s: float | None
    raw_drift_beats: float | None
    acceptable_without_correction: bool
    correction_s: float
    residual_limit_s: float
    policy: str


def decide_sync(raw_drift_s: float | None,
                tol_s: float = CONTINUOUS_VOICE_TOL_S) -> SyncDecision:
    """连续声部时差决策。

    容差取 50ms（约 1/12 拍 @100BPM）。未修正时差超过容差即不得直接齐奏；
    在获准过渡拍上施加 −实测时差 的对齐修正，修正后目标残差 ≤20ms。
    """
    if raw_drift_s is None or not math.isfinite(raw_drift_s):
        return SyncDecision(tol_s, None, None, False, 0.0,
                            ALIGNED_RESIDUAL_LIMIT_S,
                            "无法从实到声片测得时差 => 依据不足，按策略隔离该段，"
                            "不得声称已齐奏，需重新校时后再排")
    raw_abs = abs(raw_drift_s)
    if raw_abs <= tol_s:
        verdict = "在容差内，可直接齐"
    else:
        verdict = "远超容差，必须在许可过渡拍按实测值对齐修正"
    policy = (f"连续声部可接受时差 ±{tol_s*1000:.0f}ms；实测源差 "
              f"{raw_drift_s*1000:+.0f}ms（{raw_drift_s / BEAT_S:+.2f} 拍）{verdict}")
    return SyncDecision(
        tol_s=tol_s,
        raw_drift_s=round(raw_drift_s, 4),
        raw_drift_beats=round(raw_drift_s / BEAT_S, 4),
        acceptable_without_correction=raw_abs <= tol_s,
        correction_s=round(-raw_drift_s, 4),
        residual_limit_s=ALIGNED_RESIDUAL_LIMIT_S,
        policy=policy)


def assess_transition_beat(beat: float, license_beats: list[float],
                           slice_arrived: bool, measured_onset_s: float | None,
                           grid_onset_s: float, sync: SyncDecision) -> dict:
    """判定某个过渡拍是否“获准且随实到声片成立”。"""
    permitted = any(abs(b - beat) < 1e-6 for b in license_beats)
    measured_offset = None
    if measured_onset_s is not None:
        measured_offset = round(measured_onset_s - grid_onset_s, 4)
    return {
        "beat": beat,
        "grid_time_s": round(beat * BEAT_S, 4),
        "license_permits_transition": permitted,
        "slice_actually_arrived": slice_arrived,
        "measured_onset_s": measured_onset_s,
        "measured_offset_vs_grid_s": measured_offset,
        "sync_tolerance_s": sync.tol_s,
        "correction_to_apply_s": sync.correction_s if permitted else 0.0,
        "transition_valid": bool(permitted and slice_arrived),
        "note": ("过渡拍经许可且首声片实到，可在此衔接"
                 if permitted and slice_arrived
                 else "过渡拍未获许可或声片未到，不得在此衔接"),
    }
