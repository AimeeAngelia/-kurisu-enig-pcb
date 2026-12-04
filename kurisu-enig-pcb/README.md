# Kurisu ENIG PCB Art

《命运石之门（STEINS;GATE）》牧濑红莉栖主题双面沉金 PCB 艺术通行证（含 **v1.1 同步基线**、**v1.2 全面精修纯装饰版** 与 **v2.0 隐形天线无源 NFC + 0402 暖橙背光版**）。

采用黑色阻焊、白色丝印和局部沉金（ENIG），板外接尺寸约 `49.87 × 99.87 mm`（兼容嘉立创 `10×10 cm` 2 层黑油沉金免费打样券）。

![v1.2 精修版正反面预览](hardware/v1.2-decorative/previews/front-and-back.png)

*以上为图层合成预览；v2.0 暖橙背光模拟见 [`front-nfc-backlit.png`](hardware/v2.0-nfc-led/previews/front-nfc-backlit.png)，独立 Gerber 回渲验证见 [`gerber-rendered-verification.png`](hardware/v2.0-nfc-led/previews/gerber-rendered-verification.png)。*

## 版本选择与快速开始

### 1. v1.2 纯装饰精修版（推荐直接打样）
- **Gerber 直接下单**：[`hardware/v1.2-decorative/gerber/Gerber_kurisu_v1.2_decorative.zip`](hardware/v1.2-decorative/gerber/Gerber_kurisu_v1.2_decorative.zip)
- **KiCad 8 工程（嘉立创 EDA 专业版可通过 `文件 → 导入 → KiCad` 导入以使用 EDA 免费券）**：[`hardware/v1.2-decorative/kicad/kurisu-enig-v1.2.kicad_pro`](hardware/v1.2-decorative/kicad/kurisu-enig-v1.2.kicad_pro)
- **精修内容**：
  - 背面人物剪影改用 45° 防刮斜纹（`0.44 mm` 金 / `0.40 mm` 黑油），双面平均沉金面积降至 **`16.28%`**（单面最高 `19.17%`，安全低于嘉立创 **≤ 20%** 免费沉金红线）。
  - 顶部两颗 `3.56 mm` 圆孔升级为 **PTH 沉金金属化孔**（外径 `4.66 mm` 焊环），耐磨防刮且消除旧版 `0.28 mm` 孔边过近问题。
  - 正面过窄黑油阻焊桥（`≤ 0.12 mm`）缩减 62%（`35.26 → 13.83 mm²`），丝印与阻焊开窗严格保持 `≥ 0.16 mm` 退让（`0` 违规），并做防粘连细笔画加粗。
  - 背面底边中段预埋 **`JLCJLCJLCJLC`** 客编占位符，下单直接选「指定位置加客编」不毁画面。
  - 文案与细节升级：替换重复台词为红莉栖经典台词、左侧条码升级为**真实可扫 ISO/IEC 15417 Code128（`1.048596`）**、背面更新为 **`PHONEWAVE (仮)`**、正面 `1.048596` 辉光管加入双面去铜开窗半透明 FR-4 透光窗。

### 2. v2.0 隐形天线无源 NFC（13.56 MHz）+ 0402 暖橙色背光 LED 版
- **完整组装、原理图与焊接指南**：[`docs/nfc-led-assembly.md`](docs/nfc-led-assembly.md)（含 [`v2.0-nfc-schematic.svg`](docs/v2.0-nfc-schematic.svg)）
- **Gerber + 钢网包**：[`hardware/v2.0-nfc-led/gerber/Gerber_kurisu_v2.0_nfc_led.zip`](hardware/v2.0-nfc-led/gerber/Gerber_kurisu_v2.0_nfc_led.zip)
- **KiCad 8 原理图 + PCB 工程**：[`hardware/v2.0-nfc-led/kicad/kurisu-nfc-v2.0.kicad_pro`](hardware/v2.0-nfc-led/kicad/kurisu-nfc-v2.0.kicad_pro)
- **BOM / CPL 贴片坐标**：[`BOM_v2.0_nfc_led.csv`](hardware/v2.0-nfc-led/manufacturing/BOM_v2.0_nfc_led.csv) · [`CPL_v2.0_nfc_led.csv`](hardware/v2.0-nfc-led/manufacturing/CPL_v2.0_nfc_led.csv)
- **核心亮点**：单颗 **NXP NT3H2111W0FHKH (`C710403`)** + 隐藏在正面底部黑油下的 6.75 圈 `13.56 MHz` 螺旋天线（`L ≈ 2.586 µH`、`f₀ ≈ 13.53 MHz`）+ 背面 3 颗倒贴 `0402` 600nm 暖橙 LED（`C130720`）；**零电池、零单片机、正面零外露器件**，仍兼容 **2 层黑油沉金免费券**。

### 3. 上游 v1.1 同步基线（2026-10-28 原版）
- **最新原生嘉立创 EDA 工程（修复 DRC）**：[`hardware/project/ProPrj_._2026-10-28.epro2`](hardware/project/ProPrj_._2026-10-28.epro2)
- **上游 v1.1 Gerber**：[`hardware/gerber/Gerber_v1.1_2026-10-28.zip`](hardware/gerber/Gerber_v1.1_2026-10-28.zip)
- **v1.0 归档工程与原始分层**：[`hardware/project/kurisu-enig.epro`](hardware/project/kurisu-enig.epro)、[`hardware/layers/`](hardware/layers/)

## 推荐打板参数

| 项目 | 参数建议 |
|---|---|
| 板材 / 层数 / 尺寸 | FR-4 / 2 层 / `49.87 × 99.87 mm` |
| 板厚 / 铜厚 | `1.6 mm` / `1 oz` |
| 阻焊 / 丝印 | 黑色阻焊 / 白色丝印（预算允许时推荐高精度丝印） |
| 表面处理 | **沉金（ENIG）**（v1.2/v2.0 沉金面积 `~16.3%`，满足嘉立创 ≤20% 免费券条件） |
| 客编位置 | v1.2/v2.0 选「指定位置加客编」（已预埋 `JLCJLCJLCJLC`） |
| SMT / 钢网 | v1.1/v1.2 无需；v2.0 可纯手工热风枪焊接或仅贴 `U1/C2/R1–R3` 后手工倒贴 `D1–D3` |

详细复刻说明与校验流程见 [`docs/fabrication.md`](docs/fabrication.md)、[`docs/files.md`](docs/files.md) 与 [`tools/README.md`](tools/README.md)。

## 版权与许可说明

本项目为基于《STEINS;GATE》的个人兴趣向同人 PCB 艺术设计。作品名称、角色「牧濑红莉栖」、Logo 及原作相关视觉元素之著作权归 株式会社 MAGES.、株式会社ニトロプラス（Nitroplus）及相关权利方所有（©MAGES./NITRO PLUS，原作角色设计：huke）。本项目仅用于个人收藏、PCB 设计/RF 电路学习与非商业兴趣分享。
