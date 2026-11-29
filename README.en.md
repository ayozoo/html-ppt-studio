# HTML PPT Studio

[简体中文](README.md) · English

HTML PPT Studio is an Agent Skill for building **offline 16:9 presentations**. Turn a plain-language brief, existing documents, or a reference PowerPoint into slides and speaker notes, then generate a single HTML file you can present in a browser.

## Quick start

You need Python 3 and a browser. Run these commands from the repository root. The build and validation scripts use the Python standard library.

```bash
python3 scripts/build_deck.py --json examples/slides.json --output deck.html
python3 scripts/validate_deck.py deck.html --json examples/slides.json
```

Open `deck.html` and use the left and right arrow keys to navigate. Press **E** to edit text, switch themes, reorder slides, or export HTML, PDF, and JSON. Press **P** to open presenter view with current and next slide previews, speaker notes, and a synchronized audience window. Press **Esc** for the slide overview.

## Install and use the Skill

Place the entire repository in the Skill directory of an Agent client that supports `SKILL.md`. Load `html-ppt-studio` using the client's Skill instructions.

- **Create a deck.** Give the Agent your topic, audience, and presentation goal. Review the slide outline before generation. You can also supply a reference `.pptx` to guide the narrative structure, colors, and typography.
- **Edit part of a slide.** Provide the existing `slides.json` and specify the slide number, area, and change. For example, ask to replace the cards on the right of slide 2 with an editable swimlane diagram using the deck's colors.
- **Deliver a PowerPoint.** Supply your own `.pptx` or `.potx` template and use placeholder mapping to fill it with content and speaker notes, producing a `.pptx` file.

## Layouts and interactions

- **Use one theme across the deck.** Mix 11 preset layouts with custom composition pages in Swiss, editorial magazine, or high-contrast minimal styles. Custom composition pages support text, images, and swimlanes. New blocks inherit the deck theme.
- **Add interactions by layout.** Cycle diagrams support an upward entrance animation. Cycle diagrams, process flows, and 2×2 matrices support hover tooltips.
- **Keep an editable source.** Use `slides.json` as the source file. After editing text in the browser, export the updated JSON and rebuild with the same script.

## Documentation

- [Skill workflow](SKILL.md)
- [Slide JSON reference](references/ppt-json-schema.md)
- [Local composition, image edits, and animation](references/local-composition.md)
- [Themes and layout rules](references/visual-theme-tokens.md)

## License

[MIT](LICENSE)
