# `lesson_config.json` 設定檔規格與動效一覽

## 1. JSON 結構範例

```json
{
  "lessonTitle": "七上第九課《下雨天，真好》",
  "shortTitle": "《下雨天，真好》",
  "badgeText": "國中特教國文・七上第九課・全課 5 頁合輯互動繪本",
  "voice": "zh-TW-HsiaoChenNeural",
  "rate": "-20%",
  "baseSpeedNumber": 0.8,
  "outputHtml": "G:\\我的雲端硬碟\\...\\課名_全課合輯_高畫質動態聚焦繪本.html",
  "workDir": "C:\\...\\scratch\\my_lesson_work",
  "pages": [
    {
      "page": 1,
      "title": "第 1 頁・雨天的童年回憶",
      "image": "G:\\...\\comic_page_01.jpg",
      "panels": [
        {
          "label": "① 窗戶水珠",
          "title": "窗戶上撒滿水珠",
          "text": "一清早，窗戶上撒滿了水珠，又是個下雨天。",
          "lines": [
            "一清早，窗戶上撒滿了水珠，",
            "又是個下雨天。"
          ],
          "fx": "rain_window",
          "spots": [
            { "t": 0.0, "oval": [255, 232, 118, 92] },
            { "t": 3.2, "oval": [255, 232, 118, 92] },
            { "t": 4.7, "oval": [202, 274, 142, 102] }
          ]
        }
      ]
    }
  ]
}
```

### 欄位說明
- `pages[i].image`：原圖路徑（`.jpg` / `.png`）；若只有 PDF，可改填 `"pdf": "<pdf路徑>"` 與 `"pdfPage": 1`（1-based），腳本會自動以 2× 解析度擷取頁面。
- `panels[j].lines`：漫畫原圖上文字的實際分行陣列。預設會自動依 6 格標準版面偵測座標；若個別格文字框位置特殊，也可改成物件格式：
  `{"text": "這行字", "rect": [x1, y1, x2, y2]}`（座標以原圖像素為準，例如 896×1200）。
- `panels[j].box`（選填）：若頁面不是標準 2×3 六格版面，可手動提供 `[x, y, w, h]`。
- `panels[j].spots`：語音同步動態聚焦關鍵幀。
  - `t`：該格開始念讀（`speechStart`）後的秒數。
  - `oval`：`[cx, cy, rx, ry]`，以原圖（`896×1200` 或實際原圖尺寸）像素為座標；相鄰兩個關鍵幀之間會自動以餘弦緩動曲線平滑滑動與縮放。
- `panels[j].postPad`（選填）：念完該格後的停頓秒數（預設 `0.95` 秒，抒情結尾可設 `1.25` 秒）。

---

## 2. 內建情境動效代碼（`fx`）

### 通用萬用動效（適用任何課文）
| `fx` 代碼 | 視覺效果 |
| :--- | :--- |
| `sparkle_warm` | 柔和閃爍金色四角星＋溫馨光點（適合溫情／回憶／重點格） |
| `rain_gentle` | 柔和斜落雨絲＋雨雲／水滴 Emoji |
| `music_notes` | 飄動音符 `🎵` `🎶`（適合音樂、唱戲、笛聲、歌聲） |
| `petals_drift` | 緩緩飄落花瓣與星光（適合花木、春夏風景） |
| `warm_lamp` | 暖黃放射光暈脈動＋愛心／星光（適合夜晚、室內溫馨場景） |
| `splash_joy` | 水面擴散漣漪＋跳動水花與星光（適合玩水、歡樂動態） |
| `sleep_zzz` | 漂浮 `Zzz` 泡泡（適合睡覺、安心休息場景） |
| `none` | 不加額外動效（僅保留亮光聚焦與螢光筆） |

### 進階劇情特化動效
`rain_window`, `damp_cat`, `childhood_splash`, `warm_hug`, `peaceful_rain`, `story_book`, `kind_teacher`, `gentle_mom`, `rain_boat_prep`, `ditch_boat`, `boot_splash`, `warm_care`, `family_table`, `plum_rain_snail`, `dad_flowers`, `magnolia_tree`, `share_flowers`, `erhu_music`, `lantern_opera`, `sweet_snacks`, `porch_wish`, `barefoot_splash`, `lonely_study`, `west_lake_flute`, `memory_photo_desk`, `framed_photo`, `train_memory`, `night_lamp_window`, `wooden_clogs`, `lake_peace`。
