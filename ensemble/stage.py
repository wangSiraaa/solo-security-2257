"""合奏台台账：档期锁定、场地准入状态机、设备时隙实测、借件借还。

关键纪律：
  * 普通课/练习渲染是“练习”，永远不等于正式演出开演；
  * 场地准入可以被停掉，状态机里 show_started 一旦为 False 就没有任何
    合法路径把它写成 True（本流水线根本不调用开演）；
  * 设备时隙记录的是 perf_counter 实测秒数，不填想象中的耗时；
  * 借件退还必须重算 SHA-256 与出库清单一致才算归还。
"""
from __future__ import annotations

import json
import time
from contextlib import contextmanager
from pathlib import Path

from .materials import sha256_file
from .scores import now_iso, write_json


class StageLedger:
    def __init__(self, out_dir: str | Path):
        self.out = Path(out_dir)
        self.ledger_dir = self.out / "ledger"
        self.ledger_dir.mkdir(parents=True, exist_ok=True)
        self.events_path = self.ledger_dir / "events.jsonl"
        self.events_path.unlink(missing_ok=True)
        self.device_usage: list[dict] = []
        self.slots = self._initial_slots()
        self.admission = {
            "slot_id": "SLOT-MAIN-20261205-2000",
            "status": "locked",                 # locked -> admission_open -> ...
            "venue_admission_open": False,
            "show_started": False,              # 全程不得变为 True
            "show_reported_started": False,
            "history": [],
        }
        self.loans: list[dict] = []
        self.refusals: list[dict] = []
        self.bookings: list[dict] = []

    # ---------- 事件流 ----------
    def event(self, phase: str, kind: str, actor: str, payload: dict | None = None) -> dict:
        rec = {"ts": now_iso(), "monotonic_s": round(time.perf_counter(), 3),
               "phase": phase, "kind": kind, "actor": actor,
               "payload": payload or {}}
        with open(self.events_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
        return rec

    @contextmanager
    def timed(self, phase: str, operation: str, slot_id: str | None,
              actor: str = "ensemble-pipeline", resource: str = "cpu:python3-stdlib"):
        """包裹真实作业，记录实测设备耗时并计入对应时隙。"""
        t0 = time.perf_counter()
        try:
            yield
        finally:
            dt = time.perf_counter() - t0
            rec = {"ts": now_iso(), "phase": phase, "operation": operation,
                   "slot_id": slot_id, "actor": actor, "resource": resource,
                   "measured_seconds": round(dt, 4)}
            self.device_usage.append(rec)
            self.event(phase, "device_usage", actor, rec)

    # ---------- 档期 ----------
    def _initial_slots(self) -> dict:
        return {
            "SLOT-LOAN-20261205-1700": {
                "slot_id": "SLOT-LOAN-20261205-1700",
                "scheduled_local": "2026-12-05T17:00+08:00/17:30+08:00",
                "kind": "loan_dispatch_and_catalog_calibration",
                "owner": "借包发放/名录校准",
                "locked": True, "device_seconds_measured": 0.0,
                "activities": []},
            "SLOT-CLASS-20261205-1830": {
                "slot_id": "SLOT-CLASS-20261205-1830",
                "scheduled_local": "2026-12-05T18:30+08:00/19:00+08:00",
                "kind": "ordinary_class", "owner": "练习班",
                "locked": True, "device_seconds_measured": 0.0,
                "activities": []},
            "SLOT-CALIB-20261205-1900": {
                "slot_id": "SLOT-CALIB-20261205-1900",
                "scheduled_local": "2026-12-05T19:00+08:00/19:30+08:00",
                "kind": "single_shared_calibration", "owner": "合奏台（同场含乙双琴）",
                "locked": True, "calibration_sessions": 1,
                "device_seconds_measured": 0.0, "activities": []},
            "SLOT-MAIN-20261205-2000": {
                "slot_id": "SLOT-MAIN-20261205-2000",
                "scheduled_local": "2026-12-05T20:00+08:00/20:30+08:00",
                "kind": "ensemble_performance", "owner": "合奏台",
                "locked": True, "device_seconds_measured": 0.0,
                "show_device_seconds": 0.0,
                "activities": []},
        }

    def attach_usage(self):
        """把实测作业汇总到档期。"""
        for u in self.device_usage:
            sid = u.get("slot_id")
            if sid in self.slots:
                self.slots[sid]["device_seconds_measured"] = round(
                    self.slots[sid]["device_seconds_measured"]
                    + u["measured_seconds"], 4)
                self.slots[sid]["activities"].append(
                    {"operation": u["operation"], "actor": u["actor"],
                     "measured_seconds": u["measured_seconds"],
                     "resource": u["resource"]})

    def save_slots(self) -> Path:
        self.attach_usage()
        summary = {
            "slot_duration_minutes": 30,
            "note": "device_seconds_measured 为流水线真实 perf_counter 耗时汇总；"
                    "正式演出档 show_device_seconds 恒为 0（未开演）。",
            "slots": list(self.slots.values()),
            "all_operations": self.device_usage,
        }
        return write_json(self.ledger_dir / "device_slots.json", summary)

    # ---------- 场地准入状态机 ----------
    def open_admission(self, actor: str, reason: str) -> dict:
        self.admission["status"] = "admission_open"
        self.admission["venue_admission_open"] = True
        self.admission["history"].append(
            {"at": now_iso(), "from": "locked", "to": "admission_open",
             "actor": actor, "reason": reason})
        rec = self.event("admission", "admission_open", actor, {"reason": reason})
        return rec

    def stop_admission(self, actor: str, reason: str) -> dict:
        """恢复声音后停掉场地准入。调用后仍明确：未开演。"""
        assert self.admission["show_started"] is False, "已开演状态不得再停准入"
        self.admission["status"] = "admission_stopped"
        self.admission["venue_admission_open"] = False
        self.admission["show_started"] = False
        self.admission["show_reported_started"] = False
        self.admission["history"].append(
            {"at": now_iso(), "from": "admission_open",
             "to": "admission_stopped", "actor": actor, "reason": reason,
             "show_started": False})
        return self.event("admission", "admission_stopped", actor,
                           {"reason": reason, "show_started": False,
                            "must_not_report_started": True})

    def save_admission(self) -> Path:
        return write_json(self.ledger_dir / "admission_state.json", self.admission)

    # ---------- 借件借还 ----------
    def check_out_loan(self, item_id: str, label: str, package_dir: str,
                       manifest_hashes: dict, holder: str,
                       used_by_scores: list[str], arrived: bool = True) -> dict:
        """登记一件借出的借包（以清单哈希为出库凭证）。"""
        rec = {
            "loan_item_id": item_id, "label": label,
            "package_dir": package_dir, "holder": holder,
            "checked_out_at": now_iso(), "returned_at": None,
            "arrived": arrived, "used_by_scores": used_by_scores,
            "manifest_hash_count": len(manifest_hashes),
            "return_verified": False, "returned_files_checked": 0,
            "return_hash_mismatches": [],
        }
        self.loans.append(rec)
        self.event("loan", "check_out", holder,
                   {"loan_item_id": item_id, "label": label,
                    "hash_count": len(manifest_hashes), "arrived": arrived})
        return rec

    def return_loan(self, item_id: str, root: Path) -> dict:
        """退还：逐文件重算哈希并与出库清单比对。"""
        rec = next(l for l in self.loans if l["loan_item_id"] == item_id)
        pkg = root / rec["package_dir"]
        # 重新读取该包 manifest
        manifest_path = pkg / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        checked, mismatches = 0, []
        for rel, want in manifest.get("hashes", {}).items():
            fp = pkg / rel
            checked += 1
            if not fp.exists() or sha256_file(fp) != want:
                mismatches.append(rel)
        rec["returned_at"] = now_iso()
        rec["return_verified"] = not mismatches
        rec["returned_files_checked"] = checked
        rec["return_hash_mismatches"] = mismatches
        self.event("loan", "return", rec["holder"],
                   {"loan_item_id": item_id, "files_checked": checked,
                    "verified": not mismatches})
        return rec

    def record_unarrived_request(self, item_id: str, label: str,
                                 holder: str, reason: str) -> dict:
        """登记“请求了但授权域外未到件”的借件：无字节，故无退还动作。"""
        rec = {"loan_item_id": item_id, "label": label,
               "package_dir": None, "holder": holder,
               "checked_out_at": now_iso(), "returned_at": now_iso(),
               "arrived": False, "used_by_scores": [],
               "manifest_hash_count": 0,
               "return_verified": True,
               "returned_files_checked": 0, "return_hash_mismatches": [],
               "note": reason}
        self.loans.append(rec)
        self.event("loan", "request_denied_not_arrived", holder,
                   {"loan_item_id": item_id, "reason": reason})
        return rec

    def save_loans(self) -> Path:
        return write_json(self.ledger_dir / "loan_ledger.json",
                          {"loans": self.loans})

    # ---------- 拒办/约档 ----------
    def record_refusal(self, score_id: str, entrance: str, reasons: list[str],
                       evidence: dict) -> dict:
        rec = {"refusal_id": f"REFUSE-{score_id}", "score_id": score_id,
               "at": now_iso(), "entrance": entrance,
               "decision": "refuse_at_entrance", "reasons": reasons,
               "evidence": evidence,
               "no_playable_audio_delivered": True}
        self.refusals.append(rec)
        self.event("entrance", "refuse", "演出入口", rec)
        write_json(self.ledger_dir / "bing_refusal.json", rec)
        return rec

    def book_next_slot(self, score_id: str, preferred_local: str,
                       reason: str) -> dict:
        rec = {"booking_id": f"NEXT-{score_id}", "score_id": score_id,
               "requested_at": now_iso(), "preferred_local": preferred_local,
               "status": "booked_pending_confirmation", "reason": reason,
               "requirements_for_next": [
                   "补齐 76(E5) 等未到原调音的授权声片或更换获准谱面",
                   "在唯一校时场重新测定声源时差并留痕",
                   "若仍需跨源衔接，须取得明确获准过渡拍与对齐许可"]}
        self.bookings.append(rec)
        self.event("booking", "book_next_slot", "合奏台排期", rec)
        write_json(self.ledger_dir / "next_slot_booking.json", rec)
        return rec

    def save_event_log_summary(self) -> None:
        # events.jsonl 已实时追加；这里只保证目录存在
        self.ledger_dir.mkdir(parents=True, exist_ok=True)
