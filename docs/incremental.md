# 增量更新、發布與復原

唯一的定時財報工作為 Official Quarterly History。每小時第 17 分鐘排程，UTC 01:17 同時查日程，星期日該次做全量核對。實際啟動時間可能延後。Earnings Tracker Update 保留為手動全量入口。所有寫入工作共用 earnings-data-write。main 前進時停止舊版本發布，不自動重套舊資料。

## 更新範圍

- 財報窗口內、近期已公布、上次失敗、延期或超過 24 小時未檢查的發行人進入 SEC 檢查。相同 CIK 共用查詢。NVDA 另用官方新聞室。
- 申報清單與已保存的 accession 比對。新 8-K Item 2.02 或 10-Q/K（含修訂）觸發解析。週核對、快取失效、來源失敗及待補查的情況可以重讀舊公告。暫時性連線錯誤最多重試兩次，間隔 2、4 秒。
- 進度依 CIK 寫入 .sec_cache/official/progress，綁定當前官方紀錄。快取成功保存後可續跑。強制中止或快取遭清除時，從最近發布版本重查。快取不能代替已發布財報。
- 同一季數值不一致時保留原值。只有較晚、同期間且能追溯至該修訂文件的 10-Q/A 或 10-K/A 才可自動修訂。Actions 的 official-quarterly-check 內有 changes.json、retry.json 和掃描摘要，可查新舊值、衝突與待處理公司。長期版本由 Git 和 Release 快照保存。

## 發布

先比對掃描前備份與候選資料，拒絕沒有對應新證據的改動、未核准的數值更改、異常刪除及單次超過 50 個代號的歷史變更。50 是預設人工覆核門檻，大量集中發報時可能需要拆批或另行審核。只有檢查時間改變不發布。首次分檔、日程到期與來源狀態變更可觸發發布。

保留彙總 JSON 作為相容及復原格式。執行 `node scripts/build-site.mjs . . --data-only` 產生 site-summary.json 與 company-history/<ticker>.json，內容不變的檔案不重寫。執行 `node scripts/verify-site.mjs .` 全量比對。舊站尚未分檔時首頁仍可讀取彙總檔。正式發布後以 scripts/check-live.py 比對四份公開資料、首頁索引及八個代表性代號。

## 復原

1. 在獨立工作目錄選取已知正常的 earnings-data 快照。執行 `SNAPSHOT_TAG=<完整標籤> bash scripts/release-data.sh restore`，需提供 GITHUB_REPOSITORY 及 gh 讀取權限。摘要不符、ZIP 損壞或 JSON 型別錯誤會中止。另可從對應 Git 版本取回 sp500_mapping.json，該檔不在五檔壓縮包內。
2. 執行 `python validate_quarterly_data.py --snapshot-date`，再重新產生並驗證分檔。確認公司集合與已核實數值後才發布。避免自動回退造成最新財報被舊快照覆蓋。
3. Branch Pages 以審核後的資料修復提交復原。Workflow Pages 可指定 snapshot_tag 手動部署舊版本，後續排程仍會從最新 Release 開始，須另行修復資料來源。
