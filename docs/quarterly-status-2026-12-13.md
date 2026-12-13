# 2026 年 12 月 13 日自動更新核查

比較 [更新前 4f2488d](https://github.com/ianhoutsai-afk/earnings-tracker/commit/4f2488d) 與 [更新後 ab199dd](https://github.com/ianhoutsai-afk/earnings-tracker/commit/ab199dd)。本次檢查按股票代碼計數，共 516 個代碼。

## 五季完整度

| 指標 | 更新前 | 更新後 | 本次修正 |
| --- | ---: | ---: | ---: |
| 五季 EPS 和營收都有數值 | 510 | 508 | 510 |
| EPS 和營收都有數值的季度 | 2,570 | 2,568 | 2,570 |

[FDX](https://www.sec.gov/Archives/edgar/data/1048911/000104891126000108/fedexrecastexhibit991.htm) 和 [FDXF](https://www.sec.gov/Archives/edgar/data/2082247/000162828026054314/fdxf-cy2025cy2024recast.htm) 已按曆年重編。重掃時兩者各插入一筆缺 EPS 和營收的 2026-05-31 舊財年紀錄。FDX 還插入 2026-02-28。依截止日排序取五筆，因而擠掉兩者的 2025-09-30 和 FDX 的 2025-12-31。修正從更新前版本取回重編資料，保留重編公告連結。若舊期末落在較新季度的起訖期間內，兩者不能同時計作完整季度。

[FERG](https://www.sec.gov/Archives/edgar/data/2011641/000201164126000044/ferg-20260930.htm) 的 2025-10-31 與曆年第四季重疊，擠掉 2025-09-30。[AZO](https://www.sec.gov/Archives/edgar/data/866787/000117184326007951/exh_991.htm) 和 [KDP](https://www.sec.gov/Archives/edgar/data/1418135/000141813526000026/kdp-20260331.htm) 的季度標籤重複，分別恢復 2027 Q1 和 2026 Q1。這三家在修正前已有五筆帶數值的紀錄。

## 三項狀態

- reviewStatus 依申報編號、期末、缺漏欄位和說明重新比對。六家共十季有缺口說明。新申報或數字補齊會解除舊標記。
- parseStatus 反映候選公告解析情況，497 家有候選公告或欄位未完整解析。來源錯誤與延後檢查仍由原始 status 區分。
- coverageStatus 只看留存五季的官方美元營收與 GAAP 稀釋 EPS。pendingCompanies 僅統計數值未齊的公司。替代數字不計入。不同狀態可以同時成立。

舊統計把掃描狀態和缺值作聯集，498 家中有 490 家已經有完整數值，另 8 家缺值。當時看到的 496 家解析待處理還不含 TRGP，因為舊版人工標記蓋過其解析狀態。

## 同期數值差異待核對

兩個版本的 official_history.json 以代碼及期末配對。31 個代碼、57 季、60 個欄位不同。只列同一期且有變化的欄位，數字連結至當時紀錄的來源，營收以美元計，EPS 以每股美元計。這是版本差異，尚未逐筆判定哪個口徑正確。本次沿用更新後數值。

| 代碼 | 期末 | 欄位 | 更新前 | 更新後 |
| --- | --- | --- | ---: | ---: |
| AMCR | 2025-09-30 | EPS | [0.57](https://www.sec.gov/Archives/edgar/data/1748790/000174879026000031/amcr-20260930.htm) | [0.113](https://www.sec.gov/Archives/edgar/data/1748790/000174879025000036/amcr-20250930.htm) |
| APH | 2025-09-30 | EPS | [0.49](https://www.sec.gov/Archives/edgar/data/820313/000110465926120646/aph-20260930x10q.htm) | [0.97](https://www.sec.gov/Archives/edgar/data/820313/000110465925102142/aph-20250930x10q.htm) |
| APH | 2026-03-31 | EPS | [0.36](https://www.sec.gov/Archives/edgar/data/820313/000110465926054128/aph-20260331x10q.htm) | [0.72](https://www.sec.gov/Archives/edgar/data/820313/000110465926054128/aph-20260331x10q.htm) |
| APH | 2026-06-30 | EPS | [0.69](https://www.sec.gov/Archives/edgar/data/820313/000110465926089194/aph-20260630x10q.htm) | [1.37](https://www.sec.gov/Archives/edgar/data/820313/000110465926089194/aph-20260630x10q.htm) |
| APTV | 2025-09-30 | 營收 | [3,127,000,000](https://www.sec.gov/Archives/edgar/data/1521332/000152133226000075/aptv-20260930.htm) | [5,212,000,000.0](https://www.sec.gov/Archives/edgar/data/1521332/000152133225000051/aptv-20250930.htm) |
| APTV | 2025-12-31 | 營收 | [3,084,000,000](https://www.sec.gov/Archives/edgar/data/1521332/000152133226000071/aptvq32026ex991.htm) | [5,153,000,000.0](https://www.sec.gov/Archives/edgar/data/1521332/000152133226000009/aptv-20251231.htm) |
| BAC | 2025-09-30 | EPS | [1.04](https://www.sec.gov/Archives/edgar/data/70858/000007085826000548/bac-20260930.htm) | [1.06](https://www.sec.gov/Archives/edgar/data/70858/000007085825000405/bac-20250930.htm) |
| BAC | 2025-09-30 | 營收 | [29,040,000,000](https://www.sec.gov/Archives/edgar/data/70858/000007085826000548/bac-20260930.htm) | [28,088,000,000.0](https://www.sec.gov/Archives/edgar/data/70858/000007085825000405/bac-20250930.htm) |
| BDX | 2025-12-31 | 營收 | [4,486,000,000](https://www.sec.gov/Archives/edgar/data/10795/000162828026023185/ex991042026.htm) | [5,252,000,000.0](https://www.sec.gov/Archives/edgar/data/10795/000001079526000005/bdx-20251231.htm) |
| BE | 2025-09-30 | EPS | [-0.1](https://www.sec.gov/Archives/edgar/data/1664703/000162828025046745/ex991_q32025financialresul.htm) | [-100.0](https://www.sec.gov/Archives/edgar/data/1664703/000162828025046844/be-20250930.htm) |
| BKNG | 2025-09-30 | EPS | [3.38](https://www.sec.gov/Archives/edgar/data/1075531/000107553126000044/q3-26bkngearningsrelease.htm) | [84.41](https://www.sec.gov/Archives/edgar/data/1075531/000107553125000051/bkng-20250930.htm) |
| CBRE | 2025-09-30 | 營收 | [10,221,000,000](https://www.sec.gov/Archives/edgar/data/1138118/000113811826000031/cbre-20260930.htm) | [10,258,000,000.0](https://www.sec.gov/Archives/edgar/data/1138118/000113811825000025/cbre-20250930.htm) |
| CRWD | 2025-10-31 | EPS | [-0.03](https://www.sec.gov/Archives/edgar/data/1535527/000153552726000038/crwd-20261031.htm) | [-0.14](https://www.sec.gov/Archives/edgar/data/1535527/000153552725000033/crwd-20251031.htm) |
| CRWD | 2026-04-30 | EPS | [0.03](https://crowdstrike.gcs-web.com/static-files/83d751f5-9d8a-4c79-8419-7f952b668d0c) | [0.11](https://www.sec.gov/Archives/edgar/data/1535527/000153552726000025/crwd-20260430.htm) |
| DD | 2025-09-30 | EPS | [-0.88](https://www.sec.gov/Archives/edgar/data/1666700/000166670026000060/dd-20260930.htm) | [-0.29](https://www.sec.gov/Archives/edgar/data/1666700/000166670025000061/dd-20250930.htm) |
| DD | 2025-09-30 | 營收 | [1,795,000,000](https://www.sec.gov/Archives/edgar/data/1666700/000166670026000060/dd-20260930.htm) | [3,072,000,000.0](https://www.sec.gov/Archives/edgar/data/1666700/000166670025000061/dd-20250930.htm) |
| DD | 2026-03-31 | EPS | [1.17](https://www.sec.gov/Archives/edgar/data/1666700/000166670026000029/exhibit991enrschedules-1q26.htm) | [0.39](https://www.sec.gov/Archives/edgar/data/1666700/000166670026000031/dd-20260331.htm) |
| EBAY | 2025-09-30 | EPS | [1.34](https://www.sec.gov/Archives/edgar/data/1065088/000106508826000212/ebay-20260930.htm) | [1.35](https://www.sec.gov/Archives/edgar/data/1065088/000106508825000127/ebay-20250930.htm) |
| EMR | 2025-09-30 | EPS | [1.08](https://www.sec.gov/Archives/edgar/data/32604/000003260426000054/emr-20260930.htm) | [1.12](https://www.sec.gov/Archives/edgar/data/32604/000003260425000087/emr-20250930.htm) |
| EMR | 2025-12-31 | EPS | [1.08](https://www.sec.gov/Archives/edgar/data/32604/000003260426000054/emr-20260930.htm) | [1.07](https://www.sec.gov/Archives/edgar/data/32604/000003260426000007/emr-20251231.htm) |
| GOOG | 2025-09-30 | EPS | [2.86](https://www.sec.gov/Archives/edgar/data/1652044/000165204425000091/goog-20250930.htm) | [2.87](https://www.sec.gov/Archives/edgar/data/1652044/000165204425000091/goog-20250930.htm) |
| GOOG | 2026-09-30 | EPS | [2.11](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm) | [2.12](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm) |
| GOOGL | 2026-03-31 | EPS | [5.12](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000048/goog-20260331.htm) | [5.11](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000048/goog-20260331.htm) |
| GOOGL | 2026-06-30 | EPS | [9.12](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000071/goog-20260630.htm) | [9.11](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000071/goog-20260630.htm) |
| HIG | 2025-09-30 | 營收 | [6,946,000,000](https://www.sec.gov/Archives/edgar/data/874766/000087476626000079/ex992ifs9302026.htm) | [7,232,000,000.0](https://www.sec.gov/Archives/edgar/data/874766/000087476625000107/hig-20250930.htm) |
| HIG | 2026-03-31 | 營收 | [6,941,000,000](https://www.sec.gov/Archives/edgar/data/874766/000087476626000079/ex992ifs9302026.htm) | [7,226,000,000.0](https://www.sec.gov/Archives/edgar/data/874766/000087476626000037/hig-20260331.htm) |
| HON | 2025-12-31 | EPS | [-0.36](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/hon-20251231.htm) | [-0.18](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/hon-20251231.htm) |
| HON | 2026-03-31 | EPS | [2.57](https://www.sec.gov/Archives/edgar/data/773840/000077384026000055/exhibit99-q12026earningsre.htm) | [1.29](https://www.sec.gov/Archives/edgar/data/773840/000077384026000057/hon-20260331.htm) |
| HON | 2026-03-31 | 營收 | [4,823,000,000](https://www.sec.gov/Archives/edgar/data/773840/000077384026000084/exhibit992-junexwintersupp.htm) | [9,143,000,000.0](https://www.sec.gov/Archives/edgar/data/773840/000077384026000057/hon-20260331.htm) |
| KEY | 2025-09-30 | 營收 | [1,886,000,000](https://www.sec.gov/Archives/edgar/data/91576/000009157625000118/a3q25earningsrelease.htm) | [1,895,000,000.0](https://www.sec.gov/Archives/edgar/data/91576/000162828025048757/key-20250930.htm) |
| KEY | 2026-03-31 | 營收 | [1,945,000,000](https://www.sec.gov/Archives/edgar/data/91576/000009157626000013/a1q26earningsrelease.htm) | [1,953,000,000.0](https://www.sec.gov/Archives/edgar/data/91576/000162828026030507/key-20260331.htm) |
| KEY | 2026-06-30 | 營收 | [1,956,000,000](https://www.sec.gov/Archives/edgar/data/91576/000009157626000017/a2q26earningsrelease.htm) | [1,964,000,000.0](https://www.sec.gov/Archives/edgar/data/91576/000162828026052671/key-20260630.htm) |
| KEY | 2026-09-30 | 營收 | [2,044,000,000](https://www.sec.gov/Archives/edgar/data/91576/000009157626000020/a3q26earningsrelease.htm) | [2,052,000,000.0](https://www.sec.gov/Archives/edgar/data/91576/000009157626000023/key-20260930.htm) |
| KLAC | 2025-09-30 | EPS | [0.85](https://www.sec.gov/Archives/edgar/data/319201/000031920126000034/klac-20260930.htm) | [8.47](https://www.sec.gov/Archives/edgar/data/319201/000031920125000034/klac-20250930.htm) |
| KLAC | 2025-12-31 | EPS | [0.87](https://www.sec.gov/Archives/edgar/data/319201/000031920126000034/klac-20260930.htm) | [8.68](https://www.sec.gov/Archives/edgar/data/319201/000031920126000008/klac-20251231.htm) |
| KLAC | 2026-03-31 | EPS | [0.91](https://www.sec.gov/Archives/edgar/data/319201/000031920126000034/klac-20260930.htm) | [9.12](https://www.sec.gov/Archives/edgar/data/319201/000031920126000016/klac-20260331.htm) |
| LHX | 2026-01-02 | 營收 | [5,648,000,000](https://www.sec.gov/Archives/edgar/data/202058/000020205826000008/exhibit991q4cy25earnings.htm) | [21,865,000,000.0](https://www.sec.gov/Archives/edgar/data/202058/000020205826000015/hrs-20260102.htm) |
| LII | 2025-09-30 | EPS | [7.38](https://www.sec.gov/Archives/edgar/data/1069202/000106920226000096/lii-20260930.htm) | [6.98](https://www.sec.gov/Archives/edgar/data/1069202/000106920225000048/lii-20250930.htm) |
| MPWR | 2025-09-30 | EPS | [3.74](https://www.sec.gov/Archives/edgar/data/1280452/000162828026069440/mpwr-20260930.htm) | [3.71](https://www.sec.gov/Archives/edgar/data/1280452/000143774925033332/mpwr20250930_10q.htm) |
| NDAQ | 2025-09-30 | 營收 | [1,979,000,000](https://www.sec.gov/Archives/edgar/data/1120193/000112019326000020/ndaq-20260930.htm) | [1,958,000,000.0](https://www.sec.gov/Archives/edgar/data/1120193/000162828025046006/ndaq-20250930.htm) |
| NFLX | 2025-09-30 | EPS | [0.59](https://www.sec.gov/Archives/edgar/data/1065280/000106528026000291/nflx-20260930.htm) | [5.87](https://www.sec.gov/Archives/edgar/data/1065280/000106528025000406/nflx-20250930.htm) |
| NOW | 2025-09-30 | EPS | [0.48](https://www.sec.gov/Archives/edgar/data/1373715/000137371526000096/now-20260930.htm) | [2.4](https://www.sec.gov/Archives/edgar/data/1373715/000137371525000309/now-20250930.htm) |
| OXY | 2025-09-30 | 營收 | [5,519,000,000](https://www.sec.gov/Archives/edgar/data/797468/000162828026072198/oxy-20260930.htm) | [6,624,000,000.0](https://www.sec.gov/Archives/edgar/data/797468/000162828025051071/oxy-20250930.htm) |
| RSG | 2025-09-30 | 營收 | [4,212,000,000](https://www.sec.gov/Archives/edgar/data/1060391/000162828025047655/rsg-20250930.htm) | [4,827,000,000.0](https://www.sec.gov/Archives/edgar/data/1060391/000162828025047655/rsg-20250930.htm) |
| RSG | 2026-03-31 | 營收 | [4,113,000,000](https://www.sec.gov/Archives/edgar/data/1060391/000106039126000212/rsg-20260331.htm) | [4,699,000,000.0](https://www.sec.gov/Archives/edgar/data/1060391/000106039126000212/rsg-20260331.htm) |
| RSG | 2026-06-30 | 營收 | [4,430,000,000](https://www.sec.gov/Archives/edgar/data/1060391/000106039126000275/rsg-20260630.htm) | [5,076,000,000.0](https://www.sec.gov/Archives/edgar/data/1060391/000106039126000275/rsg-20260630.htm) |
| RSG | 2026-09-30 | 營收 | [4,559,000,000](https://www.sec.gov/Archives/edgar/data/1060391/000106039126000327/rsg-20260930.htm) | [5,205,000,000.0](https://www.sec.gov/Archives/edgar/data/1060391/000106039126000327/rsg-20260930.htm) |
| SNDK | 2025-10-03 | EPS | [0.09](https://www.sec.gov/Archives/edgar/data/2023554/000162828026068601/R23.htm) | [0.75](https://www.sec.gov/Archives/edgar/data/2023554/000162828025050698/sndk-20251003.htm) |
| SNDK | 2026-01-02 | EPS | [0.64](https://www.sec.gov/Archives/edgar/data/2023554/000162828026004407/sndk-20260102.htm) | [5.15](https://www.sec.gov/Archives/edgar/data/2023554/000162828026004407/sndk-20260102.htm) |
| SNDK | 2026-04-03 | EPS | [2.88](https://www.sec.gov/Archives/edgar/data/2023554/000162828026029401/sndk-20260403.htm) | [23.03](https://www.sec.gov/Archives/edgar/data/2023554/000162828026029401/sndk-20260403.htm) |
| SNDK | 2026-10-02 | EPS | [6.58](https://www.sec.gov/Archives/edgar/data/2023554/000162828026068601/R23.htm) | [52.6](https://www.sec.gov/Archives/edgar/data/2023554/000162828026068601/sndk-20261002.htm) |
| TPL | 2025-09-30 | EPS | [1.76](https://www.texaspacific.com/investors/sec-filings/all-sec-filings/content/0001811074-26-000077/tpl-20260930.htm) | [5.27](https://www.sec.gov/Archives/edgar/data/1811074/000181107425000096/tpl-20250930.htm) |
| USB | 2025-09-30 | 營收 | [7,300,000,000](https://www.sec.gov/Archives/edgar/data/36104/000003610425000064/usb-20250930.htm) | [7,329,000,000.0](https://www.sec.gov/Archives/edgar/data/36104/000003610425000064/usb-20250930.htm) |
| USB | 2026-03-31 | 營收 | [7,260,000,000](https://www.sec.gov/Archives/edgar/data/36104/000003610426000024/usb-20260331.htm) | [7,288,000,000.0](https://www.sec.gov/Archives/edgar/data/36104/000003610426000024/usb-20260331.htm) |
| USB | 2026-06-30 | 營收 | [7,686,000,000](https://www.sec.gov/Archives/edgar/data/36104/000003610426000044/usb-20260630.htm) | [7,712,000,000.0](https://www.sec.gov/Archives/edgar/data/36104/000003610426000044/usb-20260630.htm) |
| USB | 2026-09-30 | 營收 | [7,948,000,000](https://www.sec.gov/Archives/edgar/data/36104/000003610426000058/usb-20260930.htm) | [7,970,000,000.0](https://www.sec.gov/Archives/edgar/data/36104/000003610426000058/usb-20260930.htm) |
| VMRK | 2025-09-30 | EPS | [0.96](https://www.sec.gov/Archives/edgar/data/906107/000119312526453735/vmrk-20260930.htm) | [0.76](https://www.sec.gov/Archives/edgar/data/906107/000119312525258599/eqr-20250930.htm) |
| VMRK | 2026-03-31 | EPS | [0.83](https://www.sec.gov/Archives/edgar/data/915912/000091591226000012/avb-20260331.htm) | [0.24](https://www.sec.gov/Archives/edgar/data/906107/000119312526197417/eqr-20260331.htm) |
| VMRK | 2026-06-30 | EPS | [0.4](https://www.sec.gov/Archives/edgar/data/915912/000091591226000020/avb-20260630.htm) | [0.3](https://www.sec.gov/Archives/edgar/data/906107/000119312526326170/eqr-20260630.htm) |
| ZTS | 2025-09-30 | 營收 | [2,422,000,000](https://www.sec.gov/Archives/edgar/data/1555280/000155528026000050/zts-20260930.htm) | [2,400,000,000.0](https://www.sec.gov/Archives/edgar/data/1555280/000155528025000274/zts-20250930.htm) |
