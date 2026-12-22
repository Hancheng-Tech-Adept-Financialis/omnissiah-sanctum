# 圣物溯源与第三方署名

### RELIC PROVENANCE & THIRD-PARTY NOTICES

> 凡自外域纳入圣殿者，皆铭其来处、录其旧约。以下圣物不由本殿重新许可，各自奉原主之约；本文件与 [LICENSE](LICENSE) 并读。

---

## 一、暗黑圣歌 · `assets/audio/bg_chant.mp3`

- **圣歌铭名**：Dark Ambient Background | Deep by Alex-Productions | Music promoted by https://onsound.eu/
- **原录音**：*Alex-Productions - Deep (Dark Ambient Background music).oga*
- **来源卷宗**：Wikimedia Commons — https://commons.wikimedia.org/wiki/File:Alex-Productions_-_Deep_(Dark_Ambient_Background_music).oga
- **原录音直取之路**：https://upload.wikimedia.org/wikipedia/commons/3/3e/Alex-Productions_-_Deep_%28Dark_Ambient_Background_music%29.oga
- **作者**：Alex-Productions（No Copyright Music）— https://soundcloud.com/alexproductionsmusic
- **原约**：**Creative Commons Attribution 3.0 Unported（CC BY 3.0）** — https://creativecommons.org/licenses/by/3.0/
- **本殿重铸**：由 Ogg Opus 48 kHz stereo 转为 MP3 192 kbps、44.1 kHz stereo，褪去原容器铭文；音序未改，亦未截断。四分钟二十八秒的暗黑圣咏供圣殿循环吟唱。
- **必须保留的铭文**（CC BY 3.0 署名要求）：

  > Dark Ambient Background | Deep by Alex-Productions | Music promoted by https://onsound.eu/

## 二、统御大钟 · `assets/audio/bell_tolls.mp3` 与 `assets/audio/bell_cues.json`

- **原钟声**：*Orvillers-Sorel - Église Saint-Martin - 15h.ogg* — 法国 Orvillers-Sorel 圣马丁教堂之钟，于午后三时敲三响。
- **来源卷宗**：Wikimedia Commons — https://commons.wikimedia.org/wiki/File:Orvillers-Sorel_-_%C3%89glise_Saint-Martin_-_15h.ogg
- **原录音直取之路**：https://upload.wikimedia.org/wikipedia/commons/2/25/Orvillers-Sorel_-_%C3%89glise_Saint-Martin_-_15h.ogg
- **录钟者**：**Litlok**（Own work，2018-09-29）
- **原约**：**Creative Commons Attribution-ShareAlike 4.0 International（CC BY-SA 4.0）** — https://creativecommons.org/licenses/by-sa/4.0/
- **本殿重铸**：截取原录音前 8.60 秒 → 降调 2 个半音并延展至 0.75 速度 → 90/190/320 ms 轻廊厅余韵 → 增益与首尾淡入淡出 → 48 kHz stereo MP3 192 kbps，11.79 秒。改编后的钟声同样以 **CC BY-SA 4.0** 提供；此相同方式共享之约只系于钟声改编，不改变项目代码的 MITNC-1.0，也不改变其他圣物之约。
- **三响起振**：`bell_cues.json` 中 `{"tolls":[0.965,3.64,6.315]}` 由 `tools/analyze_bell_tolls.py` 自最终波形中攫取。
- **建议署名**：

  > “Orvillers-Sorel - Église Saint-Martin - 15h.ogg” by Litlok, CC BY-SA 4.0, via Wikimedia Commons. Changes: trimmed to 8.6 s, pitch −2 semitones, tempo 0.75, added light hall reverb and gain, encoded to MP3.

## 三、圣像绘卷与教堂底图 · `assets/images/`

本殿所陈列的绘卷，由圣殿守护者庋藏并交付本殿用于仪式终端：

- **三联神像**：`omnissiah.png`（赤袍齿轮圣像，1086×1448）、`cawl.png`（红袍贤者的黄铜机械手，1086×1448）、`emperor.png`（金冠持剑帝王，1086×1448）。三幅皆为 3:4，原图自带哥特古铜拱框与纯黑暗角，本殿未裁切、未重绘。
- **黑曜机械大教堂**：`sanctum_bg.png`（1672×941）。
- **哥特青铜钟**：`omnissiah_bell.png`（1086×1448，RGBA 透明）。由 `tools/process_bell_alpha.py` 自原绘卷做四边近黑泛洪、1–3 px 羽化与吊链渐隐；钟体内部暗青铜与齿轮保持本相。
- **圣徽与应用图标**：`sanctum.ico`、`sanctum_icon.png` 由 `omnissiah.png` 裁切缩放，作为快捷方式与托盘的机魂徽记。

上述绘卷不随 MITNC-1.0 授权，亦不属 CC 圣歌与钟声之约；其单独复制、公开再用或另铸他物，须先向圣殿守护者求取许可。

## 四、声纹与圣油音效

- **女机械声**：由 `edge-tts`（`zh-CN-XiaoyiNeural`）或本机 Windows SAPI（`Microsoft Huihui Desktop`）按贤者编号与领域实时成声，经 FFmpeg 滤波，以文案与参数哈希封存于 `cache/tts/`。声纹依其所用语音服务与系统语音之条款而行；本殿不作独立声纹分发。
- **机油滴注音效、阀门轻响与备用三响钟声**：由 `web/js/audio.js` 在浏览器内以 Web Audio API 现场合成，无外部录音，随项目原创代码归于 MITNC-1.0。

## 五、工坊构件与机魂依赖

以下铸件各自保留原工坊许可，不因本殿而改变：

- **pywebview**、**pythonnet / clr-loader**、**Bottle**、**aiohttp** — 界面圣所、CLR 与静默经卷服务
- **edge-tts** — 冰霜女机械声的远路
- **pystray**、**Pillow**、**psutil** — 托盘、圣像与沉思者阵列的观测
- **imageio-ffmpeg（FFmpeg）** — 声纹滤波与音律转码
- **Microsoft Edge WebView2 Runtime**、**Windows SAPI** 与各系统字体 — 圣殿所在基座

这些名称与版本只是铸件名录；其各自许可全文与版权声明，请往原工坊卷宗求取。

---

## 六、异端排除圣约 · MITNC-1.0

本殿的原创代码、铸件脚本、经文与仪式文档 — 采用 **[MIT + NO CLAUDE License 1.0（MITNC-1.0）](LICENSE)**，SPDX：`LicenseRef-MITNC-1.0`，上游为 [the-shop/mitnc](https://github.com/the-shop/mitnc)。协议正文仅将版权人一行改为 `The Omnissiah Hymn Authors`，其余未动。该许可不适用于上列第三方圣物与圣像绘卷。

> 血肉苦弱，异端退散。  
> The Omnissiah protects. The sanctum endures.
