[**English**](README.md) | [**中文**](#)

# tsm — Taiwan Strait Monitor

台湾海峡公开数据监测 CLI。零 key、零第三方运行时依赖（可选 Pillow 用于卫星图拼接）。
GZEI 是启发式合成指标，非情报产品。

## 下载即用（无需 Python）

每个 [release](https://github.com/xieguiawu/tsm/releases/latest) 都附有预编译二进制——下载对应平台 zip、解压、运行。无需 Python、无需 pip、无需 key。

| 平台 | 下载 | 启动方式 |
|---|---|---|
| Windows x64 | `tsm-v*-windows-x64.zip` | 解压 → 双击 **tsm-gui.exe**（或终端里 `tsm.exe report`） |
| macOS Apple Silicon | `tsm-v*-macos-arm64.zip` | 解压 → **右键 TSM.app → 打开** |

两个二进制均为未签名的开源程序，首次启动系统会询问一次：

- **Windows SmartScreen**：「Windows 已保护你的电脑」→ *更多信息* → *仍要运行*。
- **macOS Gatekeeper**：右键 TSM.app → *打开* → *打开*。若仍被拒：`xattr -d com.apple.quarantine TSM.app`。

每个 zip 内附简短说明文件（`USAGE.txt` / `HOW-TO-RUN.txt`），内容同上。已有 Python 3.10+？轻量路径是 `pip install .`（见[安装](#安装)）。

## 安装

全平台仅需 **Python 3.10+ 标准库**（可选：Pillow 卫星图拼接、pytest 测试）。`--proxy http://host:port` 每个子命令前后均可接；缺省读 `http_proxy`/`https_proxy` 环境变量。

**Linux / macOS**：

```sh
git clone https://github.com/xieguaiwu/tsm.git && cd tsm
pip install .             # 或 pipx install ~/tsm  →  `tsm` 上 PATH
# 免安装直接跑：
python3 -m tsm version
# 或零依赖启动器（自动设 PYTHONPATH）：
ln -sf "$PWD/bin/tsm" ~/.local/bin/tsm && tsm version
```

**Windows**（python.org 安装自带 `py` 启动器）：

```bat
git clone https://github.com/xieguaiwu/tsm.git && cd tsm
py -m tsm version
pip install .             # 之后直接用 `tsm`
```

CLI 启动时自动把 stdout/stderr 重配置为 UTF-8（cp936/cp1252 控制台不再 UnicodeEncodeError）；若终端仍乱码，执行一次 `chcp 65001`。

**数据目录**（全部 JSON/CSV 登记、卫星图、简报快照）：

| 平台 | 默认落点 |
|---|---|
| Linux | `~/.local/share/tsm/`（或 `$XDG_DATA_HOME/tsm`） |
| macOS | `~/Library/Application Support/tsm/` |
| Windows | `%LOCALAPPDATA%\\tsm\` |
| 任意（覆盖） | `$TSM_DATA_DIR` —— 最高优先级，如 `TSM_DATA_DIR=/tmp/tsmx tsm index` |

首跑自动把随包分发的 421 天官方日报种子播种进 MND 登记（无需网络；已有登记绝不覆盖）。

测试：`python3 -m pytest tests/ -q`（116 个测试；无显示器的 CI 上 GUI 冒烟自动 skip）。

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
| `tsm gui` | **tkinter 图形界面**：九个标签页覆盖全部数据层，线程安全抓取，离线可看上次简报快照 | 全部源 |
| `tsm serve` | **Web 仪表盘**（浏览器打开）：海峡示意图、图表、全部层 + GZEI——与 PWA 同一套引擎 | 全部源 |

全局 `--proxy http://127.0.0.1:7897`；缺省读 http_proxy/https_proxy 环境变量。

## Web 仪表盘（`tsm serve`）

`tsm serve [--port 8626] [--host 127.0.0.1] [--no-browser] [--proxy URL]` 启动本地 Web 仪表盘（stdlib `http.server`，零新依赖）并自动开浏览器：

- **单页内嵌、无 CDN**：海峡示意图（中线/马祖/金门/海缆示意路由/实时军机点）、GZEI 大数字 + 分量条、MND 30 天柱图、14 天海况柱图、空情/海缆/市场/区域卡。
- 每张卡独立失败（源连不上不崩页面）；内置 繁/简 切换。
- 默认只绑 127.0.0.1；`--host 0.0.0.0` 可开放给局域网（手机同 Wi-Fi 打开）。
- tkinter `gui` 继续完全支持；Linux 上 `serve` 是更好看的默认（不需要 python3-tk）。

## PWA（手机端，免商店）

`pwa/` 是可安装的渐进式 Web 应用——同样的数据层，手机优先布局，离线壳可用，资料仅存本机：

- 自动托管在 `https://xieguaiwu.github.io/tsm/`（工作流 `pwa-pages.yml`），也可用下面的 relay worker 自托管。
- Open-Meteo/Manifold/OpenSky/Polymarket 由浏览器直连；两个官方页（国防部/数位部）无 CORS 標頭，走**窄白名单 relay worker**（`worker/`，仅 mnd.gov.tw + moda.gov.tw + OpenSky + Polymarket 四个域）——三條命令部署自己的：`npm i -g wrangler && wrangler login && wrangler deploy`（见 `worker/README.md`）。
- 无 worker 时自动降级：GZEI 回退 OpenSky 层（低置信）、海缆卡显示最近缓存、国防部保內置 421 天种子。
- `pwa/tsm_core.js` 的 JS 解析器是 Python 版 1:1 移植，每次推送都用仓库 fixtures 对拍（`node pwa/tests/run_tests.mjs`）。

## 图形界面（`tsm gui`）

零依赖 tkinter 前端（`tsm gui [--proxy URL]`）：九标签页 Notebook 覆盖全部数据层。所有网络/计算在后台线程执行，经 `after()` 回主线程刷新 UI——窗口永不卡死；每页独立失败，状态栏红字提示但不崩。

| 标签页 | 内容 |
|---|---|
| Overview | GZEI 大数字 + 等级 + 置信度；自动加载最近一份 `tsm report` JSON 快照（离线可看）；实时 GZEI 计算按钮；可选自动刷新（每 N 分钟跑一次 watch one_cycle） |
| Sea State | 14 天 × 5 点浪高表 + 月度窗口表 |
| Air | 实时空情计数 + 军机/suspect 明细表；「Record to history」登记按钮 |
| MND | 官方日报计数表（本地 CSV；可选在线拉取） |
| Cable | 活动海缆故障表（断网回退缓存快照） |
| Markets | 混合动武概率 + 各源 spread |
| Sat | 真彩卫星图下载 + 内嵌显示（JPEG→PNG 需 Pillow）；无 Pillow 则「调用系统看图器打开」（Linux xdg-open / macOS open / Windows startfile） |
| Zones | 禁航区/演训登记表 + 增删表单 |
| Settings | 代理持久化（数据目录下 `gui_settings.json`）、数据目录显示 + 「打开数据目录」 |

Linux 需自装 `python3-tk`（Debian/Ubuntu：`sudo apt install python3-tk`）；Windows/macOS 官方 Python 自带 tkinter。Pillow 仍为可选（仅卫星图内嵌显示用）。

## GZEI 公式（预注册 v0.1.0）

`GZEI = 100 × (0.40·air_norm + 0.15·crossed_norm + 0.20·naval_notam_norm + 0.15·sea_state_invasion_favor + 0.10·month_factor)`

- `air_norm`：**优先 ROC MND 官方日报 aircraft_total 近 7 日均值 / 25**（cap 1）；无 MND 数据回退 OpenSky 近 7 登记日均值；再无回退当日快照（置信度逐级降 low）（v0.2.0）。25 ≈ 421 天官方分布 p90。
- `crossed_norm`：MND 逾越中线（crossed_median）近 7 日均值 / 15（cap 1）；205/421 天为 0，演习日 17–90——海峡专属阶跃信号（v0.3.0）。
- `naval_notam_norm`：zones.json（数据目录见安装节）活跃禁航/演训条目 / 5（cap 1）。文件缺失 → 该项 UNAVAIL、置信度降 low。模板已生成。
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
