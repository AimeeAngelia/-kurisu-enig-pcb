# 文件与版本结构

```text
kurisu-enig-pcb/
  hardware/
    project/
      ProPrj_._2026-10-28.epro2     v1.1 同步自上游 Release 的最新嘉立创 EDA 专业版工程
      kurisu-enig.epro              v1.0 归档工程 (2026-09-16)
    gerber/
      Gerber_v1.1_2026-10-28.zip    v1.1 同步自上游 Release 的制板文件
    layers/                         v1.0/v1.1 原始 6 层 PNG / SVG 基准素材
    mechanical/                     板框与孔槽 DXF、实体板 mask
    v1.2-decorative/                v1.2 全面精修纯装饰版 (2层沉金免费券兼容)
      layers/                       精修后 6 层 PNG / SVG
      kicad/                        KiCad 8 工程 (.kicad_pro / .kicad_pcb)
      gerber/                       独立回渲校验通过的 RS-274X Gerber + PTH 钻孔 ZIP
      previews/                     自然光正反面合成预览
      dfm-report.json               形态学 DFM 预检报告
      build-verification.json       Gerber 回渲保真验证报告
    v2.0-nfc-led/                   v2.0 隐形天线无源 NFC + 0402 暖橙背光版 (2层沉金免费券兼容)
      layers/                       v2.0 6 层 PNG / SVG（含底部净空与外框防涡流微缝）
      kicad/                        KiCad 8 完整工程 (.kicad_pro / .kicad_sch / .kicad_pcb)
      gerber/                       含底部钢网(GBP)与过孔/PTH钻孔的完整 Gerber ZIP
      manufacturing/                JLCPCB/LCSC 核验 BOM & CPL 贴片坐标 CSV
      previews/                     自然光预览、暖橙背光模拟、布线 X 光图、Gerber 独立回渲图
      dfm-report.json               形态学 DFM 预检报告
      build-verification.json       Gerber 回渲 + 电气网络防短路 DRC + NFC 线圈谐振报告
  docs/
    fabrication.md                  打板参数与下单指南
    nfc-led-assembly.md             v2.0 无源 NFC + 0402 暖橙 LED 电路与焊接指南
    v2.0-nfc-schematic.svg          v2.0 矢量原理图
    files.md                        本文件说明
  tools/                            DFM 预检、精修管线、Code128、NFC 线圈计算、KiCad/Gerber 生成与单元测试
  CHECKSUMS.json                    全仓库文件 SHA-256 校验清单
```

## 六个基础图层的物理语义

| 文件前缀 | KiCad / EDA 图层 | 含义 |
|---|---|---|
| `F_Cu` | `F.Cu` / 1 顶层 | 正面铜（开窗处呈沉金，不开窗处为黑油下隐形走线/天线） |
| `F_Mask` | `F.Mask` / 5 顶层阻焊 | 正面阻焊开窗（有铜=沉金，无铜且背面同步开窗=半透明 FR-4 透光窗） |
| `F_Silkscreen` | `F.SilkS` / 3 顶层丝印 | 正面白色丝印 |
| `B_Cu` | `B.Cu` / 2 底层 | 背面铜（共同顶视坐标） |
| `B_Mask` | `B.Mask` / 6 底层阻焊 | 背面阻焊开窗（共同顶视坐标） |
| `B_Silkscreen` | `B.SilkS` / 4 底层丝印 | 背面白色丝印（共同顶视坐标，预览时水平镜像为正常阅读方向） |
