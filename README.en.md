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

## Capability matrix

| What you want to do | Where to start | What you can change or save |
| --- | --- | --- |
| Create a presentation from a brief or document | Tell the Agent your topic, audience, and goal | Review the slide outline and revise titles, key points, and order. Approve it to generate `slides.json` and editable HTML. |
| Use a PowerPoint as a reference | Supply a reference `.pptx` | Extract layout, color, typography, and narrative structure into `reference-blueprint.json` to guide the new deck. |
| Rearrange a slide or replace part of it | Specify the slide and area for the Agent to edit in `slides.json` | Arrange text, images, and swimlanes in a composition page using the deck theme. The `contrast-split` layout supports replacing just the right column. |
| Replace text inside a reference image or improve clarity | Give the Agent the source image, target text area, and replacement copy | Replace the text in its original area. Improve clarity while preserving composition, colors, and icons. Update the image in the source and rebuild. |
| Fine-tune on-slide text and style | Press **E** in the editable HTML | Edit text outlined with dashed borders. The toolbar supports changing the theme or accent, reordering, duplicating, deleting, and undoing. Export JSON to save your edits. |
| Add motion or tooltips | Update the layout options in JSON and rebuild | Cycle diagrams support an upward entrance animation on slide entry. Cycle diagrams, process flows, and 2×2 matrices support hover and keyboard-focus tooltips. |
| Revise and deliver speaker notes | Use presenter view with **P**, or edit `speakerNotes` in the source | Rehearsal drafts are stored in the current browser. To ship the notes with the file, update `speakerNotes` and rebuild. |
| Check the deck | Run `validate_deck.py` | Check slide count, required notes, text and table density, theme color contrast, and markup for configured tooltips. |
| Export and deliver | Choose an export in the editing toolbar or run the PowerPoint fill script | Share offline HTML, save a 16:9 PDF from the browser print dialog, or retain JSON for further editing. For native `.pptx`, use a PowerPoint template and a placeholder mapping. |

## Views and controls

| View | How to open it | What you can do |
| --- | --- | --- |
| Slide show | Open the HTML | Navigate with the arrow keys, jump to the first or last slide with `Home` / `End`, and toggle full screen with **F**. |
| Canvas editor | Press **E** in the editable HTML or click the edit and export button | Edit text in place, adjust the theme and slide order, and export. Click the edit and export button again to leave edit mode. |
| Slide overview | Press **Esc** during the slide show | See all slide thumbnails and click one to jump to it. |
| Presenter view | Press **P** | See the current slide, next slide, notes, and timers. Control the audience screen with black, white, and freeze modes, a laser pointer, and circle annotations. |
| Audience window | Open it from presenter view | Move the window to a second display or share it with your audience. Slides and annotations stay in sync. Notes and timers stay in presenter view. |
| Print preview | Choose PDF export in the editing toolbar | Choose Save as PDF in the browser print dialog to produce 16:9 pages. |
| Final HTML | Export the final HTML from the editing toolbar | Present from a toolbar-free file with navigation keys, full screen, the overview, and presenter view. |

### Save text edits for the next revision

1. Open the editable `deck.html`, press **E**, and click the text outlined with a dashed border to edit it.
2. Export JSON and keep `slides-edited.json` as the source for your next revision. It includes your canvas text, theme, and slide order changes.
3. Give it to the Agent for further edits, or use it as the input to the build and validation commands in Quick start. Export final HTML or PDF when you also need a presentation file. Store notes you want to deliver in `speakerNotes` and save edits to text inside an image by replacing the image in the source.

## Documentation

- [Skill workflow](SKILL.md)
- [Slide JSON reference](references/ppt-json-schema.md)
- [Local composition, image edits, and animation](references/local-composition.md)
- [Themes and layout rules](references/visual-theme-tokens.md)

## License

[MIT](LICENSE)
