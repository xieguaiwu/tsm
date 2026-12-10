# CONTEXT_FOR_NEXT_AGENT.md

## 项目当前状态
tsm 0.1.0（~/tsm）——台海公开数据监测 CLI，全部子命令真网冒烟通过。

## 最后一次完成的工作
- 2026-12-11 Ralph 迭代 1：GZEI v0.1.1（air_norm 改近 7 登记日滚动均值，history.json 90 天，<3 天回退快照+置信度降 low）；新增 `tsm zones list/add/rm`（手工登记管理）；+11 测试共 39 全绿。真网：index 走回退路径（GZEI=2.9 低）、air 已登记 1 天历史、zones add/list/rm 全链路通过。
- ADIZ 数据源调查结论：typingmonk/Taiwan_ADIZ_alerts（停 2021-01）、stacie0217/Taiwan-ADIZ-Violation-Tracker（停 2024-08，data/ 仅剩 gdp csv）→ 皆不可用，需自建抓取（台国防部英文日报）。
- 2026-12-11 初建：v0.1.0 全量实现。28 pytest 全绿；`tsm wx/air/sat/index/watch` 真网验证。
- sat 管线关键事实：VIIRS_SNPP truecolor 已停更（GIBS caps：截至 2026-11-02）→ 候选层 MODIS_Aqua（主力）/MODIS_Terra（扫描缺口多）；WMTS EPSG:4326 250m TMS，z=4 为 18°/tile（20×10），deg=18/2^(z-4)；z=6 2×2 tile 拼接（需 Pillow，缺则存散块 jpeg）；日期回溯 ≤10 天；黑砖判据=均值亮度 <8（Pillow）或 <15KB（无 Pillow）。
- GIBS WMS 端点对本场景返回全黑砖，勿再用；WMTS REST 无扩展名 → 404 纯文本；VIIRS_* png 400 "FORMAT invalid"。
- OpenSky 匿名可用（~35 架/次，本次 0 军机 0 suspect——分类启发式置信度低）。
- Open-Meteo Marine 14 天预报仅前 9-10 天有浪高，之后 null（渲染为 `--`）。
- GZEI 基线校准数据点：2026-12-11 冬季 GZEI=1.1 低（wave 2.1-4.2m prohibitive、air 0 军机、12 月窗口 0.5/9）。

## 遗留问题 / 待办
- [ ] zones.json 自动化抓取（中国海事局航行警告 / 东部战区公告，v0.2 候选）
- [ ] ADIZ 历史接入：开源库均断更，需自建（台国防部英文日报 24h 架次统计）
- [ ] GZEI 基线（25 架/5 条）30 天实跑校准（history.json 已开始积累）
- [ ] 海底电缆层（Gray Zone Monitor 源）
- [ ] 观察样本：PLA 演习档期 3-5 月（Joint Sword/Strait Thunder 均 4 月）

## 远程资源
无远程依赖（全部免鉴权公网 API）。网络走本机 clash（127.0.0.1:7897），urllib 自动读 env proxy 或 `--proxy`。

## 知识图谱
- graphify-out/: 不存在（<10 源文件，按协议属可选）
- 最后更新: 2026-12-11

## 最后更新时间
2026-12-11 01:45
