# HTML PPT Studio

简体中文 · [English](README.en.md)

HTML PPT Studio 是一个用于制作 **16:9 离线演示文稿**的 Agent Skill。把自然语言需求、已有文档或参考 PowerPoint 整理成逐页内容和讲稿，再生成一个可直接在浏览器中放映的 HTML 文件。

## 快速体验

准备 Python 3 和浏览器，在仓库根目录运行。构建与校验脚本使用 Python 标准库。

```bash
python3 scripts/build_deck.py --json examples/slides.json --output deck.html
python3 scripts/validate_deck.py deck.html --json examples/slides.json
```

打开 `deck.html`，用左右方向键翻页。按 **E** 编辑文字、切换主题、调整页序或导出 HTML、PDF 和 JSON。按 **P** 打开演讲者视图，查看当前页、下一页预览和讲稿，并同步独立观众屏。按 **Esc** 查看页面总览。

## 安装并使用 Skill

将整个仓库放入支持 `SKILL.md` 的 Agent 客户端的 Skill 目录，并按客户端的方式加载 `html-ppt-studio`。

- **从零制作**。告诉 Agent 主题、受众和汇报目标，确认逐页大纲后生成演示文稿。也可以提供参考 `.pptx`，借鉴它的叙事结构、配色和字体。
- **局部修改**。提供已有稿的 `slides.json`，说明页码、目标区域和要改的内容。例如「把第 2 页右侧卡片换成可编辑泳道图，沿用整稿配色」。
- **交付 PowerPoint**。提供自己的 `.pptx` 或 `.potx` 母版，通过槽位映射回填内容和讲稿，输出 `.pptx`。

## 版式与交互

- **整稿共用主题**。在瑞士风、电子杂志风和极简强对比三套主题下，混用 11 种固定版式与自由组合页。自由组合页支持文字、图片和泳道图，新增块沿用整稿主题。
- **按页配置交互**。环形图可设置上浮入场。环形图、流程图和四象限矩阵可添加鼠标悬停提示。
- **保留可编辑源稿**。将 `slides.json` 作为源文件。浏览器改字后可导出更新的 JSON，后续用同一构建脚本重新生成。

## 项目文档

- [Skill 工作流](SKILL.md)
- [演示文稿 JSON 字段](references/ppt-json-schema.md)
- [局部编排、图片编辑与动画](references/local-composition.md)
- [主题和排版规则](references/visual-theme-tokens.md)

## 许可证

[MIT](LICENSE)
