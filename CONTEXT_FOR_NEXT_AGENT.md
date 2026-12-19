# CONTEXT_FOR_NEXT_AGENT.md

## 项目当前状态
tsm 0.2.0（~/tsm）——台海公开数据监测 CLI + tkinter GUI，民用化二进制打包完成（PyInstaller onefile + release workflow），全部子命令真网冒烟通过；**繁体中文（zh-TW）本地化已上线**（零依赖内嵌转换，非 OpenCC）。

## 最后一次完成的工作
- 2026-12-19 繁体中文本地化（Lane D）：①新 `tsm/i18n.py`：零依赖三层转换——EXACT 全句 UI 对照表（页签/按钮/静态标签/免责句，英文源串也能出繁体）+ WORD_MAP 词级台湾惯用语（信息→資訊/网络→網路/视频→影片/软件→軟體/数据→資料/服务器→伺服器/默认→預設/支持→支援/界面→介面/程序→程式/优化→最佳化/刷新→重新整理/记录→紀錄 等 + 少量英文 UI 片段供动态 f-string 用）+ S2T 字符级映射（仅覆盖本项目语料字符+抽查清单；值永不作键 → tr() 幂等）；API tr()/set_lang()/current()/resolve_lang()/normalize_lang()/detect_locale()；语言优先级：显式 set_lang > TSM_LANG env > gui_settings.json lang 字段 > 系统 locale 探测（zh_TW/HK/MO/Hant→zh-TW，zh_CN→zh-CN，失败保守 zh-CN；POSIX env→Win ctypes→mac defaults→locale 模块）。②全接入：GUI 九页页签/按钮/表头（_tree heading 走 tr）/状态栏（set_status 统一 tr）/GZEI 等级名（内部词表不变，显示层 tr，极高→極高）/disclaimer/Air 页 OpenSky 三段提示/Settings 新增语言下拉（zh-CN/zh-TW，持久化 lang 字段，切换提示重启后生效）；CLI 全部命令 [OK]/[WARN]/[FAIL] 文案、index/report/watch/poly/wx/air/mnd/cable/zones/sat 输出、等级名；**数据原文不转**（cable 表字段值、市场 question/URL、callsign、report 的马祖海缆明细行）；专有名词繁体态一律「國防部」「海峽中線」「解放軍」。③tests/conftest.py autouse 把全仓测试钉在 zh-CN（tr=恒等，既有 141 条零回归）+ monkeypatch detect_locale；新 tests/test_i18n.py 67 条：词级优先/幂等/表安全（S2T 值不作键、WORD/EXACT 值 tr 稳定）/语料完备性（ast 扫全包字符串）/locale 判定纯函数/TSM_LANG 覆盖优先级/GUI 下拉持久化（display-gated）。**关键坑：resolve_lang 的 env 参数默认值必须用哨兵 _UNSET（None 是合法值），否则 TSM_LANG 永远读不到**。④质量门：208 tests 全绿（141+67）；TSM_LANG=zh-TW 下 version/gui（timeout 6 无 traceback）/index/report/wx/air/cable/poly/sat/zones 全部真网冒烟通过，index 等级「低」、report「台海動態簡報/國防部官方/不宜航行」；转换抽查表全过（启发式→啟發式、极→極、风→風、湾→灣、记录→紀錄、数据→資料、军→軍、机→機、缆→纜、马祖→馬祖）。commit 未 push。
- 2026-12-19 民用化打包（v0.2.0）：①新 `tsm/_gui_entry.py`（PyInstaller GUI 入口 shim，调 `tsm.gui.run(Namespace(proxy=None))`，GUI 代理走 gui_settings.json）②PyInstaller 双构建本机冒烟通过：CLI onefile（`--onefile --name tsm --collect-all tsm tsm/__main__.py`）→ `dist/tsm version`=0.2.0、`TSM_DATA_DIR=/tmp/tsm-fresh dist/tsm zones list` 触发播种 421 天（422 行 CSV，验证 --collect-all 收进包内种子）；GUI onefile（`--onefile --windowed --name tsm-gui`）→ `timeout 5 ./dist/tsm-gui` exit=124（正常运行被 timeout 杀）无 traceback。**关键坑：pyinstaller 控制台脚本 sys.path[0]=venv/bin，cwd 里的 tsm 包 import 不到 → --collect-all 静默跳过（"not a package"）；必须先 `pip install .` 再跑 pyinstaller（CI 步骤已按此顺序）**。③新 `.github/workflows/release.yml`：push tags v* + workflow_dispatch，permissions contents:write，matrix windows-latest/macos-latest(arm64)/macos-13(x64)，pip install . pyinstaller → CLI onefile + GUI（Windows: `--onefile --windowed --name tsm-gui`；mac: `--windowed --name TSM` → TSM.app）→ CI 内自验（version + zones list + GUI 产物存在性检查，失败即红）→ Windows zip（tsm.exe+tsm-gui.exe+USAGE.txt ASCII+CRLF 含 SmartScreen 提示）/ mac zip（ditto 打包 tsm+TSM.app+HOW-TO-RUN.txt 含 Gatekeeper 右键打开与 xattr 命令），版本号从 tsm/__init__.py 注入文件名 → upload-artifact 恒上传 + softprops/action-gh-release@v2 仅 tag push 时附到 release。④版本 0.1.0→0.2.0（__init__.py + sources.py UA 同步）。⑤README EN+zh 顶部加「Download & Run / 下载即用」节（releases/latest 链接、三平台表格、SmartScreen/Gatekeeper 说明、pip 轻量路径一句），Install 节保留为开发者路径。⑥141 tests 全绿。commit 未 push。
- 2026-12-11 Phase 2 GUI：**`tsm gui` 子命令上线**（tsm/gui.py，零新运行时依赖）。①ttk.Notebook 九页：Overview（GZEI 大数字+等级+置信度，自动加载 reports/ 最新 JSON 快照离线可看，实时 GZEI 计算按钮，可选 auto-refresh 每 N min 跑 watch.one_cycle）/Sea State（14 天×5 点浪高 Treeview+月度窗口表）/Air（计数+military/suspect 明细+Record 按钮）/MND（本地 CSV 表+在线拉取按钮）/Cable（故障表，断网回退缓存）/Markets（poly.render 复用进 Text）/Sat（下载+Pillow 时 PNG 内嵌 PhotoImage（subsample≤900px），无 Pillow 提示+「系统看图器打开」平台分支助手 open_in_system：win32 os.startfile / darwin os.system open / linux xdg-open→webbrowser 兜底）/Zones（Treeview+增删表单，坏日期走 zones.add ValueError→红字）/Settings（代理持久化 gui_settings.json（原子写），数据目录显示+打开按钮）。②线程纪律：所有网络/计算走 threading.Thread + root.after(0) 回主线程，_spawn 统一封装（按钮禁用防重复、异常一律降级到状态栏红字不死）。③代理优先级：CLI --proxy > gui_settings.json 保存值 > env。④cable.py 抽出 save_status()（run 与 GUI 共用，行为不变）。⑤tests/test_gui.py 24 条：纯助手（settings 读写/快照选取/open_command 构造/formatters）+ widget 冒烟（tk.Tk 探测，无 display pytest.skip；本机有 display 实建窗验证九页/快照加载/设置保存/zone 增删）。116 tests 全绿（92+24，零回归）。`timeout 8 python3 -m tsm gui` 冒烟 exit=124（timeout 正常杀掉）stderr 无 traceback。README EN+zh 加 GUI 节。
- 2026-12-11 Phase 1 跨平台移植（Windows/macOS）：①新 `tsm/paths.py` 数据目录抽象（TSM_DATA_DIR env 最高优先；Win=%LOCALAPPDATA%/tsm、macOS=~/Library/Application Support/tsm、Linux=XDG 或 ~/.local/share/tsm 布局不变不迁移），7 处硬编码全换 call-time 解析助手 ②全库 open()/read_text/write_text 已显式 encoding=utf-8（审计通过）+ cli.main 开头 stdout/stderr reconfigure utf-8 errors=replace（try/except）③新 `tsm/__main__.py`（py -m tsm 全平台）+ pyproject.toml（零 runtime deps、requires-python>=3.10、[project.scripts] tsm=tsm.cli:main、动态版本）；**种子 CSV 方案：data/mnd_summary_seed.csv git mv 进包 tsm/data/，importlib.resources 读取，cli.main 首跑 ensure_seeded() 播种（绝不覆盖已有登记，map_image 列归一化为 6 列）**；venv 实测 pip install 后 `tsm version` 可用、TSM_DATA_DIR 首跑自动播种 421 天 ④README EN+zh 三平台安装节 + 数据目录落点表 ⑤新 .github/workflows/validate.yml：matrix [ubuntu/windows/macos]×[3.11,3.12]，PYTHONIOENCODING=utf-8 兜底，pytest+CLI smoke+console script 冒烟。92 tests 全绿（+8：test_paths.py 7 条 + 种子播种 1 条；test_poly 2 处改 env 隔离）。commit 待 push。
- 2026-12-11 Ralph 迭代 4：**`tsm report` 每日简报上线**（一次聚合 MND/空情/海况/海缆/市场/GZEI 六层 + 马祖方向海缆专项过滤 + JSON 快照 ~/.local/share/tsm/reports/）；zones 自动抓航行警告探测结论：MSA/CNSS WAF 整机封锁（国内外 IP 均 403）→ 不可行，README 登记。84 tests 全绿。
- 2026-12-11 Ralph 迭代 3（测试修复+海缆层）：
- 2026-12-11 Ralph 迭代 3（测试修复+海缆层）：①原子写/输入校验/watch 自登记/--proxy 全覆盖等 7 处修复（含 zones 坏日期永久 ACTIVE 的 GZEI 虚增漏洞）+11 鲁棒性测试 ②**GZEI v0.3.0**：421 天官方分布校准——AIR_SATURATION=25≈p90 保留；crossed_norm 入公式（权重 0.15，饱和 15；205/421 天为 0，演习日 17-90）；案例交叉验证 Justice Mission-2025（130/90）与 2026-11-03 西太静默演习（49/0）互补 ③**`tsm cable` 海缆层上线**：移植 taiwan-grayzone-monitor（MIT，README badge）fetch_cable_status → stdlib 化；MODA 官网 200 可达；实测 10 条活动故障（臺馬二號×3/三號×1、TPE 淡水 1.6km、APCN-2 淡水 58km）——马祖方向海缆全是断的，灰区重点目标全在表；快照缓存 ~/.local/share/tsm/cable_status.json。
- 2026-12-11 Ralph 迭代 2（同行仓综合，用户指令：不发布，全部抄进本地）：
- 2026-12-11 Ralph 迭代 2（同行仓综合，用户指令：不发布，全部抄进本地）：
  - **`tsm mnd` 新命令**：移植 madeye/taiwan-strait-monitor（MIT）fetcher+parser → stdlib 化（urllib+html.parser）；官方日報数据链路打通（需代理，直连 DNS 败）；421 天官方汇总种子已入本地 CSV（data/mnd_summary_seed.csv → ~/.local/share/tsm/mnd_daily.csv）。**GZEI v0.2.0：air_norm 优先 MND 官方 7 日均值**（crossed_median 展示不入公式），OpenSky 降为回退；index 实测 GZEI=12.9 低，confidence medium。
  - **`tsm poly` 新命令**：预测市场混合概率（Polymarket gamma 权 1.0 / Manifold 权 0.4，候选 slug 沿用 taiwan-strait-sentinel 2026-06 验证表）；快照缓存、绝不伪造数字。实测：PM 0.9%($3.6M)/Manifold 11.1% → 混合 3.8%，spread 展示。
  - 许可纪律：MIT 仓照抄并记 NOTICE.md；无 LICENSE 仓（sentinel）只用思想+slug、代码重写；**GPL 仓（cross-strait-signal）零复制**（海警花名册等数据不碰）；grayzone-monitor 克隆损坏未用（145MB 断流，下次 --filter=blob:none）。
  - `--proxy` 改为父子两级参数（子命令后也能带）。46→53 tests 全绿。
- 2026-12-11 Ralph 迭代 1：GZEI v0.1.1（air_norm 改近 7 登记日滚动均值，history.json 90 天，<3 天回退快照+置信度降 low）；新增 `tsm zones list/add/rm`（手工登记管理）；+11 测试共 39 全绿。真网：index 走回退路径（GZEI=2.9 低）、air 已登记 1 天历史、zones add/list/rm 全链路通过。
- ADIZ 数据源调查结论：typingmonk/Taiwan_ADIZ_alerts（停 2021-01）、stacie0217/Taiwan-ADIZ-Violation-Tracker（停 2024-08，data/ 仅剩 gdp csv）→ 皆不可用，需自建抓取（台国防部英文日报）。
- 2026-12-11 初建：v0.1.0 全量实现。28 pytest 全绿；`tsm wx/air/sat/index/watch` 真网验证。
- sat 管线关键事实：VIIRS_SNPP truecolor 已停更（GIBS caps：截至 2026-11-02）→ 候选层 MODIS_Aqua（主力）/MODIS_Terra（扫描缺口多）；WMTS EPSG:4326 250m TMS，z=4 为 18°/tile（20×10），deg=18/2^(z-4)；z=6 2×2 tile 拼接（需 Pillow，缺则存散块 jpeg）；日期回溯 ≤10 天；黑砖判据=均值亮度 <8（Pillow）或 <15KB（无 Pillow）。
- GIBS WMS 端点对本场景返回全黑砖，勿再用；WMTS REST 无扩展名 → 404 纯文本；VIIRS_* png 400 "FORMAT invalid"。
- OpenSky 匿名可用（~35 架/次，本次 0 军机 0 suspect——分类启发式置信度低）。
- Open-Meteo Marine 14 天预报仅前 9-10 天有浪高，之后 null（渲染为 `--`）。
- GZEI 基线校准数据点：2026-12-11 冬季 GZEI=1.1 低（wave 2.1-4.2m prohibitive、air 0 军机、12 月窗口 0.5/9）。

## 遗留问题 / 待办
- [ ] i18n 残留：argparse help 未转（任务书定为低优先）；wx CLI 表格头 `date max P1..P5` 与 air 明细表头保持英文；动态 f-string 里未收录的英文片段保持英文；GUI 语言切换采用「重启后生效」简单可靠方案（未做即时全页重译）
- [ ] GUI：Sat 页无 Pillow 时仅存散块 jpeg（首砖）可系统看图器打开；有 Pillow 已可内嵌 PNG
- [ ] GUI：auto-refresh 仅跑 watch.one_cycle 单行，不刷新各页表格（后续可按页轮询）
- [ ] zones.json 自动化抓取（中国海事局航行警告 / 东部战区公告）——已判定不可行（WAF）
- [ ] Phase 2 候选：Sentinel-1 SAR 穿云层（ supervisor 已否决本轮做 SAR，留待后续任务书）
- [ ] 海底电缆层（grayzone-monitor 源；其仓克隆 145MB 断流，下次 --filter=blob:none）
- [ ] GZEI 基线（25 架/5 条）30 天实跑校准（history.json + mnd CSV 已积累）
- [ ] Sentinel-1 SAR 穿云层（v0.3 候选）
- [ ] mnd-pla-tracker 的 OCR 路径（逐架次坐标；现用 zone 质心足够）
- [ ] 观察样本：PLA 演习档期 3-5 月（Joint Sword/Strait Thunder 均 4 月）

## 定时任务
- systemd user `tsm-report.timer`：每天 09:00 跑 `tsm report`（走 clash 代理），快照落 ~/.local/share/tsm/reports/。2026-12-11 装设，首跑成功（exit 0）。

## 远程资源
无远程依赖（全部免鉴权公网 API）。网络走本机 clash（127.0.0.1:7897），urllib 自动读 env proxy 或 `--proxy`。

## 知识图谱
- graphify-out/: 不存在（<10 源文件，按协议属可选）
- 最后更新: 2026-12-19

## 最后更新时间
2026-12-19（繁体中文本地化后）
