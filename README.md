# GBF 自動刷本（Granblue Fantasy）

Windows 桌面腳本：一鍵自動循環打「救援依頼一覧」的 シエテＨＬ。

英文版大巴救援另設 [Raid Desk 使用說明](RAID_DESK.md)。雙擊 `RaidDesk.bat` 開啟圖形介面，支援離線檢查、計時及手動啟動參戰。原有日文七劍入口不變。請勿同時執行兩個工具。

## 流程

1. 在「救援依頼一覧」重新整理
2. 依 HP 門檻揀卡：`count ≤2 → HP ≥50`；`3–4 → HP ≥70`；`5 → HP ≥90`；`6/6` 滿員會跳過
   頭 4 張都唔啱就 PageDown 向下掃埋其餘卡片（由 UIA 倒數文字 y 對返血條，唔靠固定 4 格）
3. 點卡 → 編成 OK → TURN 1 → F5 → FULL → 等回合自然轉到 TURN 2
4. 用書籤「本」返「救援依頼一覧」→ 下一輪

## 檔案

| 檔案 | 用途 |
|---|---|
| `gbf_auto.py` | 主程式（ctypes 滑鼠鍵盤 + PIL 畫面比對 + PowerShell UIA 讀文字） |
| `uia.ps1` | UI Automation 輔助：讀 Chrome Document 文字、Invoke 書籤「本」、按同名 Button |
| `ref_turn1.png` | TURN 1 標籤的模板圖（normalized correlation） |
| `GBF自動刷本.bat` | 桌面入口（以 `%~dp0` 定位所在資料夾） |
| `tests/test_logic.py` | 唔開遊戲都跑得嘅離線回歸測試 |

## 需求

- Windows 10/11、Chrome 已登入 GBF
- Python 3 + `Pillow` + `numpy`
- Windows PowerShell 5（UIAutomationClient）
- Chrome 遊戲視窗 **598×1004**（座標／裁切依此版面調校；改窗大小要重新校）
- 高 DPI 縮放、Chrome 縮放或書籤列狀態改動會令 HP 條／TURN 模板裁切框失效，要重新校（`--dry` 會印 `turn_sim`）

## 用法

1. 雙擊 `GBF自動刷本.bat`（會自動用 `.venv`、`py -3` 或 `python`；缺檔案／缺套件會提示）
2. 停止：console 按 `Ctrl+C`，或直接關窗
3. 離線測試：`python -m unittest discover -s tests -v`

## 防護

- 滑鼠路徑、click 落點全程 clamp 在 Chrome **網頁內容區**（避開分頁列／網址列／書籤列／窗邊）
- 點擊前確認目標喺虛擬螢幕範圍內；視窗被移出螢幕就唔撳，唔會夾硬點邊緣
- 每次 click／按鍵前確認 GBF Chrome 係 foreground、標題仍然係 GBF 分頁；切換分頁、失焦或者游標被移走就唔送 input
- **CAPTCHA 安全停止**：一見到「Access Verification」／「Enter the verification below」等字樣就即刻停止所有輸入（`CaptchaDetected`），預設只記錄停止原因。若自行開啟 `save_captcha_screenshot` 才會嘗試在本機儲存 `captcha_stop.png`；唔會嘗試自動填，請人手完成驗證後再重新啟動
- 連續 click 有 ±4px 抖動、彎曲游標軌跡、按壓時長／間隔 0–2 秒隨機
- 遇到「参戦人数が上限」彈窗會自動 OK；勝利結算（獲得経験値 → QUEST RESULT → 救援依頼一覧へ）會自動行完
- 「回復」「奥義温存」等遊戲內按鈕不會主動撳

## 設定與復原

- 主要可調設定集中在 `gbf_auto.py` 頂部的 `CFG`：Raid 名稱、HP 門檻、彈窗座標、未知畫面熔斷次數、turn 相似度門檻
- Chrome 重開／handle 失效會自動重新搵窗；連續 3 次搶唔到 foreground 亦會重新搵窗
- 連續 15 次 `unknown screen` 會停止所有輸入，等人工處理（`CFG['unknown_screen_limit']` 可調）。文字顯示存取驗證、讀取失敗或無法確認起始列表時立即停止
- `python gbf_auto.py --dry` 會印出 `turn_sim`；喺 TURN1 畫面應該接近 1.0，低過 `CFG['turn_ready_sim']` 就要重新對模板／裁切框
- 書籤返嚟「救援検索」如果停咗喺設定3，會自動撳設定4（シエテＨＬ）再更新列表
- 撳 FULL 後會等回合自然轉（最多約 45 秒）先再 reload；太快 F5 會打斷攻擊、卡返 TURN1
- 列表更新後會確認文字真係變咗先讀卡，避免用舊卡誤撳已完結嘅 raid（見到「終了しているマルチバトル」會自動撳 OK）
- 滿員（6/6）隊伍唔會撿；文字解析失敗會保留原本格仔，唔會將下一張卡嘅人數配去上一條血條
- 每次真正送 click／F5／Ctrl+Home／PageDown 前用零成本方式確認 GBF 標題、foreground、游標；CAPTCHA 頁標題會變成英文，所以會即刻擋住 input；主流程每次 `read_text()` 仍會 raise `CaptchaDetected`（唔再每次 input 都 spawn 一次 PowerShell）
- 減少重複動作：主流程 Ctrl+Home 後掃 list 唔會再 Ctrl+Home 多一次；click 只取一次 window rect；回列表改做 poll 列表 tab，唔再固定等一大段時間
- 書籤「本」會用 named `-Hwnd` 傳正確窗口，並確認列表頁嘅 `新着マルチ`／`救援検索` tab 先當返回成功
- `uia.ps1` 用 UTF-8 BOM 儲存，Windows PowerShell 5.1 喺非 UTF-8 代碼頁都解析到
- 清單會由頂掃到底：`find_candidate_on_list()` 每個 scroll step 用 UIA layout 對血條；`CFG['list_scroll_max']` 控制次數，`CFG['hp_bar_offset']` 係倒數文字到血條中心嘅 pixel 校正

## 備註

- 只供個人備份／研究用途；自動化可能違反遊戲條款，自行衡量風險。
- `gbf_auto.log` 記錄狀態和匿名卡片數據。程式不再記錄完整頁面文字、玩家名稱，預設不保存除錯截圖。若 Windows 原則限制執行 PowerShell，請保留限制。
