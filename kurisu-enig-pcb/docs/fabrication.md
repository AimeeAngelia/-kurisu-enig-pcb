# 复刻与打板参数

## 推荐参数

| 项目 | 建议 |
|---|---|
| 板材 | FR-4 |
| 铜层数 | 2 层 |
| 板厚 | 1.6 mm |
| 外层铜厚 | 1 oz |
| 阻焊颜色 | 黑色，按下单页可选项选择 |
| 字符 | 白色普通/标准丝印 |
| 表面处理 | 沉金 |
| 出货方式 | 单片 |
| SMT、钢网 | 本版无器件，不需要 |

尺寸按工程板框识别，约 49.87×99.87 mm。油墨深浅、金厚、价格及交期以工厂实际选项为准；编辑器中红/蓝/黄的图层颜色不是实物配色。

## 工程检查顺序

1. 导入 `hardware/project/kurisu-enig.epro`。
2. 用 3D 查看同一块板的正反面：文字方向正确，两个圆孔和长圆槽真正贯通。
3. 在“设计 → 检查DRC”查看错误及规则配置，逐项核对制造间距。艺术板也需要检查细线、露铜、丝印与板边/槽边。
4. 通过“导出 → PCB制板文件（Gerber）”导出，再在 Gerber 查看器或嘉立创 DFM 中检查各层。不要仅根据配色预览判断制造输出。
5. 确认生产稿中的人物、日文、小字、开窗和孔槽后再生产。

两圆孔中心采用共同顶视 CAD 坐标 (3.924,-3.810)、(45.834,-3.810) mm，直径均为 3.56 mm。长圆槽左上角 (12.827,-2.499) mm，宽24.13、高2.832 mm，圆端半径1.416 mm。

装饰环不是真正孔边；用 DXF 重建时应区分闭合板框与挖槽类型，避免照装饰环重新描孔。实体板mask只供图稿检查，也不能替代钻孔/外形生产文件。

## 官方参考

- [嘉立创 EDA 工程导入](https://prodocs.lceda.cn/cn/import-export/import-easyeda-pro/)
- [板框及 DXF 孔槽类型](https://prodocs.lceda.cn/cn/pcb/place-board-outline/)
- [3D预览](https://prodocs.lceda.cn/cn/pcb/view-preview-3d/)
- [Gerber 导出与检查](https://prodocs.lceda.cn/cn/pcb/export-pcb-fabrication-file-gerber/index.html)
- [嘉立创工艺能力](https://www.jlc.com/portal/vtechnology.html)

规则会随厂家、工艺和版本变化，复刻时重新确认。仓库提供工程素材，不保证未经检查的文件可以直接投产。
