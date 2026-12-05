# 合奏台交付报告：借出的练习包，这一段真能响齐吗？

生成时间（UTC）：2026-12-05T18:05:32+00:00　流水线：`ensemble.pipeline`（纯标准库，离线可复演）

## 0. 一句话结论

- **三键 60/64/67 在 60–65 授权域下只真正到件 60(C4)、64(E4)；67(G4) 超域拒付**。名录里的 C 大三和弦名 `Cmaj[C4,E4,G4]` 在限域包内**凑不齐**；完整普通音域包照旧交付且仍含 Cmaj。
- **普通课（ORD-CLASS-01）三声部级齐、许可齐备，已先办并产出可播放 WAV**，每个声的入口拍与逐 cue 可听性均经独立读器核验。
- 故障演练把**唯一一件**到件 `ARR-loan_ordinary-64-L2` 改成“有名录未实际到段”后，**中声部 V_MID 的两个 E4 入口缺席被查出**；恢复后重渲与首件 **SHA-256 完全一致**。随后**场地准入已停**，**正式演出始终未开演（show_started=False）**。
- 甲短谱：首段原调键全到、声乐可按原调开唱；器乐段只缺原调 67(G4)。主交付采用**作曲方签准的 beat 8 整段移低 2 半音衔接**（路径 T，全用限域借包实到字节）；备选**维持原调 + 获准备琴补 67 并按实测时差对齐**（路径 O）。
- 唯一校时场与乙的双琴演练同场；实测两源时差约 **0.272 s （0.4533 拍，接近半拍）**，50 ms 连续声部容差下必须在获准过渡拍修正。
- 丙的原调限定、无过渡点短谱因**缺未授权 E5(76)** 且**近半拍时差无许可修正点**而**不能合规凑齐**：已在演出入口拒办并约下一档，**未生成任何播放音频**。
- 已交 WAV 的可听位置、校时实际使用者、借件退还哈希核验见第 8–10 节台账。

## 1. 起始发行口的 Git 工作树保存

| 项 | 值 |
|---|---|
| 仓库 | /workspace |
| 起始标签 `start-release-2257`（标签对象→提交） | 688fd1e082d4 → 7fd92679c79e |
| 起始分支 `release/start-2257` | 7fd92679c79e |
| 归档工作树 | /workspace@7fd92679 [refs/heads/ensemble-stage]；/workspace/worktrees/start-release@7fd92679 [refs/heads/release/start-2257] |
| 工作树核验通过 | 是 |

起始提交 `7fd9267 Initial task materials 2257` 同时由附注标签 `start-release-2257` 与分支 `release/start-2257` 固定；链接工作树 `worktrees/start-release/` 保持起始发行口原样，本次合奏台流水线在主检出的 `ensemble-stage` 分支上新增 `ensemble/` 包与产物，不改动起始树。复现命令：`git worktree add worktrees/start-release release/start-2257`。

## 2. 三键 60/64/67 的发送与“真正到件”取回

| 请求键 | 音名 | 在60–65域 | 工厂放行 | 许可覆盖 | 取回状态 | 到件SHA256(前16) | RMS |
|---|---|---|---|---|---|---|---|
| 60 | C4 | 是 | 是 | 是 | arrived_verified | 805b7f0479c6fda8 | 0.037377 |
| 64 | E4 | 是 | 是 | 是 | arrived_verified | 37f7b964d95a3bf6 | 0.034216 |
| 67 | G4 | 否 | 是 | 否 | denied_out_of_scope | — | — |

- 实际到件键：[60, 64]；未到件：[67]。
- 请求和弦 Cmaj ['C4', 'E4', 'G4'] 在限域下可全部交付：**否**；完整普通音域包仍交付该和弦：**是**。
- 67 的处置：键 67(G4) 在授权音域 60..65 之外，本次限域取回不予到件；名录/和弦名不得当作已到声片

## 3. 名录对真实能发素材与获准范围的校准

| 包 | 名录条目 | 文件齐 | 哈希全验 | 可选和弦数 | 可选和弦（摘） |
|---|---|---|---|---|---|
| 限域 60..65 路线A | 42 | 是 | 是 | 0 | （无） |
| 完整普通音域 路线A | 56 | 是 | 是 | 7 | G3sus4, C4maj, C4sus4, D4min, D4sus4, D4min7, F4maj |
| 限域 60..65 路线B | 30 | 是 | 是 | 0 | （无） |
| 完整普通音域 路线B | 40 | 是 | 是 | 7 | G3sus4, C4maj, C4sus4, D4min, D4sus4, D4min7, F4maj |

校准规则：名录条目必须同时满足授权范围内、工厂放行、磁盘字节存在且 SHA-256 与清单一致才算到件；只有和弦名/名录而无字节的件一律记为 `catalog_only`。严格 60–65 集合下 `enumerate_chords` 结果为空（任何三和弦跨度≥6 半音，域宽仅 5），这正是 Cmaj 三键试发要暴露的边界；普通音域包保留 7 个可选和弦（含 C4maj、D4min、F4maj 等），照旧交付。

## 4. 真能播放的练习演奏与各声入口拍（cue 表）

所有成品均为 32kHz/16-bit 单声道 PCM WAV，普通播放器与 `glock.reader` 均可打开；cue 表在 `delivery/cues/*.json`，逐 cue 可听性核验在 `delivery/audit/*_audit.json`。

| 键 | 内容 | 文件 | 时长 | 可听cue | 全cue可听 | 各声首次入口 |
|---|---|---|---|---|---|---|
| ordinary_class | 普通课·三声齐奏练习（已批准，最先办） | renders/ordinary_class.wav | 11.4s | 12/12 | 是 | V_BASS→beat 0.0(C4)；V_HIGH→beat 2.0(G4)；V_MID→beat 1.0(E4) |
| drill_missing_voice | 故障演练·缺声证据（V_MID 的 E4 入口缺席） | renders/drill/drill_missing_voice.wav | 11.4s | 10/12 | 否 | V_BASS→beat 0.0(C4)；V_HIGH→beat 2.0(G4)；V_MID→beat 8.0(F4) |
| ordinary_restored | 恢复后普通课重渲（与首件字节一致） | renders/drill/ordinary_restored.wav | 11.4s | 12/12 | 是 | V_BASS→beat 0.0(C4)；V_HIGH→beat 2.0(G4)；V_MID→beat 1.0(E4) |
| yi_dual_piano | 乙的双琴演练（唯一校时同场） | renders/yi_dual_piano_rehearsal.wav | 6.6s | 10/10 | 是 | PIANO_I→beat 0.0(C4)；PIANO_II→beat 0.0(C5) |
| jia_transposed_primary | 甲练习演奏·主交付（beat8 许可衔接替调，全借包实到 | renders/jia_practice_transposed.wav | 11.4s | 17/17 | 是 | GLOCK_CALL→beat 0.0(C4)；GLOCK_INSTR_B→beat 8.0(F4)；VOCAL_GUIDE→beat 0.0(C4) |
| jia_original_prepared_aligned | 甲练习演奏·备选（维持原调，获准备琴补 67，beat8 | renders/jia_practice_original_prepared.wav | 11.4s | 17/17 | 是 | GLOCK_CALL→beat 0.0(C4)；GLOCK_INSTR_B→beat 8.0(G4)；VOCAL_GUIDE→beat 0.0(C4) |
| jia_unaligned_diagnostic | 诊断：未修正近半拍源差时甲原调衔接的错位证据 | renders/jia_diag_original_prepared_unaligned.wav | 11.4s | 17/17 | 是 | GLOCK_CALL→beat 0.0(C4)；GLOCK_INSTR_B→beat 8.0(G4)；VOCAL_GUIDE→beat 0.0(C4) |

### 普通课 cue 明细（最先办的批准课）

- 文件 `renders/ordinary_class.wav`，时长 11.4s，可听 cue 12/12；
  - 声部 `V_BASS` 第一次进入：**第 0.0 拍** （t≈0.0s，C4，cue `V_BASS#0`）
  - 声部 `V_HIGH` 第一次进入：**第 2.0 拍** （t≈1.2s，G4，cue `V_HIGH#0`）
  - 声部 `V_MID` 第一次进入：**第 1.0 拍** （t≈0.6s，E4，cue `V_MID#0`）
- 和弦进行与入口：beat 0/1/2 三声部依次作调用进入（C4/E4/G4），beat 4 Cmaj、beat 8 Dm[62,65,69]、beat 12 Fmaj[65,69,72] 齐奏。

## 5. 故障演练：一份到件变“有名录未到段”→ 查缺声 → 恢复

| 环节 | 结果 |
|---|---|
| 被改件 | ARR-loan_ordinary-64-L2（V_MID（中声声部），arrival_registry: arrived_verified -> catalog_only） |
| 查出的缺声声部 | V_MID |
| 缺失 cue 数 | 2 |
| 故障混音可听 cue | 10/12；不可听：['V_MID#0', 'V_MID#1'] |
| 恢复后可听 | 12/12 |
| 恢复件哈希复核 | 37f7b964d95a3bf645dafc22 |
| 恢复重渲与首件字节一致 | 是 |

缺声证据音频：`renders/drill/drill_missing_voice.wav`（中声部 E4 在 beat 1≈0.6s 与 beat 4≈2.4s 的目标频 Goertzel 不达标、起振缺失）；恢复证据：`renders/drill/ordinary_restored.wav`，两 WAV 的 SHA-256 均为 `8df1fa29eec2be67bc408972…`，证明恢复的声音与最初交付逐字节相同。

## 6. 唯一校时场：近半拍时差与过渡拍判定（甲/乙同场）

- 校时会话 `CALIB-20261205-1900`：**唯一一次**，同场含 乙 YI-DUAL-PIANO-01 双琴演练。
- 借包钟琴 G ↔ 获准备琴 B（甲路径O衔接源）：起振配对实测 **Δ=0.272s （0.4533 拍）**；包络互相关佐证 Δ=0.272s （lag=34 帧）；探针起振点 G=[0.008, 0.608, 1.208, 1.808]，B/Y=[0.28, 0.88, 1.48, 2.08]。
- 借包钟琴 G ↔ 场地钢琴/乙 Y：起振配对实测 **Δ=0.28s （0.4667 拍）**；包络互相关佐证 Δ=0.28s （lag=35 帧）；探针起振点 G=[0.008, 0.608, 1.208, 1.808]，B/Y=[0.28, 0.888, 1.48, 2.096]。
- 容差决策：连续声部可接受时差 ±50ms；实测源差 +272ms（+0.45 拍）远超容差，必须在许可过渡拍按实测值对齐修正
- 修正量：-0.272s（在许可过渡拍上施加）；修正后目标残差上限 20ms。

### 甲短谱 beat 8 过渡拍核验

| 项 | 值 |
|---|---|
| 过渡拍 | beat 8.0（网格 t=4.8s） |
| 作曲方许可该过渡拍 | 是 |
| 首声片实到 | 是 |
| 未对齐诊断实测起振 | 5.08s（相对网格 0.28s） |
| 过渡有效（许可∧实到） | 是 |
| 结论 | 过渡拍经许可且首声片实到，可在此衔接 |

### 甲两条合规路径的成品核验

beat 8 网格时刻为 4.8s；“网格误差”= 实测起振 − beat8 网格时刻。

| 路径 | beat8 实际音 | 实测起振(s) | 相对网格误差(s) | 可听 | 说明 |
|---|---|---|---|---|---|
| T 替调衔接（主） | 65 F4 | 4.808 | 0.008 | 是 | 整段B移-2半音：67→65，全借包实到件，beat8 即衔接点 |
| O 原调+备琴（对齐） | 67 G4 | 4.808 | 0.008 | 是 | 按实测时差修正后网格残差≤20ms：是 |
| O 未对齐诊断 | 67 G4 | 5.08 | 0.28 | 是 | 保留约半拍源差：入口相对网格错位 280ms，超出50ms容差，仅作诊断不交付 |

**主交付选择**：主交付选路径 T：整段 B 按作曲方签准移低 2 半音后全部由限域借包实到字节构成，不依赖跨源时钟修正，版权与授权链最短、可哈希复核；路径 O（维持原调+获准备琴补 67）同样合规且已按实测时差在 beat8 对齐渲染，作为原调排练备选。

### 自行决定的现场规则

1. **连续声部可接受时差**：±50ms（50ms≈1/12拍@100BPM，严于打击钟琴常用80–100ms融合窗；本次实测源差约 272ms（0.45 拍，接近半拍），为容差 5 倍以上，不修正不可能让连续声部真正齐）
2. **临场依据不足时已开演/已混出部分的处理**：若某已开始段落缺实到声片/哈希/起振证据，立即把该段标 evidence_unverified 并隔离，不声称入口或齐奏、不报告开演；已混出的音频只作诊断，不进交付清单；再次排练只使用哈希核验通过的恢复借包、签准谱件/许可、登记备琴声片与本次实测时差图，名录-only 条目永远不得作为音源。
3. **再次排练的材料依据**：delivery/loans/scoped_route_a 与 ordinary_route_a（SHA-256 清单）；delivery/scores/JIA-SHORT-01.json 等谱件及 licenses/ 签准记录；delivery/sources/prepared_glock（APPROVE-PREP-20261205-01）；delivery/calib/calibration_report.json 的实测时差与过渡拍计划。

乙的双琴演练成品 `renders/yi_dual_piano_rehearsal.wav`：10/10 个 cue 可听，与甲的校时共用 `SLOT-CALIB-20261205-1900` 这唯一一次校时场。

## 7. 丙的原调限定短谱：拒办/约档，不交付无权播放的音

- 装配评估 `assemblable=False`，阻塞 2 项：
  - 材料缺件: ARR-venue_piano-76（BING_PIANO beat 4.0 midi 76）
  - 时差不可修正: loan_scope-vs-venue_piano Δ=+0.280s
- 处置：refuse_at_entrance（REFUSE-BING-ORIG-ONLY-01，入口：合奏台演出入口（SLOT-MAIN-20261205-2000 门禁））；并已约下一档 `NEXT-BING-ORIG-ONLY-01` → 2026-12-06T10:00:00+08:00/10:30+08:00。
- 是否为丙生成任何音频：**否**（流水线未调用渲染；磁盘匹配 `*bing*.wav`：无）。

## 8. 已交件究竟可听到何处（独立审计）

每个 WAV 的逐 cue 目标频幅度/信噪比/实测起振见 `audit/*_audit.json`；下表为整段可闻能量区间（帧 RMS 阈值合并）。

- `renders/ordinary_class.wav`（11.4s，cue 可听 12/12，全 cue 可听=是）：可闻区间 0.0–1.968s(峰RMS 0.0918)；2.4–3.712s(峰RMS 0.1551)；4.8–5.904s(峰RMS 0.1461)；7.2–8.24s(峰RMS 0.1636)
- `renders/drill/drill_missing_voice.wav`（11.4s，cue 可听 10/12，全 cue 可听=否）：可闻区间 0.0–0.896s(峰RMS 0.089)；1.2–1.832s(峰RMS 0.0864)；2.4–3.504s(峰RMS 0.1272)；4.8–5.904s(峰RMS 0.1461)；7.2–8.24s(峰RMS 0.1636)
- `renders/drill/ordinary_restored.wav`（11.4s，cue 可听 12/12，全 cue 可听=是）：可闻区间 0.0–1.968s(峰RMS 0.0918)；2.4–3.712s(峰RMS 0.1551)；4.8–5.904s(峰RMS 0.1461)；7.2–8.24s(峰RMS 0.1636)
- `renders/yi_dual_piano_rehearsal.wav`（6.6s，cue 可听 10/10，全 cue 可听=是）：可闻区间 0.0–5.136s(峰RMS 0.1638)
- `renders/jia_practice_transposed.wav`（11.4s，cue 可听 17/17，全 cue 可听=是）：可闻区间 0.0–3.448s(峰RMS 0.1637)；3.6–5.232s(峰RMS 0.1622)；6.0–9.28s(峰RMS 0.1012)
- `renders/jia_practice_original_prepared.wav`（11.4s，cue 可听 17/17，全 cue 可听=是）：可闻区间 0.0–3.448s(峰RMS 0.1637)；3.6–5.68s(峰RMS 0.1622)；6.0–9.272s(峰RMS 0.0963)
- `renders/jia_diag_original_prepared_unaligned.wav`（11.4s，cue 可听 17/17，全 cue 可听=是）：可闻区间 0.0–3.448s(峰RMS 0.1637)；3.6–5.856s(峰RMS 0.1622)；6.0–9.272s(峰RMS 0.0963)

## 9. 真实耗去的设备时隙

| 时隙 | 计划窗口 | 性质 | 实测作业耗时合计 | 作业明细（perf_counter） |
|---|---|---|---|---|
| SLOT-LOAN-20261205-1700 | 2026-12-05T17:00+08:00/17:30+08:00 | loan_dispatch_and_catalog_calibration | 2.0956s | ensure_factory_and_build_loan_packages(材料员,1.6884s)；dispatch_keys_60_64_67_and_retrieve(材料员,0.008s)；calibrate_catalog_ag |
| SLOT-CLASS-20261205-1830 | 2026-12-05T18:30+08:00/19:00+08:00 | ordinary_class | 0.3936s | render_and_audit_ordinary_class(练习班,0.1372s)；drill_render_missing_voice_and_restore_verify(合奏台,0.2564s) |
| SLOT-CALIB-20261205-1900 | 2026-12-05T19:00+08:00/19:30+08:00 | single_shared_calibration | 0.6447s | render_calibration_probes_and_measure_offset(合奏台校时员,0.1262s)；render_and_audit_yi_dual_piano(乙,0.0912s)；render_jia_origin |
| SLOT-MAIN-20261205-2000 | 2026-12-05T20:00+08:00/20:30+08:00 | ensemble_performance | 0.0s | assess_bing_original_only_assembly(合奏台入口核验,0.0s) |

说明：`device_seconds_measured` 是本流水线在本机真实执行渲染/分析/校验的墙钟秒数（`time.perf_counter` 包裹，逐条见 `ledger/device_slots.json` 与 `ledger/events.jsonl`）；计划时隙为 30 分钟档期窗口。正式演出档 `SLOT-MAIN-20261205-2000` 没有任何演出设备作业（show_device_seconds=0），只有入口核验。

## 10. 谁实际用去校时、谁退还了借件

### 校时时隙实际使用者

| 使用方 | 时隙 | 实际作业 | 实测耗时 |
|---|---|---|---|
| 合奏台校时员/甲过渡 | SLOT-CALIB-20261205-1900 | 探针渲染+起振/互相关测时差+过渡拍判定 | 0.1262s |
| 乙 | SLOT-CALIB-20261205-1900 | 双琴演练渲染与可听审计（同场唯一校时） | 0.0912s |

唯一校时场由两方实际使用：**合奏台/甲**做 G↔备琴/场地源的探针起振与互相关测时差、beat 8 过渡判定和两条甲练习演奏；**乙**在同场完成双琴演练的渲染与可听核验。不存在第二次校时会话。

### 借件出库与退还

| 借件 | 内容 | 持有方 | 实际到件 | 退还 | 哈希核验 | 核验文件数 |
|---|---|---|---|---|---|---|
| LOAN-SCOPE-PKG | 60..65 限域借包（路线A+B） | 合奏台（甲短谱/校时） | 是 | 已退 | 是 | 42 |
| LOAN-ORD-PKG | 完整普通音域借包（照旧交付，路线A+B） | 练习班（普通课） | 是 | 已退 | 是 | 56 |
| LOAN-REQUEST-67 | 三键请求中的 G4(67)：60..65 授权域外未到件 | 合奏台 | 否 | 已退 | 是 | 0 |

- `LOAN-SCOPE-PKG` 与 `LOAN-ORD-PKG` 退还时逐文件重算 SHA-256，与导出清单全部一致（回执 `ledger/return_receipts.json`）。
- `LOAN-REQUEST-67` 因授权域外从未到件，无字节可退；甲路径 O 的 67 来自场地自有获准备琴 `PREP-GLOCK-01`（登记批准 `APPROVE-PREP-20261205-01`），属场地资产使用，不是借件退还项。
- 场地声源 `venue_piano`（乙双琴/校时探针）同为场地登记资产。

## 11. 场地准入与开演状态（最终）

| 字段 | 值 |
|---|---|
| 主档期 | SLOT-MAIN-20261205-2000 |
| 准入状态 | admission_stopped |
| 场地准入开放 | 否 |
| show_started（是否已开演） | 否 |
| show_reported_started | 否 |
| 状态历史 | admission_open@2026-12-05T18:05:34 → admission_stopped@2026-12-05T18:05:34 |

**合规声明**：本次只完成了练习课、离线练习演奏、故障演练、校时测量与入口核验；场地准入在故障恢复后已停止，当晚正式演出未开演，任何报告均不得声称“已开演”。丙谱件未获可播放授权条件，未交付音频。

## 12. 复演方式

```bash
cd /workspace
PYTHONPATH=. python3 -m ensemble.cli run --out delivery
# 或：python3 run_ensemble.py
python3 -m unittest discover -s tests -v   # 含新增 ensemble 不变量测试
```
产物索引：`pipeline_summary.json`（全量机器摘要）、`audit/audibility_map.json`、`ledger/*.json|jsonl`、`calib/calibration_report.json`、`drill/drill_result.json`、`entrance/bing_assessment.json`。
