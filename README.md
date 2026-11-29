# HTML PPT Studio

用于制作 16:9 离线演示文稿的 Agent Skill。支持从自然语言或参考 PowerPoint 生成内容与讲稿，用统一主题组合页面，并导出可直接在浏览器放映的单文件 HTML。

- 支持 11 种固定版式和自由组合页，局部替换可沿用整稿主题。
- 在浏览器内编辑文字、切换主题、调整页序，并导出 HTML、PDF 或 JSON。
- 支持双屏演讲者视图，也可将内容和讲稿回填到 PowerPoint 母版。

## 使用 Skill

将仓库中的 `SKILL.md`、`scripts/` 和 `references/` 一起放入支持 `SKILL.md` 的 Agent 工作区，按该客户端的方式加载。已有源稿时，可以直接指定页码、目标区域和希望修改的内容。完整工作流见 [SKILL.md](SKILL.md)。

## 运行示例

构建和校验脚本仅使用 Python 标准库。在仓库根目录运行以下命令。

```bash
python3 scripts/build_deck.py --json examples/slides.json --output deck.html
python3 scripts/validate_deck.py deck.html --json examples/slides.json
```

用浏览器打开 `deck.html`。方向键翻页，`E` 打开编辑与导出，`P` 打开演讲者视图。

## 许可证

[MIT](LICENSE)
