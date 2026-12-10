## GZEI 公式预注册 v0.1.1

> 本文件先于代码提交。实现只读这里的权重与映射；改权重必须升版本并登记变更。

## Gray-Zone Escalation Index（灰区升级指数）

`GZEI = 100 × (0.45·air_norm + 0.25·naval_notam_norm + 0.20·sea_state_invasion_favor + 0.10·month_factor)`

| 分量 | 定义 | 饱和点 | 来源/依据 |
|---|---|---|---|
| `air_norm` | **近 7 个登记日 military+suspect 日均值 ÷ 25，cap 1.0**；无历史时回退当日快照（置信度降 low） | 25 架/日 | Strait Thunder-2025A 两日 135 sorties 量级（CSIS ChinaPower） |
| `naval_notam_norm` | `zones.json` 活跃禁航区/演训公告条目数 ÷ 5，cap 1.0 | 5 条 | Justice Mission-2025 曾划 7 个禁飞禁航区（TSM 时间线） |
| `sea_state_invasion_favor` | 14 天预报内 "calm"（<1.25 m）日占比 | 1.0 | 1.25 m=小艇安全级（wx 阈值，文献见 geo.py 头注） |
| `month_factor` | `MONTH_WINDOW_SCORES[当月] ÷ 9` | 1.0 | 4 月=9.0 最优（geo.py 常量表，文献链接同上） |

## level 映射

`<30 低 | <50 中低 | <70 中 | <85 高 | ≥85 极高`

## 置信度

- `medium`：wx 成功 + zones.json 存在（解析得 N≥0 条）。
- `low`：任一源缺失（该项记 0 并在 parts 标 UNAVAIL）。

## 免责（输出固定附带一行）

`GZEI 是启发式合成指标，非情报产品。`

## 变更日志

- v0.1.1 (2026-12-11)：air_norm 由当日快照改为**近 7 个登记日滚动均值**（tsm air/watch 每次运行自动登记 history.json，去重按日、保留 90 天）；无历史回退当日快照且置信度降 low。动机：单次 OpenSky 快照噪声大（过航瞬时性）。
- v0.1.0 (2026-12-11)：初版预注册。基线 25 架 / 5 条为量级估计，首轮 30 天实跑后校准（README 待办）。
