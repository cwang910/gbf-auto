# GBF Raid Desk

Windows 桌面工具，支援英文版「Backup Requests → Finder」的 Wings of Terror (Impossible)（大巴，30 人）。新介面把截圖檢查、視窗唯讀檢查、本機計時和參戰分開。開啟程式不會自行按鍵。舊日文七劍入口保留在下方。

**帳號風險**　[GBF 服務條款第 11 條](https://granbluefantasy.com/en/terms/)禁止使用、製作和分發未獲授權且影響服務的外部工具。使用自動操作可能會導致帳號受限。離線檢查不需要登入。休息計時與遊戲伺服器無關，無法保證避免處罰。

## 開始前

需要 Windows 10 或 11 x64、Google Chrome、Windows PowerShell 5.1，原始碼版另需 Python 3.12 x64（包含 Tk）。雙擊 `GBF自動刷本.bat` 在本機目錄建立虛擬環境，首次下載依賴及 [tessdata_fast 英文模型](https://github.com/tesseract-ocr/tessdata_fast)。模型使用固定版本並驗證 SHA-256。所有畫面分析在本機進行。

1. 先用「打开截图检查」匯入英文 Finder 或參戰確認截圖。畫面須包含 Finder 標籤、刷新按鈕、完整卡片，或者完整編成和 Cancel／OK。
2. 「只读检查窗口」提供 5 秒讓你切換至前台 Chrome。檢查網域、可讀文字、目標及視窗位置，不會點擊。
3. 「开始参战」需要再次確認。每次預設只嘗試一場，可能消耗 EP。按 F8 或切走視窗停止。遇到存取驗證、不能辨識的畫面、失焦、卡片變動或操作逾時，請人工確認，程式不會自動解題或繼續點擊。

| 設定 | 行為 |
| --- | --- |
| 參戰選擇 | 標題和人數上限必須吻合，排除滿員、缺值和低血量。從可見合格卡片中，優先選 HP 較高者，平手時選人較少者。血量為畫面估算 |
| 隊伍 | 沿用遊戲當前編成。可選本機圖片核對，從不主動切換角色、武器或召喚石 |
| EP | 交給遊戲處理，自動回復通知期間等待，要求人工補給時停止。程式不會點擊補給 |
| 刷新 | 預設關閉。開啟後，只有全部卡片確認已滿或低於最低血量才會等待再刷新。空頁、讀取失敗和錯誤提示一律停下 |
| 連續模式 | 預設關閉。開啟後，進入戰鬥只等待，玩家自行完成戰鬥和返回 Finder。偵測到列表後再選下一場，不會操作大巴戰鬥或結算 |
| 計時 | 只計本次開啟程式期間的參戰及計時模式累計運行時間。預設 45 分鐘，可改。每次暫停 15 至 45 分鐘，結束時提醒，須手動開始。程式不關 Chrome、不登出，退出後計時清零 |

## 本機隊伍參考

預設無須登記。若要啟用，先選好要保留的隊伍，在英文版參戰確認頁把角色、主召、主手、Cancel 和 OK 一併截入。在專案目錄執行以下指令，把路徑換成自己的圖片。

```powershell
.\.venv\Scripts\python.exe register_team.py "my-party.png"
```

只保存選定區域的低解析度顏色特徵至 `profiles/fire.local.json`，不保存整張截圖。比較隊伍名稱、Set 選擇狀態、火屬性圖示位置、六格頭像、主召及主手，不比較好友名稱和支援召喚石。版面、造型和圖片變更可能引起誤判，這項功能無法驗證整個武器盤、角色 ID 或技能等級。個人參考及原始截圖不應提交到 Git。

## 擴充與驗證

- `raids.json` 每個項目提供 `display`、英文遊戲原題 `title`、`capacity` 和 `min_hp`。新增其他副本時不要沿用大巴專用 `reference`。相同紅色卡片版面可先用截圖測試。其他版面需另加定位規則及測試。
- `raid_vision.py` 負責圖像定位和本機 OCR。卡片先按可見列定位，文字與圖像一致時可使用 Windows UI Automation 人數。OCR 依座標配對，避免漏讀一行後錯位。
- `raid_session.py` 控制參戰、等待、停止和休息。`windows_local.py` 和 `uia.ps1` 核對前台視窗、遊戲網域及輸入位置。若系統限制 PowerShell、Chrome 沒提供頁面文字或有多個可見文件，工具會拒絕操作。
- `Build-Windows.bat` 在 Windows 打包 PyInstaller 目錄版，需保留整個輸出目錄。個人參考不會自動打包。`packaging/launcher.c` 則是可攜版的原生啟動器，使用旁邊的 Python 執行環境。

以下指令使用已安裝依賴的 Python，預設只跑離線測試。另設 `LIST_IMAGE`、`PARTY_IMAGE` 兩個環境變數，分別指向五列大巴樣本及已登記的參戰頁，可重跑樣本測試。原始樣本不隨原始碼公開。

```powershell
python prepare_ocr.py
python check_local.py
python -m unittest discover -s tests -v
python raid_desk.py --inspect "finder.webp" "party.webp"
```

## 日文七劍相容模式

`python gbf_auto.py --dry` 在 5 秒後唯讀檢查。舊有 598 × 1004 日文版流程改用明確的 `--siete` 參數啟動，須手動選好七劍救援篩選，仍使用原有 TURN 模板、FULL 及書籤「本」。舊模式取消自動搶回前台、未知頁重試、寫入完整畫面和玩家名稱。原來自動切換搜尋條件或關閉不明彈窗的行為改為停止交由玩家確認。桌面實機流程尚待 Windows 測試。
