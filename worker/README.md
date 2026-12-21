# tsm relay worker — 部署說明

PWA 的兩個資料源（國防部 `www.mnd.gov.tw`、數位發展部 `www.moda.gov.tw`）
沒有 CORS 標頭，瀏覽器無法直連。這個 Worker 是**白名單轉發器**：

- 只轉發這兩個官方域名的頁面（`/relay?u=<https url>`，https-only，其餘 403）
- 同時用 `ASSETS` binding 直接托管 `pwa/` 靜態站 → 一個部署同時是 App 與自己的代理
- 無儲存、無金鑰、無自定義日誌；上游頁面在 Cloudflare 邊緣快取 5 分鐘

## 部署（自有帳號，3 條命令）

```sh
npm install -g wrangler
wrangler login
wrangler deploy          # 在本目錄執行；輸出 https://tsm-pwa.<你的子域>.workers.dev
```

部署完成後：

1. 手機/桌面打開該 workers.dev 網址 → 同源 `/relay` 立即可用，MND/海纜卡片有資料
2. 「加到主畫面」安裝 PWA（或用 GitHub Pages 版：打開 PWA → 按 ⚙ →
   貼上 Worker 網址 `https://tsm-pwa.<子域>.workers.dev`）

## GitHub Pages 版 + 自有 Worker 的組合

Pages 只托管靜態站（見 `.github/workflows/pwa-pages.yml`），CORS 受限源
必須經 Worker。PWA 首次打開按 ⚙ 填入 Worker 網址即可，存在
`localStorage`（本機），之後不再詢問。

## 隱私與紅線

- PWA 的空情/海況/市場資料由瀏覽器**直連** Open-Meteo/OpenSky/Polymarket/Manifold
  （均支援 CORS），不經 Worker
- Worker 只看到「有人在抓國防部頁面」，不知道使用者看過什麼組合；無自定義日誌
- 也可完全不部署 Worker：GZEI 退回 OpenSky 直連模式（低信心），海纜卡顯示
  最近一次快取
