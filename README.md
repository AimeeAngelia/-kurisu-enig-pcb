# 牧濑红莉栖沉金 PCB 艺术通行证（Kurisu ENIG PCB Art）

基于上游 [`observer0703/-kurisu-enig-pcb`](https://github.com/observer0703/-kurisu-enig-pcb) 同步 `v1.1 (2026-10-28)` 并全面精修扩展的《命运石之门（STEINS;GATE）》牧濑红莉栖双面沉金 PCB 艺术通行证仓库。

本仓库同时维护**三个版本**，均保持 `49.87 × 99.87 mm`（兼容嘉立创 `10×10 cm` 2 层黑油沉金免费打样券）：

| 版本 | 路径 | 定位与核心特性 |
|---|---|---|
| **v1.1 同步基线** | [`kurisu-enig-pcb/hardware/project/ProPrj_._2026-10-28.epro2`](kurisu-enig-pcb/hardware/project/ProPrj_._2026-10-28.epro2)<br>[`kurisu-enig-pcb/hardware/gerber/Gerber_v1.1_2026-10-28.zip`](kurisu-enig-pcb/hardware/gerber/Gerber_v1.1_2026-10-28.zip) | 同步自上游 Release `2026-10-28` 修复 DRC 后的原生嘉立创 EDA 工程与 Gerber |
| **v1.2 纯装饰精修版** | [`kurisu-enig-pcb/hardware/v1.2-decorative/`](kurisu-enig-pcb/hardware/v1.2-decorative/) | 全面 DFM 精修 + 背面 45° 防刮斜纹（沉金面积压至 `16.28%`，满足 ≤20% 免费券红线）+ 双圆孔改 **PTH 沉金孔** + 预埋 `JLCJLCJLCJLC` + 真实可扫 Code128 条码（`1.048596`）+ 红莉栖专属台词 + `PHONEWAVE (仮)` + `1.048596` 透光窗 |
| **v2.0 无源 NFC + 暖橙背光版** | [`kurisu-enig-pcb/hardware/v2.0-nfc-led/`](kurisu-enig-pcb/hardware/v2.0-nfc-led/) | 在 v1.2 全部精修基础上，**单芯片 NXP NT3H2111（`C710403`）+ 底部黑油隐形 13.56 MHz 平面螺旋天线 + 3 颗 0402 600nm 暖橙 LED（`C130720`）**，无需电池/单片机，手机碰一碰同时读写 NFC 并点亮正面 `1.048596` 辉光管透光窗！ |

### 视觉效果预览

| v1.2 精修版正反面（自然光） | v2.0 NFC 触发暖橙背光模拟 | v2.0 双面隐形布线 X 光图 |
|---|---|---|
| ![v1.2正反面](kurisu-enig-pcb/hardware/v1.2-decorative/previews/front-and-back.png) | ![v2.0暖橙背光](kurisu-enig-pcb/hardware/v2.0-nfc-led/previews/front-nfc-backlit.png) | ![v2.0布线X光](kurisu-enig-pcb/hardware/v2.0-nfc-led/previews/copper-routing-xray.png) |

详细打板参数、NFC + LED 焊接指南、DFM 工具与版权说明请见 [`kurisu-enig-pcb/README.md`](kurisu-enig-pcb/README.md) 和 [`kurisu-enig-pcb/docs/nfc-led-assembly.md`](kurisu-enig-pcb/docs/nfc-led-assembly.md)。
