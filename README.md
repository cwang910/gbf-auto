# GBF 自動刷本（Granblue Fantasy）

Windows 桌面腳本：一鍵自動循環打「救援依頼一覧」的 シエテＨＬ。

## 流程

1. 在「救援依頼一覧」重新整理
2. 依 HP 門檻揀卡：`count ≤2 → HP ≥50`；`3–4 → HP ≥70`；`5 → HP ≥90`
3. 點卡 → 編成 OK → TURN 1 → F5 → 點 FULL → F5 … 直到 TURN 2
4. 用書籤「本」返「救援依頼一覧」→ 下一輪

## 檔案

| 檔案 | 用途 |
|---|---|
| `gbf_auto.py` | 主程式（ctypes 滑鼠鍵盤 + PIL 畫面比對 + PowerShell UIA 讀文字） |
| `uia.ps1` | UI Automation 輔助：讀 Chrome Document 文字、Invoke 書籤「本」、按同名 Button |
| `ref_turn1.png` | TURN 1 標籤的模板圖（normalized correlation） |
| `GBF自動刷本.bat` | 桌面入口 |

## 需求

- Windows 10/11、Chrome 已登入 GBF
- Python 3 + `Pillow` + `numpy`
- Windows PowerShell 5（UIAutomationClient）
- Chrome 遊戲視窗 **598×1004**（座標／裁切依此版面調校；改窗大小要重新校）
- 高 DPI 縮放、Chrome 縮放或書籤列狀態改動會令 HP 條／TURN 模板裁切框失效，要重新校（`--dry` 會印 `turn_sim`）

## 用法

1. 改 `GBF自動刷本.bat` 內的 Python 路徑
2. 雙擊 bat
3. 停止：console 按 `Ctrl+C`，或直接關窗

## 防護

- 滑鼠路徑、click 落點全程 clamp 在 Chrome **網頁內容區**（避開分頁列／網址列／書籤列／窗邊）
- 點擊前確認目標喺虛擬螢幕範圍內；視窗被移出螢幕就唔撳，唔會夾硬點邊緣
- 每次 click／按鍵前確認 GBF Chrome 係 foreground，唔係就唔送 input
- 連續 click 有 ±4px 抖動、彎曲游標軌跡、按壓時長／間隔 0–2 秒隨機
- 遇到「参戦人数が上限」彈窗會自動 OK；勝利結算（獲得經驗値 → QUEST RESULT → 救援依頼一覧へ）會自動行完
- 「回復」「奥義温存」等遊戲內按鈕不會主動撳

## 設定與復原

- 主要可調設定集中在 `gbf_auto.py` 頂部的 `CFG`：Raid 名稱、HP 門檻、彈窗座標、未知畫面熔斷次數、turn 相似度門檻
- Chrome 重開／handle 失效會自動重新搵窗；連續 3 次搶唔到 foreground 亦會重新搵窗
- 連續 15 次 `unknown screen` 會放棄本輪返外層（`CFG['unknown_screen_limit']` 可調）；同一 streak 只保留第一張 `debug_lowsim.png`
- `python gbf_auto.py --dry` 會印出 `turn_sim`；喺 TURN1 畫面應該接近 1.0，低過 `CFG['turn_ready_sim']` 就要重新對模板／裁切框
- 書籤返嚟「救援検索」如果停咗喺設定3，會自動撳設定4（シエテＨＬ）再更新列表
- 撳 FULL 後會等回合自然轉（最多約 45 秒）先再 reload；太快 F5 會打斷攻擊、卡返 TURN1
- 列表更新後會確認文字真係變咗先讀卡，避免用舊卡誤撳已完結嘅 raid（見到「終了しているマルチバトル」會自動撳 OK）

## 備註

- 只供個人備份／研究用途；自動化可能違反遊戲條款，自行衡量風險。
- `gbf_auto.log` 是運行 log；`debug_*.png` 是除錯截圖，不入 repo。
