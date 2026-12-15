# Selecting part of a block in the preview

## 中文摘要

- **结论：可以做到真正的字符级拖选。** 做法是把被点的块原地换成 preview view 里的真实 buffer 文本，夹在上下两个 `LAYOUT_BLOCK` phantom 之间。4200 和 4215 上用真实鼠标拖动，都精确选中了 `quick brown fox jumps over the lazy dog`；原生 Copy 一字不差，双击能选中单词（§3.3）。
- **附带发现：** 把 `subl:` 链接放在没有 `on_navigate` 的 phantom 里，ST 会直接运行命令，并传入 `event`，内容是 `button`、`modifier_keys`（含 `primary`）和窗口坐标 `x`/`y`。这样可以去掉 ADR 0030 里按平台读修饰键的 `adapter/modifiers.py`（§3.1）。
- **逐词链接也可行，但只能两次点击，不能拖。** 正文 0 像素差；100 KB 文档的 layout 中位数为：块 50 ms、逐词 90 ms、逐字 340 ms（§3.2）。
- **建议：** 先把 ADR 0030 的点击改用 `subl:` event；再做原地文本块原型。实现前要先解决对齐、该块的行内样式丢失、文档中部的滚动跳动和嵌套块拆分这几个问题（§4、§5）。
- **原型结果（§6）：** 两步都已完成（ADR 0031、ADR 0032，Phil 2026-12-15 看过外观后接受）。README 中部点击后视口不动，块上方内容最多偏移 2px；对齐靠 `margin` 加上半段去掉 `padding-left`。代价是 live 块变成纯文本：粗体、链接色和代码框都会丢，块可能因此多换或少换一行；代码块之后用 `assign_syntax` 保住了语法颜色。
- **Windows（2026-12-15，4215 和 4200，§6）：** 真实鼠标的点击、修饰键、拖选和 Copy 都正常。修了两处：Windows 上的字体是 Arial，不是 Segoe UI；minihtml 只画 CSS 行高比字体自然行高多出部分的一半（Linux 也一样），所以 live 文本的行距从 24 px 改成 22 px，与 preview 一致。macOS 仍未验证。
- 三个顾问的排序见 §2。

## 1. Question

ADR 0030 selects whole blocks. Users expect to select a few words with the
mouse, as in a browser. Fable 5.2, GPT Astra 6.3 (xhigh) and Gemini 4 Neon
(xhigh) were each given the same brief (constraints, the measured phantom
facts, ADR 0001/0028/0030 and the renderer) and asked for API surfaces,
ranked approaches with 30-minute experiments, and rejected ideas. Their
cheapest experiments were then run here.

## 2. What the advisors proposed

| | Fable 5.2 | GPT Astra 6.3 | Gemini 4 Neon |
| --- | --- | --- | --- |
| 1st | Word links, click + Shift+click, Shift+arrows to characters | Word links in the selected block only ("armed") | Block promoted to buffer text in place |
| 2nd | Block promoted to buffer text in place | Output panel with the block's text | Word links in the selected block, then keyboard |
| 3rd | Drag emulation by polling the OS button | Block promoted to buffer text in place | Output panel |
| Step 0 | `subl:` link + `want_event` for x, y, modifiers | Same, "cheap, do not depend on it" | Missed it: said only `on_navigate` |

All three agree that no API gives hit testing inside minihtml, and that a
real `View` is the only native selection. None found anything beyond these
families.

## 3. Measurements

Build 4215 and 4200, Linux, Xvfb, real input through `xdotool`, 2026-12-15.

### 3.1 `subl:` links in a phantom without a callback

A phantom built with no `on_navigate` runs a `subl:` href as a command. A
command whose `want_event()` returns `True` gets:

```text
click        {"button": 1, "modifier_keys": {}, "x": 1270.0, "y": 124.0}
Shift+click  {"button": 1, "modifier_keys": {"shift": true}, ...}
Ctrl+click   {"button": 1, "modifier_keys": {"ctrl": true, "primary": true}, ...}
drag A -> B  the link under the release, release coordinates only
```

`x`/`y` are window coordinates; `view.window_to_layout` turns them into
document coordinates. Both `TextCommand` (on the preview view) and
`WindowCommand` work. Identical on 4200 and 4215. A phantom *with* a callback
hands the `subl:` href to the callback instead, which is what the package
does today, so this needs every link in the body (real links included) to
become a command link and the callback to go.

`on_hover` does fire over the phantom, but always with point 0 and
`HOVER_MARGIN`: no use.

### 3.2 Word and character links

Every block target split into one link per word, or per character, with the
spaces left between links:

| | Pixels differing from block targets |
| --- | --- |
| `README.md` at 45%, words | 0 |
| `README.md` at 45%, characters | 0 |
| Rich fixture (CJK, table, lists, quote), words or characters | 0 in prose; highlighted code lost its colours |

The code-block loss is the experiment's fault: links put inside the
highlighter's coloured spans take `a.mg-t`'s colour. Code needs its links
outside the spans, or line-level links.

Layout cost on `tests/fixtures/benchmark-100k.md`, `sublime_text` CPU per full
layout, six alternations each:

| Targets | Links | HTML | Median |
| --- | --- | --- | --- |
| Blocks (shipped) | 2,311 | 332 KB | 50 ms |
| Words | 12,323 | 716 KB | 90 ms |
| Characters | 63,170 | 2.7 MB | 340 ms |

### 3.3 Block promoted to buffer text

`select.md`'s first paragraph was cut out of the body: the buffer became
`"\n" + block.text`, with `Phantom(Region(0), above, LAYOUT_BLOCK)` and
`Phantom(Region(view.size()), below, LAYOUT_BLOCK)`. View settings:
`font_face` Ubuntu, `font_size` 12, `margin` 13, `line_padding_top/bottom` 2.

- The text sits between the two phantoms, in place.
- A real drag selected exactly `quick brown fox jumps over the lazy dog`;
  native Copy put exactly that on the clipboard; a real double-click selected
  `emphasis`. `is_widget` and read-only do not stop `drag_select`.
- The view stayed at the top; the heading moved down about 6 px; the
  paragraph wrapped one line shorter.
- Seen: the phantoms sit about 20 px further right than the text; the
  promoted paragraph loses bold, emphasis, inline-code and link styling; the
  minimap appeared once the buffer had text.

Same result on 4200.

## 4. Recommendation

1. **Switch ADR 0030's clicks to `subl:` command links with `want_event`.**
   This drops `adapter/modifiers.py` and its untested macOS and Windows code
   (and Wayland, where it cannot work). It is small and independent.
2. **Prototype the promoted block as the way to select part of a block.**
   It is the only approach with a real drag, character precision, double-click
   and Shift+arrows. A proposed flow: a click makes the block live with all
   of its text selected, so Copy behaves as today; a drag inside refines the
   selection; Shift+click on another block goes back to block selection;
   Escape, a click elsewhere or a source edit restores the phantom. The first
   drag on a block that is not live yet is lost, because the phantom swallows
   the press.
3. **Keep word links as the fallback** if the promoted block's look is
   rejected: always-on costs 1.8× layout on the benchmark; limited to the
   selected block, it costs nothing.

## 5. Open questions before building 2

- Aligning text and phantoms: the margin, and the phantoms' body padding.
- Inline styling in the promoted block. Per Gemini, citing
  [sublime_text#279](https://github.com/sublimehq/sublime_text/issues/279),
  a proportional `font_face` renders no bold or italic; not checked here.
  Link colour and the inline-code background could come back through
  `add_regions`.
- Promoting a block halfway down a long document: does the viewport jump?
  Only the top of a short document was measured.
- Nested blocks (a list item in a quote, a table cell) and code blocks,
  which could keep their highlighting with `assign_syntax`.
- Find marks, scrolling keys, zoom and re-renders while a block is live.

Evidence: `/tmp/mdglance-st/evidence/wordsel-20261215-153638`,
`events-20261215-153934`, `live-20261215-154340` (4215) and
`/tmp/mdglance-st-4200/evidence/events-20261215-154050`,
`live-20261215-154441`; the advisors' replies and the experiment scenarios
are in the session scratchpad, `xmodel/` and `wordsel/`.

## 6. Prototype result (2026-12-15)

Steps 1 and 2 are built: [ADR 0031](../adr/0031-links-on-a-surface-are-command-links.md)
for the command links, [ADR 0032](../adr/0032-a-selected-block-is-laid-out-as-editor-text.md)
for the promoted block, accepted after Phil reviewed its look by hand.
Answers to §5:

- **Alignment.** `margin` moves a block phantom's left edge only (a red
  full-width phantom ran from x = 10, 34, 58 to 1671 at margins 4, 28, 52).
  So the body's side padding becomes the margin, the halves drop their left
  padding and keep their right one. With the right padding dropped as well,
  the halves wrapped wider and a click halfway down the README moved the
  text above it up by about 128 px. `wrap_width` must stay 0: Sublime lays
  block phantoms out at the wrap width too, and with the text wrapped at
  the block's edge the halves wrapped narrower and the text above moved
  down by 88 px. So the text runs into the right padding.
- **Mid-document jump.** None above the block: halfway down the README the
  viewport stayed put and the text above moved at most 2 px. The first
  line's change of height is taken up by the upper half's top padding; at
  the top of a short document it had moved everything 8 px before that.
  Below the block, a line can wrap one word differently without the inline
  look, so the block can grow or shrink by a line.
- **Inline styling.** Not attempted for prose: the live block is plain
  text in the body face. A code block keeps its colours (`assign_syntax`,
  added after the review of the look) and loses its box; giving it a margin
  of its own moved the phantoms with it, and a click on the heading then
  missed, so code stays 1 rem left of its box.
- **Nested blocks.** `selection.split` closes and reopens the open elements,
  so a list item in a nested list leaves two valid lists; tables stay whole
  blocks.
- **Keys.** Up, Down, Page Up, Page Down, Home and End keep scrolling;
  Left, Right and Shift+arrows are the editor's in the text. Find does not
  mark inside the live block. Zoom repaints it.

Phil reviewed the look by hand on 2026-12-15 and accepted plain text in
place of the block; code then got its colours back with `assign_syntax`.
Windows was run on 2026-12-15, builds 4215 and 4200: clicks, modifiers,
drag and Copy work with the real mouse. It also showed two things now
fixed (ADR 0032): the face there is Arial, not Segoe UI, and minihtml
draws only half of a CSS line height's extra over the font's, on Linux
too, so the live text's lines were 24 px apart against the preview's 22.
Still open: `add_regions` for links and inline code, and the macOS face
and size.

Evidence: `select_text` and `select`, 4215 and 4200,
`/tmp/mdglance-st/evidence/select_text-20261215-180003`,
`/tmp/mdglance-st-4200/evidence/select_text-20261215-180237`.
