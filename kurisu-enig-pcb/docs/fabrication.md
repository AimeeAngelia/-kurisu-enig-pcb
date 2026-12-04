# 复刻与打板参数

## 1. 推荐通用参数（v1.1 / v1.2 / v2.0 均适用）

| 项目 | 建议 |
|---|---|
| 板材 / 铜层数 | FR-4 / **2 层** |
| 尺寸 | 按板框自动识别，约 `49.87 × 99.87 mm`（满足嘉立创 `10×10 cm` 免费券） |
| 板厚 / 外层铜厚 | `1.6 mm` / `1 oz` |
| 阻焊颜色 / 字符 | 黑色阻焊 / 白色丝印（预算允许时可选高精度丝印，小字和条码更锐利） |
| 表面处理 | **沉金（ENIG）**（v1.2 / v2.0 双面沉金占比均 `< 19.2%`、均值 `~16.3%`，满足嘉立创 ≤20% 沉金免费券要求） |
| 过孔覆盖 | 过孔盖油（Tented，v2.0 必须选盖油以隐藏走线与过孔） |
| 出货方式 | 单片 |
| 加客编方式 | v1.2 / v2.0 选「**指定位置加客编**」（背面底边已预埋 `JLCJLCJLCJLC`）；v1.1 需手动在背面底部放置客编 |
| SMT / 钢网 | v1.1 / v1.2 不需要；v2.0 见 [`nfc-led-assembly.md`](nfc-led-assembly.md) |

## 2. 不同版本的下单路线

### 路线 A：嘉立创 EDA 专业版一键下单（使用 EDA 免费沉金券）
- **原版 v1.1**：直接导入 [`hardware/project/ProPrj_._2026-10-28.epro2`](../hardware/project/ProPrj_._2026-10-28.epro2) → 3D 预览确认 → 领「PCB 沉金免费券」（注意**不是**沉金+SMT 券）→ 右上角一键下单。
- **精修 v1.2 / NFC 发光 v2.0**：打开嘉立创 EDA 专业版 → `文件 → 导入 → KiCad`，导入 `hardware/v1.2-decorative/kicad/` 或 `hardware/v2.0-nfc-led/kicad/` 下的 `.kicad_pro` / `.kicad_pcb`（及 `.kicad_sch`）→ 3D 预览与 DRC 确认 → 一键下单。

### 路线 B：直接上传 Gerber ZIP（最快捷，适用于通用券或任意板厂）
- v1.1 基线：[`hardware/gerber/Gerber_v1.1_2026-10-28.zip`](../hardware/gerber/Gerber_v1.1_2026-10-28.zip)
- v1.2 纯装饰精修版：[`hardware/v1.2-decorative/gerber/Gerber_kurisu_v1.2_decorative.zip`](../hardware/v1.2-decorative/gerber/Gerber_kurisu_v1.2_decorative.zip)
- v2.0 无源 NFC + 暖橙背光版：[`hardware/v2.0-nfc-led/gerber/Gerber_kurisu_v2.0_nfc_led.zip`](../hardware/v2.0-nfc-led/gerber/Gerber_kurisu_v2.0_nfc_led.zip)

下单前务必在嘉立创下单助手 / DFM 预览中核对：
1. 正反面文字阅读方向正确；
2. 顶部两颗 `3.56 mm` 圆孔（v1.2/v2.0 为 PTH 沉金孔，v1.1 为 NPTH 孔）与 `24.13 × 2.832 mm` 挂绳长圆槽正确贯通；
3. v2.0 底部隐形 NFC 天线与 `VOUT`/`GND` 走线均被黑油完全覆盖（`GTS`/`GBS` 无开窗），背面焊盘与正面 `1.048596` 透光窗开窗无误。

## 3. 关键机械尺寸

- 两圆孔中心（顶视 CAD 坐标）：`(3.924, -3.810)`、`(45.834, -3.810)` mm，钻孔直径 `3.56 mm`（v1.2 / v2.0 为 PTH 沉金焊盘外径 `4.66 mm`）。
- 长圆槽：左上角 `(12.827, -2.499)` mm，宽 `24.13 mm`、高 `2.832 mm`，端圆半径 `1.416 mm`。
