"""时间线混缩：把“实际到件且哈希可验”的声片按拍位摆到同一时间轴。

- 所有声源采样率均为 32kHz 单声道；
- 每个事件的放置时刻 = 谱面拍位 × 拍长 + 该声源实测时钟偏移（对齐修正）；
- 解析器对借包走 manifest 白名单 + SHA-256 校验，对场地源走登记注册表；
- 故障注入时目标件抛 MissingArrival，渲染器可收集缺声并继续，产出“缺声证据”。
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from glock.dsp import read_wav, write_wav
from glock.tuning import note_name

from .errors import MissingArrival, EnsembleError
from .materials import sha256_file
from .scores import SR


@dataclass
class ResolvedMaterial:
    item_id: str
    source: str
    midi: int
    layer: int | None
    path: Path
    sr: int
    samples: list[float]
    sha256: str
    rel: str


class MaterialResolver:
    """按 source/midi/layer 解析真实到件；可注入“名录有、未到段”故障。"""

    LOAN_DIRS = {"loan_scope": "scoped_route_a",
                 "loan_ordinary": "ordinary_route_a"}

    def __init__(self, out_dir: str | Path,
                 fault_item_id: str | None = None,
                 arrival_status: dict[str, bool] | None = None,
                 verify_hash: bool = True):
        self.out = Path(out_dir)
        self.fault_item_id = fault_item_id
        self.arrival_status = arrival_status or {}
        self.verify_hash = verify_hash
        self._cache: dict[str, ResolvedMaterial] = {}
        self._manifests = {}
        for src, sub in self.LOAN_DIRS.items():
            self._manifests[src] = json.loads(
                (self.out / "loans" / sub / "manifest.json").read_text(
                    encoding="utf-8"))
        self._registries = {}
        for src, rel in [("prepared_glock", "sources/prepared_glock/registry.json"),
                         ("venue_piano", "sources/venue_keyboard/registry.json")]:
            self._registries[src] = json.loads(
                (self.out / rel).read_text(encoding="utf-8"))

    @staticmethod
    def item_id(source: str, midi: int, layer: int | None) -> str:
        if source in MaterialResolver.LOAN_DIRS:
            return f"ARR-{source}-{midi}-L{layer}"
        return f"ARR-{source}-{midi}"

    def resolve(self, source: str, midi: int,
                layer: int | None = 2) -> ResolvedMaterial:
        item_id = self.item_id(source, midi, layer)
        if item_id in self._cache:
            return self._cache[item_id]
        if self.fault_item_id == item_id:
            raise MissingArrival(item_id, "故障注入：名录在册但该段未实际到件")
        if item_id in self.arrival_status and not self.arrival_status[item_id]:
            raise MissingArrival(item_id, "到件台账标记 catalog_only")

        if source in self.LOAN_DIRS:
            man = self._manifests[source]
            try:
                layer_entry = man["notes"][str(midi)]["layers"][str(layer)]
            except KeyError as e:
                raise MissingArrival(item_id,
                                     f"授权清单无此键/层: midi={midi} layer={layer}") from e
            rel = layer_entry["file"]
            want_sha = man["hashes"][rel]
            path = self.out / "loans" / self.LOAN_DIRS[source] / rel
        elif source in self._registries:
            reg = self._registries[source]
            try:
                fentry = reg["files"][str(midi)]
            except KeyError as e:
                raise MissingArrival(item_id,
                                     f"场地声源登记无此键: {source} midi={midi}") from e
            rel = fentry["file"]
            want_sha = fentry["sha256"]
            path = self.out / rel
        else:
            raise EnsembleError(f"未知声源: {source}")

        if not path.exists():
            raise MissingArrival(item_id, f"磁盘文件不存在: {path}")
        if self.verify_hash and sha256_file(path) != want_sha:
            raise EnsembleError(f"哈希校验失败，材料可能被篡改: {rel}")
        sr, samples = read_wav(str(path))
        if sr != SR:
            raise EnsembleError(f"采样率不一致 {rel}: {sr} != {SR}")
        mat = ResolvedMaterial(item_id, source, midi, layer, path, sr,
                                samples, want_sha, rel)
        self._cache[item_id] = mat
        return mat


def _mix_into(master: list[float], samples: list[float], pos: int,
              gain: float) -> None:
    n = min(len(samples), len(master) - pos)
    if n <= 0:
        return
    for i in range(n):
        master[pos + i] += samples[i] * gain


def _normalize(master: list[float], target_peak: float = 0.92) -> dict:
    peak = max((abs(v) for v in master), default=0.0)
    if peak <= 1e-9:
        return {"peak_before": peak, "norm_gain": 0.0}
    gain = min(1.0, target_peak / peak)
    if gain != 1.0:
        for i in range(len(master)):
            master[i] *= gain
    return {"peak_before": round(peak, 6), "norm_gain": round(gain, 4),
            "peak_after": round(min(peak * gain, 1.0), 6)}


def render_score(score: dict, resolver: MaterialResolver, out_wav: str | Path,
                 *, transpose_voice: dict[str, int] | None = None,
                 clock_offsets_s: dict[str, float] | None = None,
                 use_prepared_fill: bool = False,
                 tail_s: float = 1.8, master_gain: float = 0.5,
                 collect_missing: bool = True,
                 extra_tag: str = "") -> dict:
    """渲染一份谱件为可播放 WAV，并返回 cue 表（含每声入口拍）。"""
    transpose_voice = transpose_voice or {}
    clock_offsets_s = clock_offsets_s or {}
    beat_s = 60.0 / score["bpm"]
    total_s = score["duration_beats"] * beat_s + tail_s
    master = [0.0] * int(total_s * SR)

    cues: list[dict] = []
    missing: list[dict] = []
    cue_seq = 0
    for voice in score["voices"]:
        vgain = float(voice.get("gain", 0.5)) * master_gain / 0.5
        for ei, ev in enumerate(voice["events"]):
            cue_seq += 1
            midi = int(ev["midi"])
            if voice["id"] in transpose_voice:
                midi += int(transpose_voice[voice["id"]])
            source = voice["source"]
            if use_prepared_fill and ev.get("prepared_source"):
                source = ev["prepared_source"]
            layer = int(ev.get("layer", voice.get("layer", 2)))
            offset_s = float(clock_offsets_s.get(source, 0.0))
            start_grid_s = float(ev["beat"]) * beat_s
            start_s = start_grid_s + offset_s
            cue_base = {
                "cue_id": f"{voice['id']}#{ei}",
                "cue_index": cue_seq,
                "voice_id": voice["id"],
                "voice_name_zh": voice.get("name_zh", voice["id"]),
                "event_index": ei,
                "beat": ev["beat"],
                "start_grid_s": round(start_grid_s, 4),
                "source_clock_offset_s": round(offset_s, 4),
                "start_s_placement": round(start_s, 4),
                "midi_delivered": midi,
                "note_name": note_name(midi),
                "dur_beats": ev.get("dur_beats", 1.0),
                "velocity": ev.get("velocity", 96),
                "source": source,
                "layer": layer,
                "section": ev.get("section", voice.get("section", "")),
                "transition_entry": bool(ev.get("transition_entry", False)),
                "extra_tag": extra_tag,
            }
            try:
                mat = resolver.resolve(source, midi, layer)
            except MissingArrival as e:
                missing.append({**cue_base, "item_id": e.item_id,
                                "reason": str(e)})
                if not collect_missing:
                    raise
                continue
            pos = int(round(start_s * SR))
            _mix_into(master, mat.samples, pos, vgain)
            cues.append({**cue_base, "item_id": mat.item_id,
                         "material_file": mat.rel, "sha256": mat.sha256,
                         "placed_sample": pos})

    norm = _normalize(master)
    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    write_wav(str(out_wav), SR, master)

    first_entries = {}
    for c in cues:
        vid = c["voice_id"]
        if vid not in first_entries or c["beat"] < first_entries[vid]["beat"]:
            first_entries[vid] = {"beat": c["beat"],
                                  "start_s": c["start_s_placement"],
                                  "cue_id": c["cue_id"],
                                  "note_name": c["note_name"]}
    sheet = {
        "score_id": score["id"], "score_title_zh": score["title_zh"],
        "bpm": score["bpm"], "beat_s": round(beat_s, 4),
        "out_wav": str(out_wav),
        "out_rel": _rel_out(out_wav),
        "sr": SR,
        "duration_s": round(len(master) / SR, 4),
        "normalization": norm,
        "clock_offsets_s": clock_offsets_s,
        "transpose_voice": transpose_voice,
        "use_prepared_fill": use_prepared_fill,
        "voice_first_entry": first_entries,
        "cues": cues,
        "missing_cues": missing,
        "assembly_complete": not missing,
    }
    return sheet


def render_probe(probe: dict, resolver: MaterialResolver, out_wav: str | Path,
                 tail_s: float = 0.9) -> dict:
    """渲染校时探针：同一节奏序列在某声源上按其时钟偏移摆放。"""
    bpm = float(probe.get("bpm", 100.0))
    beat_s = 60.0 / bpm
    drift_s = float(probe.get("clock_offset_beats", 0.0)) * beat_s
    tracks = [{
        "id": "PROBE_VOICE", "name_zh": probe["id"], "gain": 0.6,
        "source": probe["source"], "layer": 2,
        "events": [{"beat": b + probe.get("clock_offset_beats", 0.0),
                    "midi": m, "dur_beats": 0.9, "velocity": 96}
                   for b, m in zip(probe["beats"], probe["seq"])],
    }]
    fake_score = {"id": probe["id"], "title_zh": probe.get("role", probe["id"]),
                  "bpm": bpm,
                  "duration_beats": max(probe["beats"]) + 1.0,
                  "voices": tracks}
    sheet = render_score(fake_score, resolver, out_wav, tail_s=tail_s,
                         master_gain=0.6, collect_missing=False,
                         extra_tag=probe["id"])
    sheet["probe_id"] = probe["id"]
    sheet["nominal_drift_s"] = round(drift_s, 4)
    return sheet


def write_cue_sheet(sheet: dict, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(sheet, ensure_ascii=False, indent=2,
                            sort_keys=True), encoding="utf-8")
    return p


def _rel_out(path: Path) -> str:
    try:
        return str(path.relative_to(Path.cwd()))
    except ValueError:
        return str(path)
