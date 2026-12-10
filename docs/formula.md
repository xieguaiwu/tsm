## GZEI 公式预注册 v0.3.0

> 本文件先于代码提交。实现只读这里的权重与映射；改权重必须升版本并登记变更。

## Gray-Zone Escalation Index（灰区升级指数）

`GZEI = 100 × (0.40·air_norm + 0.15·crossed_norm + 0.20·naval_notam_norm + 0.15·sea_state_invasion_favor + 0.10·month_factor)`

| 分量 | 定义 | 饱和点 | 来源/依据 |
|---|---|---|---|
| `air_norm` | **优先：ROC MND 官方日報 aircraft_total 近 7 日均值 ÷ 25，cap 1.0**（`tsm mnd` 抓取，种子 2025-10 起官方汇总）；无 MND 数据时回退 OpenSky 近 7 登记日均值；再无则当日快照（置信度逐级降 low） | 25 架/日 ≈ 421 天官方分布 p90（mean 8.8/p90 23/p95 29/max 130） | Strait Thunder-2025A 两日 135 sorties 量级（CSIS ChinaPower）；MND 官方口径 0600-0600 UTC+8 |
| `crossed_norm` | MND 日報 crossed_median（逾越中線）近 7 日均值 ÷ 15，cap 1.0 | 15 架/日 ≈ 日度 p90=17 在 7 日滚动下的等效饱和 | **421 天实证：205/421 天为 0，演习日 17–90**（Justice Mission-2025 单日 90）；海峡专属阶跃信号，与 aircraft_total（西太区域拒止日：2026-11-03 49/0）互补 |
| `naval_notam_norm` | `zones.json` 活跃禁航区/演训公告条目数 ÷ 5，cap 1.0 | 5 条 | Justice Mission-2025 曾划 7 个禁飞禁航区（TSM 时间线） |
| `sea_state_invasion_favor` | 14 天预报内 "calm"（<1.25 m）日占比 | 1.0 | 1.25 m=小艇安全级（wx 阈值，文献见 geo.py 头注）；权重 0.20→0.15：物理窗口月级静态，短时信息量低 |
| `month_factor` | `MONTH_WINDOW_SCORES[当月] ÷ 9` | 1.0 | 4 月=9.0 最优（geo.py 常量表，文献链接同上） |

## level 映射

`<30 低 | <50 中低 | <70 中 | <85 高 | ≥85 极高`

## 置信度

- `medium`：wx 成功 + zones.json 存在（解析得 N≥0 条）。
- `low`：任一源缺失（该项记 0 并在 parts 标 UNAVAIL）。

## 免责（输出固定附带一行）

`GZEI 是启发式合成指标，非情报产品。`

## 变更日志

- v0.3.0 (2026-12-11)：**crossed_norm 入公式**（421 天官方分布驱动）：新增 0.15 权重；air 0.45→0.40、sea 0.20→0.15。数据论证：aircraft_total 7 日滚动 p95 仅 15.9（危机周 air_norm 顶多 0.6），需中线条阶跃信号补足；2025-12-30（130/90，Justice Mission-2025）与 2026-11-03（49/0，西太静默演习）两案例证明两指标互补。
- v0.2.0 (2026-12-11)：air_norm 数据源升级——**ROC 国防部官方日報（共機架次）优先**，OpenSky 启发式降为回退；新增 `crossed_median`（逾越中线）作为独立展示信号（不入公式，留待 v0.3 评估入权）。MND 抓取器移植自 madeye/taiwan-strait-monitor（MIT），历史种子 2025-10-01 起 421 天官方汇总。
- v0.1.1 (2026-12-11)：air_norm 由当日快照改为**近 7 个登记日滚动均值**（tsm air/watch 每次运行自动登记 history.json，去重按日、保留 90 天）；无历史回退当日快照且置信度降 low。动机：单次 OpenSky 快照噪声大（过航瞬时性）。
- v0.1.0 (2026-12-11)：初版预注册。基线 25 架 / 5 条为量级估计，首轮 30 天实跑后校准（README 待办）。
