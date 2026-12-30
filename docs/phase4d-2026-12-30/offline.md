# SEC 歷史文件離線回放

本輪沒有向 SEC 發出即時查詢。Actions 未取得有效的 SEC_CONTACT_EMAIL，512 個 CIK 全部記作 not_configured。離線回放僅驗證程式能否處理過去的文件，不會為目前的發布日期提供證據，也無法判定最近是否有新公告、撤回或改期。

## 兩種回放

- 申報索引按每個 CIK 本機最後申報日作為回放日（2026-05-05 至 2026-06-26），按 60 日窗口檢查 8-K、6-K 和相應修訂及可用附件。512 個 CIK 中，13 個缺少索引，280 個缺少所需文件，216 個沒有找到預告，2 個需覆核，1 個找到日期。缺件不能視為公司沒有公告。
- 另按 historical_data.json 指向的 SEC 原文 URL 去重，用 CIK 和登記的發布申報編號核對路徑，再以各自申報日回放。2,536 個 URL 中 449 個缺少本機原文，3 個識別資料待核對，2,084 個成功讀取，涵蓋 498 個 CIK，申報日期由 2025-07-29 至 2026-10-22。結果為 2,061 個未找到、18 個需覆核、5 個明確日期。索引回放命中的文件也在這一組，不重複計算。

原先有 9 筆命中。檢視原文發現 Welltower 四份已發布財報的重複頁首包含日期，修正後排除。餘下 5 筆均檢查過發布語句，詳見[歷史預告清單](offline-notices.csv)。其中 4 筆來自同一家發行人 XYZ，不能據此估算全市場準確率。

## 待修正的歷史資料

RVTY 2025 Q4 在測試分支的歷史資料記為 2026-01-12。核對本機快取的 [1 月 12 日預告](https://www.sec.gov/Archives/edgar/data/31791/000003179126000003/q42025pre-earningspressrel.htm) 及 [2 月 2 日業績稿](https://www.sec.gov/Archives/edgar/data/31791/000003179126000007/q42025pressrelease.htm)，前者公布日程，後者才是業績發布。未更改原有歷史資料。

## 重跑

執行 `python replay_sec.py <官方附件快取目錄> <CIK索引目錄>`，輸入為本機 SHA-256 URL 命名的 gzip .body 和 CIKxxxxxxxxxx.json，結果分開寫入 .sec_cache/phase4d/offline-index.json 和 offline-documents.json。缺少檔案不會回退到網路請求。
