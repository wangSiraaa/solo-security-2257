"""谱件合规装配评估：在渲染前判断能否在授权范围内凑齐齐声部。

两类阻塞分别取证：
  material  ：某个事件的 (source, midi, layer) 无法从已登记到件解析；
  sync_rights：跨声源实测时差超出连续声部容差，而谱件许可不允许对齐/过渡。
"""
from __future__ import annotations

from .errors import MissingArrival
from .render import MaterialResolver
from .scores import CONTINUOUS_VOICE_TOL_S


def assess_assembly(score: dict, resolver: MaterialResolver,
                     drift_between_sources: dict[str, float] | None = None,
                     tol_s: float = CONTINUOUS_VOICE_TOL_S) -> dict:
    """返回结构化装配评估；不抛异常，阻塞原因全部落证据。"""
    material_blockers: list[dict] = []
    used_sources: dict[str, list[str]] = {}
    for voice in score["voices"]:
        for ei, ev in enumerate(voice["events"]):
            source = voice["source"]
            midi = int(ev["midi"])
            layer = int(ev.get("layer", voice.get("layer", 2)))
            used_sources.setdefault(source, []).append(
                f"{voice['id']}#{ei}:midi{midi}")
            try:
                resolver.resolve(source, midi, layer)
            except MissingArrival as e:
                material_blockers.append({
                    "voice_id": voice["id"], "event_index": ei,
                    "beat": ev["beat"], "source": source, "midi": midi,
                    "item_id": e.item_id, "reason": str(e),
                    "note": "名录/谱面需要该音，但授权到件中没有可播放字节"})
            except Exception as e:  # 哈希/采样率等同样视为不可装配
                material_blockers.append({
                    "voice_id": voice["id"], "event_index": ei,
                    "beat": ev["beat"], "source": source, "midi": midi,
                    "item_id": MaterialResolver.item_id(source, midi, layer),
                    "reason": f"{type(e).__name__}: {e}"})

    rights = score.get("rights", {})
    align_allowed = bool(rights.get("time_align_allowed", False))
    transition_beats = rights.get("allowed_transition_beats", []) or []
    sync_blockers: list[dict] = []
    drift_evidence = {}
    for pair, drift_s in (drift_between_sources or {}).items():
        drift_evidence[pair] = {"measured_drift_s": drift_s,
                               "abs_exceeds_tol": abs(drift_s) > tol_s,
                               "tol_s": tol_s}
        if abs(drift_s) > tol_s and not align_allowed and not transition_beats:
            sync_blockers.append({
                "source_pair": pair,
                "measured_drift_s": drift_s,
                "tolerance_s": tol_s,
                "time_align_allowed": align_allowed,
                "allowed_transition_beats": transition_beats,
                "reason": (f"两源实测时差 {drift_s:+.3f}s（近半拍）超过 "
                           f"±{tol_s*1000:.0f}ms 容差；该谱只准原调且无获准"
                           "过渡点/对齐许可，无法合规凑齐连续齐声部")})

    blockers = ([f"材料缺件: {b['item_id']}（{b['voice_id']} beat {b['beat']} "
                 f"midi {b['midi']}）" for b in material_blockers]
                + [f"时差不可修正: {b['source_pair']} Δ={b['measured_drift_s']:+.3f}s"
                   for b in sync_blockers])
    return {
        "score_id": score["id"],
        "assemblable": not blockers,
        "material_blockers": material_blockers,
        "sync_blockers": sync_blockers,
        "drift_evidence": drift_evidence,
        "used_sources": used_sources,
        "rights": rights,
        "blocker_count": len(blockers),
        "blockers": blockers,
        "decision_if_blocked": "refuse_at_entrance_or_next_slot; 禁止交付无权播放的音",
    }
