# Phase 4C 公司公告查核

2026 年 12 月 26 日美東時間，[GitHub Actions 第一次實測](https://github.com/ianhoutsai-afk/earnings-tracker/actions/runs/51926732733) 在提交 `62a6630` 完成。範圍為 516 個代號，僅查公司 IR，未查全市場 SEC，沒有更新公開網站。可查閱[逐代號結果及日期來源](comparison.csv)。

## 同一輪比較

兩組共用網頁快取和日期抽取規則，均未輸入人工日期與已知公告網址。靜態組沿用本次的重試、連結標籤與攔截頁辨識，關閉額外來源。此比較衡量增加來源的效果，不能單獨推算 GitHub 與本機的網路差異。

| 代號狀態 | 靜態 | 4C |
|---|---:|---:|
| 自動找到符合規則的發布日期 | 17 | 17 |
| 可讀，未找到充分證據 | 271 | 276 |
| 只有拒絕存取或限流回應 | 215 | 215 |
| 內容無法讀取 | 5 | 0 |
| 重新導向未核准網域 | 1 | 1 |
| 連線錯誤 | 1 | 1 |
| 公司身分待核 | 6 | 6 |

ARES、DG、ERIE、KKR、KHC 經瀏覽器載入後可讀，但仍沒有明確日期。215 個代號中，140 個僅收到 HTTP 403，75 個僅收到 HTTP 429。沒有可讀頁面和公司尚未公告是兩種不同情況。6 個待核代號為 AVB、SATS、EA、EQR、KVUE、PSKY。

| 類別 | 可讀紀錄 | 涵蓋代號 | 產生日期候選的代號 |
|---|---:|---:|---|
| RSS 或 Atom | 94 | 69 | FDXF、STZ、PLD |
| PDF | 24 | 12 | 無 |
| 動態頁 | 35 | 35 | FDXF、STZ |

同一代號可以有多筆紀錄，三類會重疊。另有 10 筆訂閱源、2 筆 PDF 無法解析。188 筆動態載入中有 152 筆失敗，1 筆仍不可讀。當次未細分載入失敗原因。這些是頁面紀錄，與上表依代號彙總的數字不能相加。

## 核對日期

12 月 19 日的 29 筆正例扣除已過期的 PAYX，兩組均有 12 筆與舊日期相同。[Kimco 於 12 月 21 日發布改期公告](https://investors.kimcorealty.com/news/detail/609/kimco-realty-announces-revised-date-for-its-fourth-quarter-earnings-conference-call)，內文明確改為 2027 年 2 月 11 日盤前。兩組都找到新日期。掃描後更新覆核檔，兩組均為 13/28。其餘 15 筆未命中，另有 FDXF、FRT、TFC、UNH 四筆樣本外候選。樣本曾用於制定規則，不能代表市場準確率。

## 實測後修正

- [Hershey 新入口](https://investors.thehersheycompany.com/) 本機成功讀取。[Northern Trust 新聞頁](https://www.northerntrust.com/united-states/about-us/media-resources) 和原投資者頁本機仍連線失敗。
- 同一主機的靜態請求依序執行，收到 429 後當日暫停該主機的後續靜態請求。瀏覽器限制核准網域及資源類型，另記 HTTP 狀態。沒有繞過驗證或存取限制。
- 以上變動只在本機驗證，未回填到本次 Actions 統計。動態讀取每代號最多一個入口，依賴其他網域或較慢載入的頁面仍可能漏查。PDF 僅擷取可選取的文字，排除加密或超限檔案。

## 重跑

使用 Python 3.11、已安裝的 Google Chrome 和支援瀏覽器沙盒的環境。在專案根目錄執行以下指令，最後一行日期需配合當次美東掃描日。新的查核結果寫入獨立目錄。

```sh
python3 -m pip install -r requirements-ir.txt
python3 -m unittest -q test_ir_events test_ir_scan test_ir_media
python3 ir_audit.py
python3 ir_report.py .sec_cache/audit 2026-12-26 .sec_cache/report
```

僅需自動掃描時可用 `python3 ir_scan.py --automatic-only --browser`。省略 `--browser` 可停用動態頁。工作流程只在測試分支的工作流程檔案變更時觸發。正式排程未接入。
