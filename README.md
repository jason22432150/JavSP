![JavSP](./image/JavSP.svg)

# Jav Scraper Package

**汇总多站点数据的AV元数据刮削器**

提取影片文件名中的番号信息，自动抓取并汇总多个站点数据的 AV 元数据，按照指定的规则分类整理影片文件，并创建供 Emby、Jellyfin、Kodi 等软件使用的元数据文件

**WebUI**: UI界面不是[此项目的目标](https://github.com/Yuukiy/JavSP/issues/148)。

**i18n**: This project currently supports only Chinese. However, if you're willing, you can [vote here](https://github.com/Yuukiy/JavSP/discussions/157) for the language you'd like to see added

![License](https://img.shields.io/github/license/Yuukiy/JavSP)
[![LICENSE](https://img.shields.io/badge/license-Anti%20996-blue.svg)](https://github.com/996icu/996.ICU/blob/master/LICENSE)
![Python 3.12](https://img.shields.io/badge/python-3.12-green.svg)
[![Crawlers test](https://img.shields.io/github/actions/workflow/status/Yuukiy/JavSP/test-web-funcs.yml?label=crawlers%20test)](https://github.com/Yuukiy/JavSP/actions/workflows/test-web-funcs.yml)
[![Latest release](https://img.shields.io/github/v/release/Yuukiy/JavSP)](https://github.com/Yuukiy/JavSP/releases/latest)
[![996.icu](https://img.shields.io/badge/link-996.icu-red.svg)](https://996.icu)
## 功能特点

下面这些是一些已实现或待实现的功能，在逐渐实现和完善，如果想到新的功能点也会加进来。

- [x] 自动识别影片番号
- [x] 支持处理影片分片
- [x] 汇总多个站点的数据生成NFO数据文件
- [x] 每天自动对站点抓取器进行测试
- [x] 多线程并行抓取
- [x] 下载高清封面
- [x] 基于AI人体分析裁剪素人等非常规封面的海报
- [x] 自动检查和更新新版本
- [x] 翻译标题和剧情简介
- [ ] 匹配本地字幕
- [ ] 使用小缩略图创建文件夹封面
- [ ] 保持不同站点间 genre 分类的统一
- [ ] 不同的运行模式（抓取数据+整理，仅抓取数据）
- [ ] 可选：所有站点均抓取失败时由人工介入

## 迁移

功能修改日志：[ChangeLog](./CHANGELOG.md)

如果你之前使用的是config.ini，请重新配置JavSP，或者通过[这个脚本](./tools/config_migration.py)来将其迁移到最新的config.yml。

## [安装并运行JavSP](https://github.com/Yuukiy/JavSP/wiki/%E5%AE%89%E8%A3%85%E5%B9%B6%E8%BF%90%E8%A1%8CJavSP)

## 使用

軟體開箱即用。也可從 [Releases](https://github.com/Yuukiy/JavSP/releases/latest) 下載已打包版本。若要更符合個人需求，請先調整設定檔：

> 以任意文本編輯器開啟 `config.yml`，依各設定項說明選擇你需要的配置即可。

### 基本使用流程

1. **準備影片**  
   檔名需能辨識番號（例如 `SSIS-001.mp4`）。軟體會掃描指定資料夾內的影片。

2. **調整 `config.yml`（建議）**  
   常見重點項目：
   - `scanner.input_directory`：要整理的資料夾；留空則執行時詢問
   - `network.proxy_server`：需要代理時再設定（例如 `http://127.0.0.1:1080`）
   - `summarizer.move_files`：是否移動檔案（`true` 移到新資料夾）
   - `summarizer.path.output_folder_pattern`：輸出路徑規則（預設類似 `#整理完成/[{num}] {title}`）

3. **執行**

```powershell
# 開發環境（uv）
uv run javsp

# 或指定設定檔
uv run javsp -c config.yml
```

已打包版本則直接執行 `JavSP`（或 `JavSP -c config.yml`）。

4. **結果**  
   會產生封面、劇照、NFO，並依命名規則整理檔案；若啟用 `excel_report`，還會輸出刮削紀錄 Excel（預設 `JavSP_scrape_report.xlsx`）。

### 命令列參數

- `-c` / `--config`：指定設定檔
- 也可用環境變數（前綴 `JAVSP_`）或命令列覆寫設定（優先於 `config.yml`）
- 執行 `javsp -h`（或 `JavSP -h`）可查看支援的參數列表

### 常見注意事項

| 項目 | 說明 |
|------|------|
| Python | 需 **3.11.5–3.12.x**（建議 3.12） |
| 代理 | 站點連不上時，在 `network.proxy_server` 設定 |
| 舊版 `config.ini` | 用 [`tools/config_migration.py`](./tools/config_migration.py) 遷移到 `config.yml` |
| WebUI | **不提供**；本專案為 CLI 工具 |

更詳細的使用說明請前往 [JavSP Wiki](https://github.com/Yuukiy/JavSP/wiki) 查看。

如果使用的时候遇到问题也欢迎给我反馈😊

## 開發環境（uv + Python 3.12）

以下以 Windows / PowerShell 為例（建議在專案根目錄執行）。完成後即可依上方「基本使用流程」執行 `uv run javsp`。

**依賴以 `uv.lock` 為唯一 lockfile**（請勿再使用 `poetry.lock` 或 `pip install -r requirements.txt`）。

```powershell
# 1) 安裝/確認 uv
uv --version

# 2) 安裝並釘住 Python 3.12（會建立/更新 .python-version）
uv python install 3.12
uv python pin 3.12

# 3) 依照 uv.lock 建立/同步虛擬環境（.venv）
uv sync --locked

# 4) 基本驗證
uv run javsp -h
```

## Docker

映像以 `uv` 建置；輸入目錄透過 ConfZ CLI 覆寫（不再支援舊參數 `-i`）：

```bash
docker run --rm -v /path/to/videos:/video ghcr.io/Yuukiy/javsp:latest
# 等同：javsp --oscanner.input_directory /video
```

自訂設定可掛載 `config.yml`，或以環境變數（前綴 `JAVSP_`）覆寫。

## 问题反馈

如果使用中遇到了 Bug，请[前往 Issue 区反馈](https://github.com/Yuukiy/JavSP/issues)（提问前请先搜索是否已有类似问题）


## 参与贡献

此项目不需要捐赠。如果你想要帮助改进这个项目，欢迎通过以下方式参与进来（并不仅局限于代码）：

- 帮助撰写和改进Wiki

- 帮助完善单元测试数据（不必非要写代码，例如如果你发现有某系列的番号识别不准确，总结一下提issue也是很好的）

- 帮助翻译 genre

- Bugfix / 新功能？欢迎发 Pull Request

- 要不考虑点个 Star ?（我会很开心的）


## 许可

此项目的所有权利与许可受 GPL-3.0 License 与 [Anti 996 License](https://github.com/996icu/996.ICU/blob/master/LICENSE_CN) 共同限制。此外，如果你使用此项目，表明你还额外接受以下条款：

- 本软件仅供学习 Python 和技术交流使用

- 请勿在微博、微信等墙内的公共社交平台上宣传此项目

- 用户在使用本软件时，请遵守当地法律法规

- 禁止将本软件用于商业用途


---

![Star History Chart](https://api.star-history.com/svg?repos=Yuukiy/JavSP&type=Date)

## 終端機輸出模式

- `--output-mode quiet`：降低終端機日誌層級，只顯示警告、錯誤及既有提示與摘要。
- `--output-mode normal`：預設，顯示一般資訊及重要事件。
- `--output-mode verbose`：增加日誌來源模組名稱。
- `--output-mode debug`：顯示 DEBUG 日誌及來源模組名稱；請勿直接公開含個人資料的日誌。
- `--plain`：關閉顏色及動態進度條。
- `--no-color`：關閉色彩（仍允許動態進度）。

完整日誌仍保存在啟動目錄的 JavSP.log。

每次進入批次處理後，結束時顯示成功、失敗、未完成數及耗時，並在啟動目錄的 reports/ 建立獨立執行目錄，包含 summary.txt、errors.txt 和 session.json。新報告只記錄項目序號、狀態及錯誤代碼，不複製原始例外或檔案名稱；既有 Excel 報表不變。報告暫無自動清理功能。

JavSP.log 每 10 MiB 輪替，保留 5 份歷史日誌（單一過長訊息可能超出門檻）。終端機及檔案日誌會盡力遮蔽常見憑證格式、Cookie、授權標頭及 URL 查詢參數，但無法保證遮蔽所有敏感資訊，也不會清除既有歷史紀錄。分享日誌前仍需人工檢查。請避免多個程序同時寫入同一份日誌。

使用 `--output-demo --plain` 可以預覽虛構的日誌、錯誤及摘要，不執行實際工作、不建立執行報告或日誌。適合測試不同終端機的文字呈現。
