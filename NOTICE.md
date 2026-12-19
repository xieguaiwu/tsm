# NOTICE — 第三方代码与数据来源

本仓在以下位置复用了第三方开源项目的代码与数据，按其许可证要求登记：

## madeye/taiwan-strait-monitor — MIT License

- **代码移植**：`tsm/mnd.py` 的 MND 抓取/解析（fetcher.py + parser.py 的正则提取表、
  ROC 日期换算、区域质心表），移植时重写为 Python stdlib（urllib + html.parser），
  去除 requests/bs4/lxml 依赖；正则提取表为逐字移植。
- **数据种子**：`tsm/data/mnd_summary_seed.csv` 复制自其 `data/summary.csv`
  （2025-10-01 → 2026-12-10，421 天官方日報汇总；随包分发，首跑自动播种到数据目录）。
- 上游：<https://github.com/madeye/taiwan-strait-monitor>
- 许可证全文随本仓 `NOTICE.md` 引用：MIT。

## hanschn/taiwan-strait-sentinel — 无 LICENSE 文件

- **设计思想 + 已验证 slug 清单**（多源混合加权、快照缓存、绝不伪造数字、
  Polymarket/Manifold 候选 slug）来自其 `lib/markets.ts`；
  `tsm/poly.py` 为全新 Python 实现，非逐字复制。
- 上游：<https://github.com/hanschn/taiwan-strait-sentinel>
- 无许可证 = 默认版权保留；若权利人提出异议，将移除本文件所述引用。

## s0914712/taiwan-grayzone-monitor — MIT License（README badge）

- **代码移植**：`tsm/cable.py` 的 MODA 海缆障碍表抓取（fetch_cable_status.py）：
  海缆名→slug 别名表、ROC 日期换算、状态判定逻辑为逐字移植；
  HTML 解析重写为 stdlib（HTMLParser 表格遍历替代 bs4），英文描述表未移植。
- 上游：<https://github.com/s0914712/taiwan-grayzone-monitor>

## 仅登记指针（未复制代码/数据）

- `Parkemoon/cross-strait-signal` — **GPL**：代码与其数据（海警花名册等）未复制，
  避免传染本仓；仅作设计参考。
- `eskim19/taiwan-strait-tracker`（MIT）— MND 日计数据思路与 madeye 仓同源，未再复制。
- `Agent-Mouses/mnd-pla-tracker` — MND 地图 OCR 方案；madeye 抓取器已覆盖同数据源，
  OCR 路径留待 tsm 需要逐架次坐标时再评估。

## 数据事实本身

台湾国防部日报数字（共機/共艦/中線/公務船）是官方公开事实，不受上游仓库许可约束；
本仓 CSV 的编排格式沿用种子文件。
