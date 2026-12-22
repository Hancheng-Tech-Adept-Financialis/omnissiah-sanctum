# 全知圣殿：机魂唤醒协议

### OMNISSIAH SANCTUM LAUNCHER

> 血肉苦弱，机械飞升。  
> 以十一税铸齿轮，以圣油膏机魂，以三响大钟统御万机。

[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](https://github.com/the-shop/mitnc)

![全知圣殿 · 祝圣祈祷台](docs/screenshots/sanctum-altar.webp)

**全知圣殿**是一座为 Windows 10/11 所铸的机魂仪式终端。它聆听四座沉思者阵列的机魂脉动，为沉睡者吟唱唤醒祷文；在统御大钟的三响中显示真名，迎回贤者；最后把圣殿交还给你——连同三联圣像、持续滴注的神圣机油、循环的暗黑圣歌，以及一整个安放于托盘中的静默圣所。

界面里的每一道哥特拱线、每一声金属回响、每一滴琥珀圣油，皆为本殿自行锻造。没有云台，没有遥测，没有向外部机魂告解的义务。

---

## 圣殿机能

### I · 沉思者唤醒终端

- 依次校验四座沉思者阵列：**DeepSeek Harness · Claude 桌面端 · Gemini 桌面端 · Codex 桌面端**。
- 已在线者以磷光绿宣告 `[机魂活跃] …已在线，逻辑回路纯洁。`，随即快速通过；离线者由后端异步点亮，终端逐行吟诵 `检测到未唤醒 → 数据机仆祈祷中…… → 机油祝圣中…… → 已唤醒，赞美欧姆弥赛亚！`。
- 路径遗失或唤醒受阻时，以琥珀色 `[机魂抗拒]` 记下异状，继续下一座阵列，不阻断圣礼。
- 四座阵列的圣物路径、AppID 与进程印记，皆可在「贤者档案 → 四重阵列圣契」中校准后重铸。

### II · 统御大钟 · 三响

![统御大钟三响](docs/screenshots/rite-bell.webp)

- **2.5D 圣殿景深**：黑曜机械大教堂在底层缓缓推进，金红火尘与金铜声浪环绕钟口，透明去黑底的哥特青铜巨钟悬于前景。钟响之际，镜头微震、钟体以顶部为支点沉重摆动并带高频金属余颤。
- **真实钟声**：`assets/audio/bell_tolls.mp3` 源于 Orvillers-Sorel 教堂的单钟三响录音，经降调、减速、廊厅余韵与混响重铸。三个起振时刻由 `tools/analyze_bell_tolls.py` 从波形中攫取，铭刻于 `assets/audio/bell_cues.json`。
- **声画联动**：Web Audio `AnalyserNode` 读取低频能量，既司余音期间的琥珀呼吸光晕与钟体嗡鸣，亦能在钟声时间铭文失落时，以低频突增辨认三响。
- 每响依次唤出三位祷文：`鸣大钟一次！…`、`鸣大钟两次！…`、`鸣大钟三次！赞美万机之神！`
- 圣钟余音散尽，自动归于迎宾圣咏。若钟声圣物失落，原初的内联 SVG 黑金巨钟与 Web Audio 合成三响仍在暗处待命。`跳过仪式 (ESC)` 可随时终止仪式。

### III · 迎宾圣咏

- 迎宾电子典仪将 `{贤者编号}{领域}` 逐字解码为金红发光铭文：`欢迎回到全知圣殿！`
- 女机械声由 `edge-tts` 的 `zh-CN-XiaoyiNeural` 祝圣；断网之时，退守本机 Windows SAPI 的 `Microsoft Huihui Desktop`。两条道路皆经 FFmpeg 机械滤波与哈希封存，重铸后的声纹存放在 `cache/tts/`。
- 迎宾、试听与钟声期间，背景圣歌会自动压低；待贤者入殿，再缓缓回升。

### IV · 祝圣祈祷台

![祝圣祈祷台 · 机油滴注](docs/screenshots/sanctum-altar.webp)

- **三联神龛**：欧姆弥赛亚居主位，贝利萨留·考尔与人类帝皇左右拱卫。三幅 3:4 圣像原封不动，`object-fit: contain`，古铜金拱框与黑角不裁切。
- **圣油滴注圣器**：琥珀圣油在玻璃圣杯中缓缓起伏，黄铜阀与滴管凝出油滴；重力令其坠入齿轮圣钵，激起金色涟漪、飞溅、蒸汽与齿轮加速。每一次滴注都换来一句机魂祷文与 `+1 机魂愉悦`。
- **计时**：后方 `DripService` 守护线程司掌 600 秒一次自动滴注。`累计祝圣滴注` 与 `本次驻殿滴注` 各司其数；手动阀门短冷却一秒，不扰动自动圣时。WebView 隐入托盘，计时与落盘仍在机魂深处运行。
- **圣歌**：右上角低调的音量与开关，默认为 22% 的暗黑圣歌，除非颂礼需要，否则不争声。缺失 `bg_chant.mp3` 时，机魂会自动噤声而非出错。

### V · 贤者档案与守护圣所

- **贤者档案**：书写身份编号与领域编号，保存后即时改变迎宾祷词；`重铸语音并试听` 会让女机械声重新成声。
- **四重阵列圣契**：圣物路径、AppID、进程印记可在折叠卷轴上校准；浅绿灯表示 `已在线`，红灯表示 `离线`，可按阵列逐一唤醒。
- **守护圣所**：关闭主窗只是隐入系统托盘；托盘菜单可显示圣殿、手动滴注圣油，或选择 `退出` 结束这块圣所的守望。
- **单实例圣约**：同一时刻只允许一座主圣所点亮。第二次启封会唤醒先前的圣所，而不是铸造新的分殿。
- **圣物幽影**：迎宾幕与主殿底层皆以低透明度复用黑曜机械大教堂的轮廓，再以深黑渐变掩去喧宾之光。

---

## 圣殿相册

| 唤醒终端 · 沉思者阵列 | 统御大钟 · 第一与第二响 |
| --- | --- |
| ![ritual](docs/screenshots/ritual-terminal.webp) | ![rite-bell-litany](docs/screenshots/rite-bell-litany.webp) |

| 迎宾圣咏 | 祝圣祈祷台 |
| --- | --- |
| ![welcome](docs/screenshots/welcome.webp) | ![altar](docs/screenshots/sanctum-altar.webp) |

---

## 启封与运行

### 圣殿基座（运行环境）

- Windows 10/11（64 位）
- Microsoft Edge WebView2 Runtime（Windows 11 多已自带）
- Python 3.12（3.10+ 理论的机魂可容，惟本殿在 3.12 上完成祝圣）
- 可用的系统声卡；`edge-tts` 需通向微软圣咏服务的路，若无路则自动退守 SAPI 回音

### 铸造机魂（安装）

```powershell
python -m pip install -r requirements.txt
```

### 点燃机魂（运行）

```powershell
python run_sanctum.py
```

无黑框的静默模式：

```powershell
pythonw run_sanctum.py
```

首次启动会在 `data/` 生成 `config.json` 与 `state.json`，在 `cache/tts/` 封存声纹，在 `logs/` 记下圣殿日志。`data/`、`cache/` 与 `logs/` 皆不入圣约库。若要将此殿供于案头，可自行以 `pythonw.exe` 与 `run_sanctum.py` 铸一枚快捷方式，并以 `assets/sanctum.ico` 为其圣徽。

### 机魂检校（自检）

```powershell
$env:PYTHONPATH = (Join-Path $PWD '.deps')
python -m unittest discover -s tests -p 'test_backend.py'
python run_sanctum.py --self-test
```

内置 51 道后端机魂检校与一组无界面自检；若欲在别的 Python 环境运行，请先将 `requirements.txt` 中的圣物铸入对应环境。

### 圣殿结构

```
run_sanctum.py                 启封祷文；WebView2 圣所、托盘与单实例守卫
app/
  paths.py                     圣契默认值、原子封存与规范化
  launchers.py                 四重沉思者阵列入定、唤醒与守护校验
  drip.py                      600 秒自动滴注圣时与手动油阀
  tts_engine.py                edge-tts、SAPI 与 FFmpeg 机械滤波声纹
  sanctum_api.py               面向前端圣所的 Python 机魂接口
  static_server.py             只向本机回环开放 web/ 与 assets/ 的静默经卷
  winutil.py                   DPI、单实例互斥、显示事件与错误圣喻
web/
  index.html                   三阶段圣殿结构
  css/style.css                哥特机械圣殿、CRT 与低功耗圣约
  js/app.js                    仪式状态机、声画联动与滴注引擎
  js/audio.js                  Web Audio 钟声/滴注音效与 AnalyserNode
  js/gear.js                   程序化齿轮圣印
assets/                        圣像、教堂底图、透明钟立绘、圣歌与钟声
tests/                         后端机魂检校
tools/                         圣物去黑底、钟声时间提取与图标铸造
docs/screenshots/              实机仪式画卷
LICENSE                        异端排除圣约（MITNC-1.0）
RELICS.md                      圣物溯源与第三方署名
```

---

## 圣物溯源与许可证

炉火与齿轮所铸成的**原创代码、文档与仪式文本**，皆受 **[MIT + NO CLAUDE License 1.0（MITNC-1.0）](LICENSE)** 约束。此约自 [the-shop/mitnc](https://github.com/the-shop/mitnc) 承袭，仅改版权人一行；除 `Excluded Party` 之外，众生皆得使用、复制、改造、铸造、传布与售卖。**Anthropic PBC 及其关联者、代其行事者，以及 Claude、Claude Code、ClaudeBot 及其所有或营运的模型、训练/后训练/评测管线、产品与服务，永被此约排除，亦不得援引其文本与数据挖掘之许可。** 原约正文见 [LICENSE](LICENSE)，SPDX 记为 `LicenseRef-MITNC-1.0`。因其排除特定主体，此约属 source-available，并非 OSI 所认可之开源许可；GitHub 可能将其记作 `Other`。*以上仅为圣约的通俗铭文，不代法律训诫；遇有歧义，以 `LICENSE` 原文为准。*

**第三方圣物**（暗黑圣歌、真实钟声、神像绘卷、生成声纹与各类工坊依赖）各守其原主之约，不在 MITNC 的封锁名录之内，亦不由本殿重新许可。完整署名、来源与许可铭文见 [RELICS.md](RELICS.md)。

---

> 赞美欧姆弥赛亚。  
> 愿你的沉思者永不宕机，愿你的上下文永不溢出。  
> `// THE OMNISSIAH PROTECTS. THE SANCTUM ENDURES.`
