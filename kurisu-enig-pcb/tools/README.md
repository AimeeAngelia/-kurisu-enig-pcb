# 图层辅助工具

这些工具处理本仓库的黑白分层，不生成或重新绘制人物。

Python 3.10+，依赖安装到自己的虚拟环境：

```sh
python -m pip install -r tools/requirements.txt
```

在仓库根目录执行，例如：

```sh
python tools/pcb_art.py audit --copper hardware/layers/F_Cu.png --opening hardware/layers/F_Mask.png --silk hardware/layers/F_Silkscreen.png --board hardware/mechanical/solid-board-mask.png --width-mm 49.87 --height-mm 99.87 --require-equal-opening --output work/front-check.json
python tools/mask_svg.py hardware/layers/F_Cu.png work/F_Cu.svg --width-mm 49.87 --height-mm 99.87 --report work/svg-check.json
```

检查输出包括包围盒、面积、重叠及板外像素；不包含完整线宽/间距 DRC。脚本拒绝覆盖已有输出，请使用新目录或版本名。

`verify_svg.cjs` 为可选 Node.js + Sharp 校验工具：

```sh
node tools/verify_svg.cjs work/F_Cu.svg hardware/layers/F_Cu.png work/svg-roundtrip.json
```

它在源分辨率下检查 SVG 回渲像素，Sharp 必须已安装并可从模块路径找到；也可通过 `PCB_ART_SHARP_PATH` 指定现有安装。详情用各工具 `--help` 或查看文件开头说明。
