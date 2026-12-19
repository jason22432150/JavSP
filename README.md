![JavSP](./image/JavSP.svg)

# JavSP — 維護分支

本儲存庫為 [Yuukiy/JavSP](https://github.com/Yuukiy/JavSP) 的 fork，保留原專案授權與歷史紀錄。本維護分支著重 Python CLI 架構、檔案操作安全、依賴管理、終端機輸出及跨平台驗收。不提供 WebUI。

[![日常 CI](https://img.shields.io/github/actions/workflow/status/jason22432150/JavSP/test-basic-funcs.yml?branch=main)](https://github.com/jason22432150/JavSP/actions/workflows/test-basic-funcs.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-green.svg)

## 環境與驗證

建議 Python 3.12；專案宣告支援 Python 3.11.5 至 3.12.x，日常 CI 使用 Ubuntu + Python 3.12。Windows、macOS 15 與 Linux 執行檔使用 cx_Freeze 驗收。依賴以 `uv.lock` 為準。

在已取得本專案的目錄內執行：

```bash
uv --version
uv python install 3.12
uv sync --locked
uv run javsp --help
uv run javsp --output-demo --plain
```

直接執行掃描
```bash
uv python install 3.12
uv python pin 3.12
uv sync --locked
uv run javsp -c ./config.yml
```

第一行確認 uv 已安裝；第二行準備 Python 3.12；第三行同步鎖定依賴與虛擬環境；第四行列出支援參數；第五行以虛構資料預覽日誌與摘要，不執行實際作業、不寫入日誌或報告，也不需要網路。若已有相容 Python，不必重複安裝。

## 設定與資料安全

- `config.yml`：既有設定格式；`-c / --config` 可指定設定檔。舊版 INI 遷移工具為 [config_migration.py](tools/config_migration.py)，先備份舊設定。
- 設定、日誌與報告可能含私人資訊；請勿將憑證或個人設定提交至 Git。不要在未備份的正式資料上測試。
- 檔案操作已有防覆蓋及路徑驗證，但不提供跨檔案交易回滾保證。網路儲存裝置及真實作業仍需使用者自行驗收。
- 更多歷史說明請參考原專案 [Wiki](https://github.com/Yuukiy/JavSP/wiki)。

## 終端機輸出

| 參數 | 用途 |
|---|---|
| `--output-mode quiet` | 顯示警告、錯誤及必要摘要 |
| `--output-mode normal` | 預設，一般資訊與重要事件 |
| `--output-mode verbose` | 增加來源模組名稱 |
| `--output-mode debug` | 顯示 DEBUG 資訊 |
| `--plain` | 關閉色彩與主要動態進度 |
| `--no-color` | 停用色彩，仍允許動態進度 |
| `--output-demo` | 離線虛構輸出預覽 |

日誌 `JavSP.log` 位於啟動目錄，10 MiB 輪替並保留五份備份。單一過長訊息可能超出門檻；勿讓多個程序同時寫入相同日誌。常見 Cookie、Token、密碼及 URL 查詢參數會盡力遮蔽，但舊日誌、無標籤憑證和第三方直接輸出仍可能含敏感資訊，分享前務必檢查。

## 執行報告與容量管理

每次批次結束建立獨立 `reports/<執行識別>/`，內含 `summary.txt`、`errors.txt` 和 `session.json`。記錄完成數量、錯誤代碼、序號及批次耗時；既有 Excel 報表另行保留。強制終止或寫入失敗可能留下不完整報告。

預設不自動刪除歷史資料。在原啟動目錄執行：

```bash
uv run javsp --report-cleanup preview --report-keep 30 --plain
```

此指令僅顯示預計清理的報告及檔案大小，保留最新 30 份完整報告，不會刪除任何檔案。

確認預覽結果、備份所需紀錄並停止其他執行中的程序後，才使用：

```bash
uv run javsp --report-cleanup apply --report-keep 30 --plain
```

此指令會永久刪除超出保留數量且可驗證為完整原始報告的三個檔案及空目錄。額外檔案、符號連結、硬連結、不完整或修改過的報告會略過。單檔超過 8 MiB 也會略過，並非硬性容量上限。只針對啟動目錄的 reports，不會清理 Excel、日誌或其他資料。清理不是遞迴刪除，也不支援多人或多程序同時修改目錄。

## CI 與發布

日常提交只執行 Ubuntu；手動跨平台驗證使用 Ubuntu、Windows、macOS 15，手動 Docker 驗證不推送映像。特別命名的 `release-check/` 分支會進行三平台打包及離線 Docker 驗收，不建立 Tag、不發布。正式版本 Tag 才允許 Docker 發布工作；尚未建立本次正式 Release。

[開發更新紀錄](CHANGELOG.md) · [CLI 設計](docs/cli-output-design.md) · [打包驗證](docs/packaging-validation.md) · [發布前檢查](docs/release-readiness.md)

## 回報問題與授權

在 [此 fork 的 Issues](https://github.com/jason22432150/JavSP/issues) 回報本維護分支問題前，先確認是否已有相同問題；提供版本、錯誤代碼及已人工檢查的最小日誌。

原專案宣告受 GPL-3.0 License 與 [Anti 996 License](https://github.com/996icu/996.ICU/blob/master/LICENSE_CN) 共同限制，並附有僅供 Python 學習與技術交流、不在微博或微信等平台宣傳、遵守當地法律法規、不用於商業用途等條款。保留 [LICENSE](LICENSE) 與原始授權聲明，本維護分支未變更授權；正式散布前仍需審查第三方授權。
