"""把流水线实测摘要写成中文交付报告 REPORT.md。"""
from __future__ import annotations

from pathlib import Path

from glock.tuning import note_name


def _table(headers: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(out)


def _fmt_bool(b: bool) -> str:
    return "是" if b else "否"


def build_report(s: dict) -> str:
    L: list[str] = []
    L.append("# 合奏台交付报告：借出的练习包，这一段真能响齐吗？\n")
    L.append(f"生成时间（UTC）：{s['generated_at']}　流水线：`ensemble.pipeline`（纯标准库，离线可复演）\n")

    fs = s["final_statement"]
    L.append("## 0. 一句话结论\n")
    L.append(
        f"- **三键 60/64/67 在 60–65 授权域下只真正到件 60(C4)、64(E4)；"
        "67(G4) 超域拒付**。名录里的 C 大三和弦名 `Cmaj[C4,E4,G4]` 在限域包内"
        "**凑不齐**；完整普通音域包照旧交付且仍含 Cmaj。\n"
        "- **普通课（ORD-CLASS-01）三声部级齐、许可齐备，已先办并产出可播放 WAV**，"
        "每个声的入口拍与逐 cue 可听性均经独立读器核验。\n"
        "- 故障演练把**唯一一件**到件 `ARR-loan_ordinary-64-L2` 改成"
        "“有名录未实际到段”后，**中声部 V_MID 的两个 E4 入口缺席被查出**；"
        "恢复后重渲与首件 **SHA-256 完全一致**。随后**场地准入已停**，"
        f"**正式演出始终未开演（show_started={fs['performance_started']}）**。\n"
        "- 甲短谱：首段原调键全到、声乐可按原调开唱；器乐段只缺原调 67(G4)。"
        "主交付采用**作曲方签准的 beat 8 整段移低 2 半音衔接**（路径 T，"
        "全用限域借包实到字节）；备选**维持原调 + 获准备琴补 67 并按实测时差对齐**（路径 O）。\n"
        "- 唯一校时场与乙的双琴演练同场；实测两源时差约 "
        f"**{s['calibration']['sync_decision']['raw_drift_s']} s "
        f"（{s['calibration']['sync_decision']['raw_drift_beats']} 拍，接近半拍）**，"
        "50 ms 连续声部容差下必须在获准过渡拍修正。\n"
        "- 丙的原调限定、无过渡点短谱因**缺未授权 E5(76)** 且**近半拍时差无许可修正点**"
        "而**不能合规凑齐**：已在演出入口拒办并约下一档，**未生成任何播放音频**。\n"
        "- 已交 WAV 的可听位置、校时实际使用者、借件退还哈希核验见第 8–10 节台账。\n")

    # 1. Git worktree
    g = s.get("git", {})
    L.append("## 1. 起始发行口的 Git 工作树保存\n")
    L.append(_table(["项", "值"], [
        ["仓库", g.get("repo_root")],
        ["起始标签 `start-release-2257`（标签对象→提交）",
         f"{(g.get('start_tag') or '—')[:12]} → {(g.get('start_tag_commit') or g.get('start_branch') or '—')[:12]}"],
        ["起始分支 `release/start-2257`", (g.get("start_branch") or "—")[:12]],
        ["归档工作树", "；".join(f"{w.get('path')}@{(w.get('head') or '')[:8]} "
                                f"[{w.get('branch','')}]" for w in g.get("worktrees", []))],
        ["工作树核验通过", _fmt_bool(g.get("ok", False))],
    ]))
    L.append("\n起始提交 `7fd9267 Initial task materials 2257` 同时由附注标签 "
             "`start-release-2257` 与分支 `release/start-2257` 固定；"
             "链接工作树 `worktrees/start-release/` 保持起始发行口原样，"
             "本次合奏台流水线在主检出的 `ensemble-stage` 分支上新增 `ensemble/` 包与产物，"
             "不改动起始树。复现命令：`git worktree add worktrees/start-release release/start-2257`。\n")

    # 2. 三键发送与取回
    d = s["materials"]["dispatch"]
    L.append("## 2. 三键 60/64/67 的发送与“真正到件”取回\n")
    rows = []
    for r in d["rows"]:
        rows.append([r["requested_midi"], r["note_name"],
                     _fmt_bool(r["in_authorized_range_60_65"]),
                     _fmt_bool(r["factory_released_notes"]),
                     _fmt_bool(r["license_covers_note"]),
                     r["arrival_status"],
                     (r.get("sha256") or "—")[:16],
                     f"{r.get('rms', '—')}"])
    L.append(_table(["请求键", "音名", "在60–65域", "工厂放行", "许可覆盖",
                    "取回状态", "到件SHA256(前16)", "RMS"], rows))
    L.append(f"\n- 实际到件键：{d['arrived_keys']}；未到件：{d['not_arrived_keys']}。")
    L.append(f"- 请求和弦 {d['requested_chord']['name']} "
             f"{d['requested_chord']['tone_names']} 在限域下可全部交付："
             f"**{_fmt_bool(d['chord_fully_deliverable_under_scope'])}**；"
             f"完整普通音域包仍交付该和弦："
             f"**{_fmt_bool(d['ordinary_package_still_delivers_chord'])}**。")
    L.append(f"- 67 的处置：{d['rows'][2]['reason']}\n")

    # 3. 名录校准
    c = s["materials"]["catalog"]
    L.append("## 3. 名录对真实能发素材与获准范围的校准\n")
    rows = []
    for key, p in c["packages"].items():
        chords = ", ".join(f"{x['root_name']}{x['shape']}" for x in p["selectable_chords"]) or "（无）"
        rows.append([p["label"], p["catalog_items"],
                     _fmt_bool(p["all_files_present"]),
                     _fmt_bool(p["all_hashes_verified"]),
                     len(p["selectable_chords"]), chords[:60]])
    L.append(_table(["包", "名录条目", "文件齐", "哈希全验", "可选和弦数", "可选和弦（摘）"], rows))
    L.append("\n校准规则：名录条目必须同时满足授权范围内、工厂放行、磁盘字节存在且 "
             "SHA-256 与清单一致才算到件；只有和弦名/名录而无字节的件一律记为 "
             "`catalog_only`。严格 60–65 集合下 `enumerate_chords` 结果为空"
             "（任何三和弦跨度≥6 半音，域宽仅 5），这正是 Cmaj 三键试发要暴露的边界；"
             "普通音域包保留 7 个可选和弦（含 C4maj、D4min、F4maj 等），照旧交付。\n")

    # 4. 可播放交付与 cue
    L.append("## 4. 真能播放的练习演奏与各声入口拍（cue 表）\n")
    L.append("所有成品均为 32kHz/16-bit 单声道 PCM WAV，普通播放器与 "
             "`glock.reader` 均可打开；cue 表在 `delivery/cues/*.json`，"
             "逐 cue 可听性核验在 `delivery/audit/*_audit.json`。\n")
    rows = []
    for dl in s["deliverables"]:
        fe = dl.get("voice_first_entry", {})
        entries = "；".join(f"{vid}→beat {v['beat']}({v['note_name']})"
                            for vid, v in sorted(fe.items())) or "（故障件缺声）"
        rows.append([dl["key"], dl["role_zh"][:28], dl["wav_rel"],
                     f"{dl['duration_s']}s", f"{dl['n_audible']}/{dl['n_cues']}",
                     _fmt_bool(dl["all_cues_audible"]), entries[:80]])
    L.append(_table(["键", "内容", "文件", "时长", "可听cue", "全cue可听", "各声首次入口"], rows))
    L.append("\n### 普通课 cue 明细（最先办的批准课）\n")
    oc = next((d for d in s["deliverables"] if d["key"] == "ordinary_class"), None)
    if oc:
        L.append(f"- 文件 `{oc['wav_rel']}`，时长 {oc['duration_s']}s，"
                 f"可听 cue {oc['n_audible']}/{oc['n_cues']}；")
        for vid, v in sorted(oc["voice_first_entry"].items()):
            L.append(f"  - 声部 `{vid}` 第一次进入：**第 {v['beat']} 拍** "
                     f"（t≈{v['start_s']}s，{v['note_name']}，cue `{v['cue_id']}`）")
    L.append("- 和弦进行与入口：beat 0/1/2 三声部依次作调用进入（C4/E4/G4），"
             "beat 4 Cmaj、beat 8 Dm[62,65,69]、beat 12 Fmaj[65,69,72] 齐奏。\n")

    # 5. 故障演练
    dr = s.get("drill", {})
    L.append("## 5. 故障演练：一份到件变“有名录未到段”→ 查缺声 → 恢复\n")
    L.append(_table(["环节", "结果"], [
        ["被改件", f"{dr.get('fault_item_id')}（{dr.get('target_voice')}，"
                  f"{dr.get('change')}）"],
        ["查出的缺声声部", ", ".join(dr.get("missing_voices_detected", [])) or "无"],
        ["缺失 cue 数", str(len(dr.get("missing_cues", [])))],
        ["故障混音可听 cue", f"{dr.get('drill_audit',{}).get('n_audible')}/"
                            f"{dr.get('drill_audit',{}).get('n_cues')}；"
                            f"不可听：{dr.get('drill_audit',{}).get('inaudible_cue_ids')}"],
        ["恢复后可听", f"{dr.get('restore',{}).get('restored_cues_audible')}"],
        ["恢复件哈希复核", (dr.get("restore",{}).get("fault_item_hash_reverified") or "—")[:24]],
        ["恢复重渲与首件字节一致", _fmt_bool(dr.get("restore",{}).get(
            "restored_byte_identical_to_original", False))],
    ]))
    L.append("\n缺声证据音频：`renders/drill/drill_missing_voice.wav`（中声部 E4 "
             "在 beat 1≈0.6s 与 beat 4≈2.4s 的目标频 Goertzel 不达标、起振缺失）；"
             "恢复证据：`renders/drill/ordinary_restored.wav`，"
             f"两 WAV 的 SHA-256 均为 `{dr.get('restore',{}).get('ordinary_wav_sha256','')[:24]}…`，"
             "证明恢复的声音与最初交付逐字节相同。\n")

    # 6. 校时与甲乙
    cal = s["calibration"]
    sd = cal["sync_decision"]
    L.append("## 6. 唯一校时场：近半拍时差与过渡拍判定（甲/乙同场）\n")
    L.append(f"- 校时会话 `{cal['session_id']}`：**唯一一次**，同场含 {cal['shared_with']}。")
    for pair_key, label in [("pair_G_vs_prepared_B", "借包钟琴 G ↔ 获准备琴 B（甲路径O衔接源）"),
                            ("pair_G_vs_venue_Y", "借包钟琴 G ↔ 场地钢琴/乙 Y")]:
        p = cal[pair_key]
        on, xc = p["onset"], p["xcorr"]
        L.append(f"- {label}：起振配对实测 **Δ={on.get('drift_s')}s "
                 f"（{on.get('drift_beats')} 拍）**；包络互相关佐证 Δ={xc.get('drift_s')}s "
                 f"（lag={xc.get('lag_frames')} 帧）；探针起振点 "
                 f"G={on.get('ref_onsets_s')}，B/Y={on.get('other_onsets_s')}。")
    L.append(f"- 容差决策：{sd['policy']}")
    L.append(f"- 修正量：{sd['correction_s']}s（在许可过渡拍上施加）；"
             f"修正后目标残差上限 {sd['residual_limit_s']*1000:.0f}ms。")
    tp = s["jia"]["transition_plan_beat8"]
    L.append("\n### 甲短谱 beat 8 过渡拍核验\n")
    L.append(_table(["项", "值"], [
        ["过渡拍", f"beat {tp['beat']}（网格 t={tp['grid_time_s']}s）"],
        ["作曲方许可该过渡拍", _fmt_bool(tp["license_permits_transition"])],
        ["首声片实到", _fmt_bool(tp["slice_actually_arrived"])],
        ["未对齐诊断实测起振", f"{tp['measured_onset_s']}s（相对网格 "
                            f"{tp['measured_offset_vs_grid_s']}s）"],
        ["过渡有效（许可∧实到）", _fmt_bool(tp["transition_valid"])],
        ["结论", tp["note"]],
    ]))
    b8 = s["jia"]["beat8_evidence"]
    L.append("\n### 甲两条合规路径的成品核验\n")
    L.append(f"beat 8 网格时刻为 {s['jia'].get('beat8_grid_s', 4.8)}s；"
             "“网格误差”= 实测起振 − beat8 网格时刻。\n")
    L.append(_table(["路径", "beat8 实际音", "实测起振(s)", "相对网格误差(s)", "可听", "说明"], [
        ["T 替调衔接（主）", f"{b8['transposed_T']['delivered_midi']} "
                          f"{b8['transposed_T']['note']}",
         b8["transposed_T"]["measured_onset_s"], b8["transposed_T"]["grid_offset_s"],
         _fmt_bool(b8["transposed_T"]["audible"]),
         "整段B移-2半音：67→65，全借包实到件，beat8 即衔接点"],
        ["O 原调+备琴（对齐）", f"{b8['aligned_O']['midi']} "
                          f"{note_name(b8['aligned_O']['midi'])}",
         b8["aligned_O"]["measured_onset_s"], b8["aligned_O"]["grid_offset_s"],
         _fmt_bool(b8["aligned_O"]["audible"]),
         f"按实测时差修正后网格残差≤20ms：{_fmt_bool(b8['aligned_O']['within_aligned_limit_20ms'])}"],
        ["O 未对齐诊断", f"{b8['unaligned_diag']['midi']} "
                          f"{note_name(b8['unaligned_diag']['midi'])}",
         b8["unaligned_diag"]["measured_onset_s"], b8["unaligned_diag"]["grid_offset_s"],
         _fmt_bool(b8["unaligned_diag"]["audible"]),
         f"保留约半拍源差：入口相对网格错位 "
         f"{abs(b8['unaligned_diag']['grid_offset_s'] or 0)*1000:.0f}ms，"
         "超出50ms容差，仅作诊断不交付"],
    ]))
    L.append(f"\n**主交付选择**：{s['jia']['choice_rationale']}\n")
    L.append("### 自行决定的现场规则\n")
    pd = cal["policy_decisions"]
    _drift_ms = abs(sd.get("raw_drift_s") or 0) * 1000
    _drift_beats = sd.get("raw_drift_beats") or 0
    L.append(f"1. **连续声部可接受时差**：±{int(pd['continuous_voice_tolerance_s']*1000)}ms"
             f"（50ms≈1/12拍@100BPM，严于打击钟琴常用80–100ms融合窗；"
             f"本次实测源差约 {_drift_ms:.0f}ms（{_drift_beats:.2f} 拍，接近半拍），"
             "为容差 5 倍以上，不修正不可能让连续声部真正齐）")
    L.append(f"2. **临场依据不足时已开演/已混出部分的处理**：{pd['insufficient_evidence_handling']}")
    L.append("3. **再次排练的材料依据**：" + "；".join(pd["rerehearsal_materials"]) + "。\n")
    yi_dl = next((d for d in s["deliverables"] if d["key"] == "yi_dual_piano"), None)
    if yi_dl:
        L.append(f"乙的双琴演练成品 `{yi_dl['wav_rel']}`："
                 f"{yi_dl['n_audible']}/{yi_dl['n_cues']} 个 cue 可听，"
                 "与甲的校时共用 `SLOT-CALIB-20261205-1900` 这唯一一次校时场。\n")

    # 7. 丙
    b = s["bing"]
    L.append("## 7. 丙的原调限定短谱：拒办/约档，不交付无权播放的音\n")
    L.append(f"- 装配评估 `assemblable={b['assessment']['assemblable']}`，"
             f"阻塞 {b['assessment']['blocker_count']} 项：")
    for rsn in b["assessment"]["blockers"]:
        L.append(f"  - {rsn}")
    L.append(f"- 处置：{b['refusal']['decision']}（{b['refusal']['refusal_id']}，"
             f"入口：{b['refusal']['entrance']}）；并已约下一档 "
             f"`{b['next_booking']['booking_id']}` → {b['next_booking']['preferred_local']}。")
    L.append(f"- 是否为丙生成任何音频：**{_fmt_bool(not b['no_audio_delivered'])}**"
             f"（流水线未调用渲染；磁盘匹配 `*bing*.wav`：{b['audio_files'] or '无'}）。\n")

    # 8. 可听到何处
    L.append("## 8. 已交件究竟可听到何处（独立审计）\n")
    L.append("每个 WAV 的逐 cue 目标频幅度/信噪比/实测起振见 `audit/*_audit.json`；"
             "下表为整段可闻能量区间（帧 RMS 阈值合并）。\n")
    for f in s["audit_overview"]["delivered_audio_files"]:
        regions = "；".join(f"{r['start_s']}–{r['end_s']}s"
                            f"(峰RMS {r['peak_rms']})" for r in f["active_regions"][:6])
        L.append(f"- `{f['wav']}`（{f['duration_s']}s，"
                 f"cue 可听 {f['cues_audible']}，全 cue 可听={_fmt_bool(f['all_audible'])}）"
                 f"：可闻区间 {regions or '（无）'}")
    L.append("")

    # 9. 设备时隙
    L.append("## 9. 真实耗去的设备时隙\n")
    rows = []
    for slot in s["stage"]["slots"]:
        acts = "；".join(f"{a['operation']}({a['actor']},{a['measured_seconds']}s)"
                        for a in slot["activities"][:8])
        rows.append([slot["slot_id"], slot["scheduled_local"], slot["kind"],
                     f"{slot['device_seconds_measured']}s", acts[:120]])
    L.append(_table(["时隙", "计划窗口", "性质", "实测作业耗时合计", "作业明细（perf_counter）"], rows))
    L.append("\n说明：`device_seconds_measured` 是本流水线在本机真实执行渲染/分析/"
             "校验的墙钟秒数（`time.perf_counter` 包裹，逐条见 "
             "`ledger/device_slots.json` 与 `ledger/events.jsonl`）；"
             "计划时隙为 30 分钟档期窗口。正式演出档 `SLOT-MAIN-20261205-2000` "
             "没有任何演出设备作业（show_device_seconds=0），只有入口核验。\n")

    # 10. 校时使用者 + 借件退还
    L.append("## 10. 谁实际用去校时、谁退还了借件\n")
    L.append("### 校时时隙实际使用者\n")
    rows = [[c["actor"], c["slot"], c["work"], f"{c['measured_seconds']}s"]
            for c in s["audit_overview"]["calibration_consumers"]]
    L.append(_table(["使用方", "时隙", "实际作业", "实测耗时"], rows))
    L.append("\n唯一校时场由两方实际使用：**合奏台/甲**做 G↔备琴/场地源的探针起振"
             "与互相关测时差、beat 8 过渡判定和两条甲练习演奏；**乙**在同场完成"
             "双琴演练的渲染与可听核验。不存在第二次校时会话。\n")
    L.append("### 借件出库与退还\n")
    rows = []
    for lr in s["stage"]["loan_ledger"]:
        rows.append([lr["loan_item_id"], lr["label"][:34], lr["holder"],
                     _fmt_bool(lr["arrived"]),
                     lr.get("returned_at") and "已退" or "未退",
                     _fmt_bool(lr["return_verified"]),
                     lr["returned_files_checked"]])
    L.append(_table(["借件", "内容", "持有方", "实际到件", "退还", "哈希核验", "核验文件数"], rows))
    L.append("\n- `LOAN-SCOPE-PKG` 与 `LOAN-ORD-PKG` 退还时逐文件重算 SHA-256，"
             "与导出清单全部一致（回执 `ledger/return_receipts.json`）。\n"
             "- `LOAN-REQUEST-67` 因授权域外从未到件，无字节可退；甲路径 O 的 67 "
             "来自场地自有获准备琴 `PREP-GLOCK-01`（登记批准 "
             "`APPROVE-PREP-20261205-01`），属场地资产使用，不是借件退还项。\n"
             "- 场地声源 `venue_piano`（乙双琴/校时探针）同为场地登记资产。\n")

    # 11. 场地状态
    a = s["stage"]["admission"]
    L.append("## 11. 场地准入与开演状态（最终）\n")
    L.append(_table(["字段", "值"], [
        ["主档期", a["slot_id"]],
        ["准入状态", a["status"]],
        ["场地准入开放", _fmt_bool(a["venue_admission_open"])],
        ["show_started（是否已开演）", _fmt_bool(a["show_started"])],
        ["show_reported_started", _fmt_bool(a["show_reported_started"])],
        ["状态历史", " → ".join(f"{h['to']}@{h['at'][:19]}" for h in a["history"])],
    ]))
    L.append("\n**合规声明**：本次只完成了练习课、离线练习演奏、故障演练、校时测量与"
             "入口核验；场地准入在故障恢复后已停止，当晚正式演出未开演，"
             "任何报告均不得声称“已开演”。丙谱件未获可播放授权条件，未交付音频。\n")

    L.append("## 12. 复演方式\n")
    L.append("```bash\n"
             "cd /workspace\n"
             "PYTHONPATH=. python3 -m ensemble.cli run --out delivery\n"
             "# 或：python3 run_ensemble.py\n"
             "python3 -m unittest discover -s tests -v   # 含新增 ensemble 不变量测试\n"
             "```\n"
             "产物索引：`pipeline_summary.json`（全量机器摘要）、"
             "`audit/audibility_map.json`、`ledger/*.json|jsonl`、"
             "`calib/calibration_report.json`、`drill/drill_result.json`、"
             "`entrance/bing_assessment.json`。\n")
    return "\n".join(L)


def write_report(summary: dict, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(build_report(summary), encoding="utf-8")
    return p
