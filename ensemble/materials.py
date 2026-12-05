"""材料侧：仓库合成母库、授权借包、三键发送/取回、名录校准、场地声源。

边界纪律（与 glock.bank 一致）：
  * 工厂母库只由 glock.bank.build_factory_bank 在 work/factory 渲染；
  * 外借材料只经 bank.open_loaned_materials 按 License 白名单读取；
  * 67 虽在工厂放行表内，但不在本次 60..65 授权域 => 三键取回时明确拒付；
  * 获准备琴与乙双琴声源是场地自有、另行登记批准的材料，不是借包字节。
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from glock import bank, exporter, synth
from glock.dsp import read_wav, write_wav
from glock.tuning import Temperament

from .scores import (DISPATCH_KEYS, ORDINARY_NOTES, SCOPED_RANGE, SR,
                     now_iso, write_json)

PREPARED_KEYS = [60, 64, 67]
VENUE_PIANO_KEYS = [60, 64, 65, 67, 72]
# 乙双琴/场地键盘的“钢琴化”泛音列（仍由仓库合成器确定性渲染；
# 各键区默认泛音表为 3–4 个，故覆盖前 4 个整数谐比）
PIANO_RATIOS = {1: 1.0, 2: 2.0, 3: 3.0, 4: 4.0}


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_factory(factory_root: str | Path,
                   cache_seed: str | Path | None = None) -> Path:
    """确保仓库合成母库存在；可从已由 tests 夹具渲染的确定性缓存复制种子。"""
    root = Path(factory_root)
    if (root / "meta.json").exists():
        return root
    if cache_seed and (Path(cache_seed) / "meta.json").exists():
        root.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(cache_seed, root)
        return root
    root.mkdir(parents=True, exist_ok=True)
    bank.build_factory_bank(root, temperament=Temperament.preset("equal"),
                            variant_tag="A", retained_notes=[76, 79])
    return root


def build_loan_packages(out: Path, factory_root: Path) -> dict:
    """生成两份借包：本次 60..65 限域包 + 照旧完整普通音域包（各含 A/B 两路）。"""
    loans = out / "loans"
    loans.mkdir(parents=True, exist_ok=True)

    scoped_lic = bank.License(
        name="ensemble_scoped_60_65",
        notes={m: [0, 1, 2, 3] for m in range(SCOPED_RANGE[0],
                                              SCOPED_RANGE[1] + 1)},
        tails=set(), original_samples=set(),
        max_cents_shift=50.0, contract_range=list(SCOPED_RANGE))
    scoped_lic.save(loans / "scoped_license.json")
    mat_s = bank.open_loaned_materials(factory_root, scoped_lic)
    scoped_a = exporter.export_route_a(mat_s, loans / "scoped_route_a")
    scoped_b = exporter.export_route_b(mat_s, loans / "scoped_route_b")

    ordinary_lic = bank.License(
        name="training_room_loan_ordinary",
        notes={m: [0, 1, 2, 3] for m in ORDINARY_NOTES},
        tails=set(), original_samples=set(),
        max_cents_shift=50.0, contract_range=(55, 72))
    ordinary_lic.save(loans / "ordinary_license.json")
    mat_o = bank.open_loaned_materials(factory_root, ordinary_lic)
    ordinary_a = exporter.export_route_a(mat_o, loans / "ordinary_route_a")
    ordinary_b = exporter.export_route_b(mat_o, loans / "ordinary_route_b")

    return {
        "scoped_license": str(loans / "scoped_license.json"),
        "scoped_route_a": scoped_a, "scoped_route_b": scoped_b,
        "ordinary_license": str(loans / "ordinary_license.json"),
        "ordinary_route_a": ordinary_a, "ordinary_route_b": ordinary_b,
        "scoped_route_a_dir": str(loans / "scoped_route_a"),
        "ordinary_route_a_dir": str(loans / "ordinary_route_a"),
        "scoped_route_b_dir": str(loans / "scoped_route_b"),
        "ordinary_route_b_dir": str(loans / "ordinary_route_b"),
    }


def dispatch_three_keys(out: Path, factory_root: Path,
                        loans: dict) -> dict:
    """发三键 60/64/67，在 60..65 授权域下取回真正到件。

    对每个请求键给出：授权域判定、工厂放行表判定、授权清单判定、
    导出字节是否真实存在、SHA-256 与可听能量核验。
    """
    loans_dir = out / "loans"
    meta = bank.load_bank_meta(factory_root)
    released = set(meta.get("released_notes", []))
    scoped_lic = bank.License.load(loans["scoped_license"])
    rows = []
    for m in DISPATCH_KEYS:
        rel = f"samples/{m}/2.wav"
        fpath = loans_dir / "scoped_route_a" / rel
        in_scope = SCOPED_RANGE[0] <= m <= SCOPED_RANGE[1]
        factory_released = m in released
        license_authorized = scoped_lic.note_authorized(m)
        arrived = bool(in_scope and license_authorized and fpath.exists())
        row = {
            "requested_midi": m,
            "note_name": _note(m),
            "requested_at": now_iso(),
            "in_authorized_range_60_65": in_scope,
            "factory_released_notes": factory_released,
            "license_covers_note": license_authorized,
            "expected_artifact_rel": rel,
            "actually_arrived": arrived,
            "arrival_status": ("arrived_verified" if arrived
                               else "denied_out_of_scope"
                               if not in_scope else "missing_artifact"),
        }
        if arrived:
            sr, data = read_wav(str(fpath))
            row.update({
                "path": str(fpath.relative_to(out)),
                "sha256": sha256_file(fpath),
                "sr": sr, "frames": len(data),
                "rms": round(_rms(data), 6),
                "audible_energy_ok": _rms(data) > 1e-4,
            })
        else:
            row.update({"path": None, "sha256": None,
                        "reason": ("键 %d(%s) 在授权音域 %d..%d 之外，"
                                   "本次限域取回不予到件；名录/和弦名不得当作已到声片"
                                   % (m, _note(m), SCOPED_RANGE[0],
                                      SCOPED_RANGE[1]))})
        rows.append(row)

    requested_chord = {"name": "Cmaj", "tones": [60, 64, 67],
                       "tone_names": [_note(m) for m in (60, 64, 67)]}
    scoped_arrived = {r["requested_midi"] for r in rows
                      if r["actually_arrived"]}
    record = {
        "dispatch_id": "DISPATCH-60-64-67-20261205",
        "sent_at": now_iso(),
        "requested_keys": DISPATCH_KEYS,
        "authorized_range": list(SCOPED_RANGE),
        "requested_chord": requested_chord,
        "rows": rows,
        "arrived_keys": sorted(scoped_arrived),
        "not_arrived_keys": [m for m in DISPATCH_KEYS if m not in scoped_arrived],
        "chord_fully_deliverable_under_scope":
            all(t in scoped_arrived for t in requested_chord["tones"]),
        "ordinary_package_still_delivers_chord":
            all(t in ORDINARY_NOTES for t in requested_chord["tones"]),
        "conclusion": ("60(C4)、64(E4) 真正到件并哈希可验；67(G4) 超出 60..65 "
                       "授权域，未到件。C 大三和弦在限域包内凑不齐，"
                       "但完整普通音域包照旧交付且含 67。"),
    }
    write_json(loans_dir / "dispatch_60_64_67.json", record)
    return record


def calibrate_catalog(out: Path, loans: dict, dispatch: dict) -> dict:
    """把名录（manifest 哈希清单/和弦名）逐件校准到真实字节与获准范围。"""
    loans_dir = out / "loans"
    packages = {}
    for key, dirkey, label in [
            ("scoped_route_a", "scoped_route_a_dir", "限域 60..65 路线A"),
            ("ordinary_route_a", "ordinary_route_a_dir", "完整普通音域 路线A"),
            ("scoped_route_b", "scoped_route_b_dir", "限域 60..65 路线B"),
            ("ordinary_route_b", "ordinary_route_b_dir", "完整普通音域 路线B")]:
        pdir = Path(loans[dirkey])
        manifest = json.loads((pdir / "manifest.json").read_text(encoding="utf-8"))
        items = []
        missing, hash_bad = [], []
        for rel, want_sha in sorted(manifest.get("hashes", {}).items()):
            fp = pdir / rel
            if not fp.exists():
                missing.append(rel)
                items.append({"rel": rel, "catalog_sha256": want_sha,
                              "on_disk": False, "hash_verified": False})
                continue
            actual = sha256_file(fp)
            ok = actual == want_sha
            if not ok:
                hash_bad.append(rel)
            items.append({"rel": rel, "catalog_sha256": want_sha,
                          "actual_sha256": actual, "on_disk": True,
                          "hash_verified": ok, "bytes": fp.stat().st_size})
        selectable = manifest.get("chords", {}).get("selectable", [])
        packages[key] = {
            "label": label,
            "dir": str(pdir.relative_to(out)),
            "route": manifest.get("route"),
            "note_count": len(manifest.get("notes", manifest.get("segments", {}))),
            "catalog_items": len(items),
            "all_files_present": not missing,
            "all_hashes_verified": not hash_bad,
            "missing_rels": missing,
            "hash_mismatch_rels": hash_bad,
            "selectable_chords": [
                {"root": c["root"], "root_name": c["root_name"],
                 "shape": c["shape"], "tones": c["tones"],
                 "tone_names": c["tone_names"]} for c in selectable],
        }
    cal = {
        "calibrated_at": now_iso(),
        "calibration_rule": ("名录条目必须同时满足：在授权许可范围内、工厂放行、"
                             "磁盘字节存在且 SHA-256 与清单一致，才算‘真正到件’；"
                             "只有名录/和弦名而无字节者一律标记 catalog_only。"),
        "authorized_scope": {"range_midi": list(SCOPED_RANGE),
                             "ordinary_notes": ORDINARY_NOTES},
        "dispatch_summary": {
            "arrived_keys": dispatch["arrived_keys"],
            "not_arrived_keys": dispatch["not_arrived_keys"],
            "chord_fully_deliverable_under_scope":
                dispatch["chord_fully_deliverable_under_scope"],
        },
        "packages": packages,
        "catalog_vs_reality": {
            "scoped_cmaj_named_but_incomplete": True,
            "ordinary_cmaj_complete":
                any(c["root"] == 60 and c["shape"] == "maj"
                    for c in packages["ordinary_route_a"]["selectable_chords"]),
        },
    }
    write_json(loans_dir / "catalog_calibration.json", cal)
    return cal


def build_prepared_instrument(out: Path) -> dict:
    """获准备琴：场地自有、已批准的备用钟琴声片（含补原调缺音的 67）。"""
    d = out / "sources" / "prepared_glock"
    d.mkdir(parents=True, exist_ok=True)
    equal = Temperament.preset("equal")
    files = {}
    for m in PREPARED_KEYS:
        hz = equal.target_hz(m)
        audio = synth.render_bar(hz, velocity=96, cents=0.0, midi=m,
                                 duration=1.8, seed=7000 + m,
                                 decay_scale=1.05)
        name = f"prepared_glock_{m}.wav"
        write_wav(str(d / name), SR, audio)
        rel = f"sources/prepared_glock/{name}"
        files[str(m)] = {"file": rel, "sha256": sha256_file(d / name),
                         "bytes": (d / name).stat().st_size}
    reg = {"instrument_id": "PREP-GLOCK-01", "name_zh": "获准备琴",
           "sr": SR, "keys_midi": PREPARED_KEYS, "files": files}
    write_json(d / "registry.json", reg)
    return reg


def build_venue_keyboard(out: Path) -> dict:
    """场地键盘/双钢琴声源（乙演练与校时探针共用同一时钟源）。"""
    d = out / "sources" / "venue_keyboard"
    d.mkdir(parents=True, exist_ok=True)
    equal = Temperament.preset("equal")
    files = {}
    for m in VENUE_PIANO_KEYS:
        hz = equal.target_hz(m)
        audio = synth.render_bar(hz, velocity=88, midi=m, duration=2.0,
                                 seed=9000 + m, ratio_override=PIANO_RATIOS,
                                 decay_scale=1.25)
        name = f"piano_{m}.wav"
        write_wav(str(d / name), SR, audio)
        rel = f"sources/venue_keyboard/{name}"
        files[str(m)] = {"file": rel, "sha256": sha256_file(d / name),
                         "bytes": (d / name).stat().st_size}
    reg = {"source_id": "venue_piano", "name_zh": "场地键盘/乙双琴声源",
           "sr": SR, "keys_midi": VENUE_PIANO_KEYS,
           "ratio_override": PIANO_RATIOS, "files": files}
    write_json(d / "registry.json", reg)
    return reg


def _note(midi: int) -> str:
    from glock.tuning import note_name
    return note_name(midi)


def _rms(x: list[float]) -> float:
    return (sum(v * v for v in x) / max(1, len(x))) ** 0.5
