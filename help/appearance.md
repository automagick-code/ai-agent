<!--
page: Appearance
opens: Appearance
files: static/js/look.js, static/js/look_pick.js, static/js/arrange.js, static/js/arrange_parts.js, static/js/arrange_order.js, static/js/arrange_tools.js, static/js/arrange_menu.js
-->
# Appearance

How Symphony looks, and the order in which things stand.

## Size, fonts and colors
- **Everything larger or smaller:** the whole window at once.
- **Colors:** click a color and move the three sliders, or type its number. "As it was" takes the change back.
- **Fonts and text size:** each line of the list shows how it will look. "Usual" in a list is how the app comes. The chat and code can have a font and a size of their own.
- **Smooth text:** letters with softer edges. What looks better depends on your screen.
- **Defaults** at the bottom puts all colors, fonts and sizes back.

## The chat
- **Thinking:** how long the model's thinking stays open by itself.
- **Tool steps:** whether the newest step shows what came back from it.
- **Code button:** a button beside the message box for marking code.

## Arrange
Switch **Arrange** on. Each row, section, page and group gets a handle of dots. Drag it, or click it for its menu:

| In the menu | What it does |
|---|---|
| Move up, Move down | One place. At the edge it goes into the next box or section |
| Move to | Straight into another section, or another group of the menu |
| Put inside | The row lies inside the one above it, a little to the right |
| Take out of | The way back |
| Fold | A section, or a row with others inside, opens and shuts with a click. "Always open" takes it back |
| Join with | Two sections become one. "Take out again" parts them |
| Rename | Your own name for it. Leave it empty for the old one |

- **New section** stands between the sections, **New group** at the end of the menu at the left.
- A section with nothing left in it goes away by itself.
- This works on every page with rows. Go to another page while Arrange is on, and go on there. Model settings and Model library stay as they are.
- **Reset** puts this page, the menu or everything back to how the app comes.
- **Save my order** writes your order into the file my-order.json in your folder Downloads.
- **Done** ends it. Everything is saved the moment you change it.

## When something is odd
- **A thing is gone:** look whether the row or section above it is folded (a small arrow before its name). If not, use Reset, "This page".
- **Something new stands at an odd place:** what a new version brings stands where the app puts it, until you move it.
