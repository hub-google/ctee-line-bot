# 工商時報每日剪報

正式網站：https://hub-google.github.io/ctee-line-bot/

## 正式流程

唯一正式 Workflow 為 `.github/workflows/daily_ctee.yml`，台灣時間每日 06:00 執行（GitHub 排程可能延遲）。
- 正常爬蟲及發送：依 Supabase 關鍵字擷取原圖，去重，建立當日 ZIP 與資料索引，上傳當日 Artifact，彙整近期歷史，部署 Pages，完成後發送 LINE。
- 僅更新網站：只還原近期剪報及部署，不爬取、不發送 LINE；網站檔案修改也觸發此模式。
- 直接補發 LINE：使用已發布的最新剪報，不爬取、不部署。
- 可手動指定最近 30 天內的日期補爬；日期連結仍為 `?date=YYYY-MM-DD`。
- 排程執行時若主分支 30 天未提交，維護工作可建立空白提交，避免公開專案長期未活動造成排程停用；不提交剪報圖片。

## 歷史剪報與儲存

每日 Artifact 名稱 `ctee-issue-YYYY-MM-DD`，保存 30 天；初始歷史由 `ctee-archive-seed` 遷移。部署時還原最近 30 個台灣日曆日的剪報。原圖及每日 ZIP 不重編碼、不提交 Git。GitHub Pages 容量接近 900 MiB 時先減少最舊的發布日期，Artifact 仍依原期限保留。不得刪除含未到期剪報 Artifact 的執行紀錄。

原圖檔名、歷史 URL、ZIP、閱讀／下載／分享操作及 Supabase 關鍵字來源維持相容。公開 Pages 檔案不具私密存取控制；請確保新聞剪報的保存與分享符合內容授權。

## 開發與維護

正式流程不包含開發測試。測試在外部或一次性流程執行，完成即清除臨時 Workflow。詳見 AGENTS.md。LINE 權杖與登入資料仍透過 GitHub Secrets 提供。
