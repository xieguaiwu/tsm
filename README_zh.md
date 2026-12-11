[**English**](README.md) | [**中文**](#)

# tsm — Taiwan Strait Monitor

台湾海峡公开数据监测 CLI。零 key、零第三方运行时依赖（可选 Pillow 用于卫星图拼接）。
GZEI 是启发式合成指标，非情报产品。

## 安装

```sh
ln -sf ~/tsm/bin/tsm ~/.local/bin/tsm
tsm version   # tsm 0.1.0
```

测试：`cd ~/tsm && python3 -m pytest tests/ -q`（28 个测试）。

## 命令

| 命令 | 作用 | 数据源（免鉴权） |
|---|---|---|
| `tsm wx` | 海峡 5 点 × 14 天逐日最大浪高表 + 月度两栖窗口表（4 月最优/10 月次优，文献常量） | Open-Meteo Marine |
| `tsm air` | 海峡 bbox 当前空情，军事/suspect 启发式分类（低置信，须人工复核）；每次运行自动登记 history.json | OpenSky 匿名 |
| `tsm sat` | 海峡真彩卫星图下载（日期自动回溯 ≤10 天找最新有数据日） | NASA GIBS WMTS（MODIS Aqua/Terra） |
| `tsm mnd` | **官方数据**：台国防部日報（共機/中線/共艦/公務船），本地 CSV 累计（种子含 2025-10 起 421 天官方汇总），`--days N` 控制拉最新几天 | 台湾国防部（移植 madeye/taiwan-strait-monitor，MIT） |
| `tsm cable` | **海缆故障状态**：数位发展部 MODA 障碍表（臺馬/TPE/APG 等，含预计修复日期） | MODA 官网（移植 taiwan-grayzone-monitor，MIT） |
| `tsm poly` | 预测市场混合概率：Polymarket（真金，权 1.0）+ Manifold（玩具，权 0.4）+ 源间 spread + 快照缓存 | gamma-api / manifold API（移植 taiwan-strait-sentinel 思路） |
| `tsm report` | **每日简报**：一次聚合 MND/空情/海况/海缆/市场/GZEI + JSON 快照存档（`--no-save` 跳过） | 全部源 |
| `tsm index` | GZEI 灰区升级指数（0-100）+ 分解 + 置信度 | wx+air+mnd+zones.json 合成 |
| `tsm watch` | 循环单行状态：`GZEI | wave_max | aircraft`，`--interval` 分钟、`--cycles` 次数 | 同上 |
| `tsm zones list/add/rm` | 管理手工禁航区/演训登记（`--name --end YYYY-MM-DD --source`） | zones.json |

全局 `--proxy http://127.0.0.1:7897`；缺省读 http_proxy/https_proxy 环境变量。

## GZEI 公式（预注册 v0.1.0）

`GZEI = 100 × (0.40·air_norm + 0.15·crossed_norm + 0.20·naval_notam_norm + 0.15·sea_state_invasion_favor + 0.10·month_factor)`

- `air_norm`：**优先 ROC MND 官方日报 aircraft_total 近 7 日均值 / 25**（cap 1）；无 MND 数据回退 OpenSky 近 7 登记日均值；再无回退当日快照（置信度逐级降 low）（v0.2.0）。25 ≈ 421 天官方分布 p90。
- `crossed_norm`：MND 逾越中线（crossed_median）近 7 日均值 / 15（cap 1）；205/421 天为 0，演习日 17–90——海峡专属阶跃信号（v0.3.0）。
- `naval_notam_norm`：`~/.local/share/tsm/zones.json` 活跃禁航/演训条目 / 5（cap 1）。文件缺失 → 该项 UNAVAIL、置信度降 low。模板已生成。
- `sea_state_invasion_favor`：14 天预报 calm（<1.25 m）日占比。
- `month_factor`：月度窗口常量 / 9。
- 阈值：`<30 低 | <50 中低 | <70 中 | <85 高 | ≥85 极高`。

权重、饱和点、阈值与文献依据全部在 `docs/formula.md`（改权重须升版本）。

## 致谢与许可

MND 抓取器与历史数据种子移植自 `madeye/taiwan-strait-monitor`（MIT）；预测市场聚合设计来自 `taiwan-strait-sentinel`。完整登记见 `NOTICE.md`。

## 已知限制（v0.3.0）

- air 分类是启发式呼叫号/机型表，误报漏报并存；OpenSky 匿名限速（429 → [WARN] 降级）。
- sat 依赖 GIBS 数据滞后（1-3 天）与 MODIS 当日覆盖（Terra 存在扫描缺口）；拼接需 Pillow，缺则存散块。
- zones.json 用 `tsm zones add --name X --end YYYY-MM-DD --source URL` 登记（来源：中国海事局航行警告、PLA 东部战区公告）。
- 待办（v0.3 候选）：`crossed_median`（逾越中线）入公式评估、海底电缆地图层（grayzone-monitor 源）、SkyFi 付费任务拍摄提示位、GZEI 基线 30 天实跑校准、Sentinel-1 SAR 穿云层。
