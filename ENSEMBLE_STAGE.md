# 合奏台任务（2257）交付指引

题目：借出的练习包有和弦名，合奏台真能让这一段响齐吗？
本仓库在原有 `glock/`（钟琴外借音色与校音工作台，19 个测试）之上，
新增 **`ensemble/` 合奏台流水线**与 **`tests/test_ensemble_stage.py`（13 个不变量测试）**，
把题目叙事落成可执行、可哈希复核、可复演的流程。完整中文结论见
[`delivery/REPORT.md`](delivery/REPORT.md)，机器摘要见
[`delivery/pipeline_summary.json`](delivery/pipeline_summary.json)。

## 一键复演

```bash
cd /workspace
python3 run_ensemble.py run --out delivery     # 约 3–8 秒（母库已缓存时）
# 全新环境会自动用 glock 合成器渲染工厂母库（约 8 秒），无需 numpy/联网
python3 -m unittest discover -s tests           # 32 个测试全绿（原 19 + 新增 13）
```

## 题目条款 → 落点

| 题目要求 | 实现/产物 |
|---|---|
| Git 工作树保存起始发行口 | 附注标签 `start-release-2257`、分支 `release/start-2257`、链接工作树 `worktrees/start-release/`（干净停在 `7fd9267`）；核验记录 `delivery/git_worktree.json` |
| 发三键 60/64/67，60–65 授权域取回真正到件 | `ensemble/materials.py::dispatch_three_keys` → `delivery/loans/dispatch_60_64_67.json`：60/64 `arrived_verified`（SHA-256+RMS），67 `denied_out_of_scope` |
| 校准名录与获准范围；普通音域照旧交付 | `catalog_calibration.json`：4 个包逐文件哈希全验；限域 60–65 可选和弦为 0（Cmaj 缺 G4）；普通包 `loans/ordinary_route_a` 仍含 C4maj[60,64,67] 等 7 和弦 |
| 谱件/作曲方移调+合奏许可/获准备琴/锁定档期 | `delivery/scores/*.json`（普通课、甲、乙、丙）、`delivery/licenses/*.json`（含 SHA 封签）、`sources/prepared_glock`（批准 `APPROVE-PREP-20261205-01`）、`licenses/SLOT-MAIN-20261205-2000.json` |
| 真能播放的练习演奏 + 各声入口拍 + 真实设备时隙 | 7 个 WAV（32kHz/16-bit 单声道）于 `delivery/renders/`；cue 表 `delivery/cues/*.json`（每声首入拍）；实测耗时 `delivery/ledger/device_slots.json`、`events.jsonl` |
| 先办声部齐且有批准的普通课 | `renders/ordinary_class.wav`：三声部 beat 0/1/2 进入，12/12 cue 经 Goertzel+起振审计可听 |
| 一份到件改成“有名录未到段”查缺声 → 恢复 → 停准入，不得报开演 | 抽件 `ARR-loan_ordinary-64-L2`；`drill/drill_result.json` 查出 `V_MID` 两声缺席（`drill_missing_voice.wav` 审计 10/12）；恢复重渲与首件 SHA-256 逐字节一致；`ledger/admission_state.json` 最终 `admission_stopped`、`show_started=false` |
| 甲：首段原调全到、人声后退场器乐段缺一个原调音；签准替调 + 备琴补音 | 缺音=67(G4)；主交付 `jia_practice_transposed.wav`（beat 8 整段 −2 半音，67→65，全借包材料，17/17 可听）；备选 `jia_practice_original_prepared.wav`（备琴补 67，实测时差对齐后网格残差 8ms）；未对齐诊断 `jia_diag_original_prepared_unaligned.wav`（错位 280ms） |
| 唯一校时同场有乙双琴；近半拍差异；过渡拍随实到声片确定 | `calib/calibration_report.json`：探针起振+包络互相关实测 Δ=0.272s≈0.45 拍；beat 8 过渡经许可且首片实到方有效；乙 `renders/yi_dual_piano_rehearsal.wav`（10/10）共用 `SLOT-CALIB-20261205-1900` |
| 自定容差/依据不足处理/再排练材料 | 容差 ±50ms（≈1/12 拍）；证据不足段隔离不声称齐奏/开演；再排练只用哈希核验恢复包+签准谱件+登记备琴+实测时差图（见 REPORT 第 6 节） |
| 丙：只准原调、无过渡点；凑不齐则入口拒办/约档，不交无权音 | `entrance/bing_assessment.json`（缺 76/E5 + 0.272s 时差无许可修正点）→ `ledger/bing_refusal.json`（REFUSE-BING-ORIG-ONLY-01）+ `next_slot_booking.json`（约 2026-12-06 10:00）；**无任何 `*bing*.wav`** |
| 核已交件可听到何处、谁用去校时、谁退还借件 | `audit/*_audit.json` 逐 cue 目标频幅度/信噪比/起振 + `audit/audibility_map.json` 可闻区间；校时使用者表（甲/合奏台 0.14s、乙 0.10s 实测）；`ledger/loan_ledger.json` + `return_receipts.json`（42/56 文件哈希退还全验，67 请求从未到件无退件） |

## 代码结构

```
ensemble/
  scores.py     四份谱件 + 许可/档期/探针数据（确定性）
  materials.py  工厂母库、限域/普通借包导出、三键取回、名录校准、备琴/场地声源
  timing.py     RMS 包络起振检测、起振配对、包络互相关测时差、容差与过渡判定
  render.py     哈希校验解析器 + 拍位时间线混缩 + cue 表 + 探针渲染
  audit.py      Goertzel 逐 cue 可听性、谱底噪 SNR、可闻能量区间
  assess.py     谱件合规装配评估（材料/时差/许可双重阻塞）
  stage.py      档期/准入状态机、perf_counter 设备时隙、借件借还台账
  pipeline.py   全流程编排（`python3 -m ensemble.cli run`）
  report.py     中文交付报告生成
tests/test_ensemble_stage.py  13 个端到端不变量
```

所有音频均由仓库自带的零依赖合成器/导出器产生或从其导出字节混缩；
不使用 numpy、不联网。
