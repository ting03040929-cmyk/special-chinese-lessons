---
name: interactive-comic-ebook
description: >-
  將課文漫畫 PDF 或漫畫圖檔，製作成專為國中特教班設計的「高畫質動態聚焦互動繪本 HTML」
  （支援多頁合輯連播、高 DPI Canvas 原畫直繪、2 倍升頻銳化、0.8 倍速台灣國語逐詞朗讀、
  原生 multiply 螢光筆畫線與筆頭跟隨、語音同步動態亮光聚焦與呼吸金色光環、情境 SVG/Emoji 動效、
  底部逐詞卡拉 OK 字幕、全頁總覽與點擊跳格），並支援一鍵部署至 GitHub Pages。
  當使用者說「製作課文漫畫影片」、「課文漫畫影片」、「製作互動動態繪本」、「漫畫轉互動繪本」、
  「做課文漫畫動畫網頁」、「做成動態聚焦繪本」、「照下雨天真好的版本做下一課」或提供課文漫畫
  PDF/圖片要做成影片或互動動畫網頁時觸發（預設一律產出本技能的高畫質動態聚焦互動繪本 HTML，
  除非使用者明確指定要輸出 `.mp4` 檔）。
---

# 特教高畫質動態聚焦互動繪本技能（Interactive Comic E-Book）

本技能封裝了完整的「課文漫畫 → 單一離線高畫質互動動態繪本 HTML → GitHub Pages 部署」標準化流程，特別針對**國中特教班**優化畫質、語速、視覺引導與操作體驗。

## 核心設計標準（必守原則）

1. **杜絕 CSS `transform: scale()` 模糊陷阱**：
   - 漫畫底圖**必須先做 2 倍高畫質升頻與銳化**（`cv2.bilateralFilter` 去壓縮雜訊 → `LANCZOS` 2× 放大 → `UnsharpMask` 銳化）。
   - 網頁渲染**必須採用高 DPI `<canvas>` 原畫直繪**（依 `window.devicePixelRatio` 設定 backing store），搭配 **SVG 動態 `viewBox`** 繪製聚光燈、光環、筆頭與特效，完全不使用 CSS `transform: scale()` 拉伸點陣圖。
2. **原生 `multiply` 螢光筆逐詞畫線＋傾斜筆頭跟隨**：
   - 在 `<canvas>` 上以 `globalCompositeOperation = "multiply"` 直接對齊漫畫原圖文字畫出斜口黃色螢光筆線（念完自動轉柔和淡綠），搭配跟隨筆頭與逐詞 `WordBoundary` 時間軸。
3. **語音同步動態亮光聚焦（Dynamic Spotlight Tracking）**：
   - 暗幕採用柔焦雙孔遮罩：**孔 A** 照亮目前該格文字區，**孔 B**（帶呼吸感金色光環）依語音時間點（`spots` 關鍵幀）平滑滑動至句子念到的圖畫重點（例如：大人 → 童年回憶、母女 → 農夫泡泡 → 睡夢母親），運鏡採收斂倍率（`2.08x → 2.28x`）並輕柔跟隨焦點平移。
4. **特教友善語音與互動控制**：
   - 預設採 Microsoft Edge Neural 台灣國語女聲 `zh-TW-HsiaoChenNeural`、語速 **`-20%`（0.8 倍速）**；支援即時切換 `0.8x / 1.0x / 1.2x / 0.65x`。
   - 內建多頁合輯跨頁柔和淡入淡出、右上角 `第1頁～第N頁` 切頁鈕、`🗺 全頁總覽`（安全縮放零遮擋）、底部該頁 6 格章節列、底部逐詞高亮大字字幕、5 項獨立開關（螢光筆／聚焦／運鏡／動效／字幕）、點擊任意漫畫格跳讀與全螢幕。

---

## 標準製作流程

### 步驟 1：檢視漫畫原圖與確認課文內容
1. 檢查使用者提供的漫畫 PDF（或圖片資料夾），用 `read_file` 逐頁看圖，逐字抄錄每頁每格的**完整原句**與**實際斷行（`lines`）**（忠於圖上文字與標點）。
2. 若來源為 PDF 且無獨立圖檔，可在設定檔中直接指定 `pdf` 與 `pdfPage`（1-based），腳本會自動用 PyMuPDF 擷取高解析原圖。
3. 為每一格設計 **1～3 個語音同步聚焦關鍵幀（`spots`）** 與合適的情境動效代碼（`fx`），格式見 [config_schema.md](./references/config_schema.md)。

### 步驟 2：撰寫課程設定檔（`lesson_config.json`）並執行偵測預覽
將課程設定存成 `lesson_config.json`（放於 scratch 暫存目錄），先執行 `--qa-only` 產生各頁對齊驗證圖：

```powershell
py "<本技能資料夾>\scripts\build_comic_ebook.py" --config "<path>\lesson_config.json" --qa-only
```

- 用 `read_file` 檢查輸出的 `debug_p1_verify.png` … `debug_pN_verify.png`：
  - 黃框是否精準覆蓋每一行漫畫文字（包含最後一個字）？
  - 藍 → 橘 → 粉圓圈是否精準圈住語音念到的圖畫重點？
- 若個別格文字位置特殊，可在 `lesson_config.json` 中對該行指定 `rect: [x1, y1, x2, y2]` 微調，或調整 `spots` 的 `[cx, cy, rx, ry]` 座標。

### 步驟 3：生成完整離線互動動態繪本 HTML
確認對齊驗證無誤後，正式生成內嵌高畫質原圖與 0.8 倍速 MP3 語音的單一獨立 HTML：

```powershell
py "<本技能資料夾>\scripts\build_comic_ebook.py" --config "<path>\lesson_config.json"
```

- 腳本會自動完成：2× 去雜訊銳化升頻 → 並發合成 0.8 倍速 `edge-tts` 語音與 `WordBoundary` 時間軸 → 合併正規化主音軌 MP3 → 輸出單一離線 HTML。
- 確認語音時間點後，可視需要將 `spots` 中的 `t`（秒數）對齊實際語音句段時間再重新產出（已有快取，重編 HTML 只需 2 秒）。

### 步驟 4：瀏覽器實測驗證
以本機暫時伺服器（`py -m http.server`）開啟成品 HTML，請 `browser` subagent 檢查：
1. 無任何 Console / Page Error。
2. 開場畫面、切頁、章節跳格、全頁總覽無文字裁切或重疊。
3. High-DPI `<canvas>` 清晰銳利、螢光筆與筆頭精準對齊、動態亮光隨語音滑動、情境動效正常播放。
4. 測完關閉暫時伺服器。

### 步驟 5：部署至 GitHub Pages（當使用者要求部署時）
1. 確認目標倉庫（預設為老師的 `ting03040929-cmyk/special-chinese-lessons`，已啟用 GitHub Pages `https://ting03040929-cmyk.github.io/special-chinese-lessons/`）。
2. 以 `git clone --depth 1` 複製到 scratch 暫存目錄：
   - 建立課程子資料夾（如 `l09-rainy-day-comic/`），放入 `index.html` 與封面縮圖 `cover.jpg`。
   - 在根目錄 `index.html` 的 `.lessons-grid` 新增對應課程卡片。
3. 執行 `git status` 與 `git diff index.html` 確認無多餘檔案與機密資訊後，明確 `git add` 指定檔案、`git commit` 並 `git push origin main`。
4. 等待約 30–60 秒確認 GitHub Pages 建置成功，回報可直接點擊的正式網址給老師。

---

## 必備環境依賴（Windows）
- Python (`py`) 含套件：`edge-tts`, `imageio-ffmpeg`, `opencv-python`, `Pillow`, `numpy`, `pymupdf` (`fitz`)
- GitHub 部署需具備已登入的 `gh` CLI（可搭配 `antigravity-github` 技能檢查 `gh auth status`）
