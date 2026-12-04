# 图层、DFM 预检与 PCB 自动构建工具链

Python 3.10+，仅依赖 `numpy` 与 `Pillow`（零额外重依赖）：

```sh
python -m pip install -r tools/requirements.txt
```

## 1. DFM 形态学预检与五色预览（`tools/pcb_art.py`）

保留原有 `binarize` / `split` / `audit` / `transfer` / `compare` / `preview` / `pack` 全部命令，并新增：
- **`dfm`**：双面形态学 DFM 预检，自动检查嘉立创 **≤ 20% 沉金面积红线**、铜/丝印细线比例、黑色阻焊桥窄缝面积（`≤ 0.12 mm` / `≤ 0.18 mm`）、丝印到开窗间距（`< 0.15 mm`）、铜/丝印到板边与孔槽距离、双面铜平衡率以及半透明 FR-4 透光窗面积。
- **`preview` 增强**：支持区分黑油底、沉金、白丝印、黑油盖铜隐形走线、以及 FR-4 透光窗/暖橙背光效果。

```sh
python tools/pcb_art.py dfm \
  --front-copper hardware/v1.2-decorative/layers/F_Cu.png \
  --front-opening hardware/v1.2-decorative/layers/F_Mask.png \
  --front-silk hardware/v1.2-decorative/layers/F_Silkscreen.png \
  --back-copper hardware/v1.2-decorative/layers/B_Cu.png \
  --back-opening hardware/v1.2-decorative/layers/B_Mask.png \
  --back-silk hardware/v1.2-decorative/layers/B_Silkscreen.png \
  --board hardware/mechanical/solid-board-mask.png \
  --edge-ignore-mask hardware/v1.2-decorative/pth-pads-mask.png \
  --width-mm 49.87 --height-mm 99.87 --output work/dfm-check.json
```

## 2. 一键复现精修图稿与双版本 PCB 工程

```sh
# 1) 从原始分层生成 v1.2-decorative 与 v2.0-nfc-led 精修图层、SVG、DFM 报告与预览图
python tools/refine_artwork.py

# 2) 生成两版 KiCad 8 工程、RS-274X Gerber+钻孔包、BOM/CPL、原理图 SVG 并执行独立回渲 + 全网络 DRC
python tools/build_pcb.py
```

## 3. 专项模块与单元测试

- `tools/nfc_coil.py`：13.56 MHz 平面矩形螺旋天线电感/谐振频率计算与走线生成。
- `tools/code128.py`：ISO/IEC 15417 Code128-B/C 条形码编码、栅格化及自带解码自校验。
- `tools/pcb_geometry.py`：等深轮廓提取、RS-274X `%LPD*%`/`%LPC*%` Gerber 生成、独立 Gerber 回渲验证与 KiCad 8 S-expression 输出。
- 运行全部单元测试：

```sh
python -m unittest discover -v -s tools -p "test_*.py"
```
