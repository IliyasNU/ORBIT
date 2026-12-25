from __future__ import annotations

import random
import uuid

import pytest

from orbit.modules.pages import templates
from orbit.modules.pages.blocks import (
    blocks_to_markdown,
    blocks_to_text,
    clean_json,
    inline_text,
    iter_blocks,
    linked_files,
    linked_pages,
    make_block,
    markdown_to_blocks,
    rewrite_ids,
    with_new_ids,
)

PAGE = "22222222-2222-4222-8222-222222222222"
FILE = "11111111-1111-4111-8111-111111111111"


def shape(blocks):
    """Blocks without ids and default props, to compare structure."""
    out = []
    for b in blocks:
        props = {k: v for k, v in b["props"].items() if v not in ("default", "left", "")}
        item = {"type": b["type"], **({"props": props} if props else {})}
        if b.get("content"):
            item["content"] = b["content"] if isinstance(b["content"], dict) else [
                (i["text"], *i["styles"]) if i["type"] == "text" else (i["href"], inline_text(i)) for i in b["content"]
            ]  # fmt: skip
        if b["children"]:
            item["children"] = shape(b["children"])
        out.append(item)
    return out


CANONICAL = f"""# Лекция 3: деревья поиска

Обычный абзац с **жирным**, *курсивом*, ***обоими***, ~~зачёркнутым~~, `кодом` и [ссылкой](https://example.com/a_b).\\
Вторая строка. Адрес: https://ru.wikipedia.org/wiki/Дерево.

## Списки

- один
  - вложенный
    1. глубже
    2. ещё
- два

  Абзац внутри пункта.

  ```js
  const x = 1;

  const y = 2;
  ```
- [ ] дело
- [x] сделано
  - [ ] подзадача

5. пятый
6. шестой

### Остальное

> Цитата первая.\\
> Продолжение.
>
> Второй абзац.
>
> - пункт в цитате

> [!TIP]
> Совет с **выделением**.

| Тема | Балл | Дата |
| --- | ---: | :---: |
| AVL \\| RB | **5** | 12.05 |
| `a \\| b` | 4<br>из 5 |  |

![Схема](/api/files/{FILE}/download "Рис. 1")

[Файл.pdf](/api/files/{FILE}/download)

[Связанная страница](/p/{PAGE})

<!-- orbit:taskView {{"scope": "course", "scopeId": "{PAGE}", "filter": "open"}} -->

Формула $a_1 * b_1 = c*d$ и отдельно:

$$
x
=
\\{{1, 2\\}}
$$

---

Конец.
"""


def test_canonical_markdown_is_reproduced_exactly():
    blocks = markdown_to_blocks(CANONICAL)
    assert blocks_to_markdown(blocks) == CANONICAL
    ids = [b["id"] for b in iter_blocks(blocks)]
    assert len(ids) == len(set(ids))


def test_structure_matches_the_editor():
    blocks = markdown_to_blocks(CANONICAL)
    kinds = [b["type"] for b in blocks]
    assert kinds == [
        "heading", "paragraph", "heading", "bulletListItem", "bulletListItem", "checkListItem", "checkListItem",
        "numberedListItem", "numberedListItem", "heading", "quote", "callout", "table", "image", "file", "pageLink",
        "taskView", "paragraph", "paragraph", "divider", "paragraph",
    ]  # fmt: skip
    two = blocks[4]
    assert shape([two]) == [{
        "type": "bulletListItem", "content": [("два",)], "children": [
            {"type": "paragraph", "content": [("Абзац внутри пункта.",)]},
            {"type": "codeBlock", "props": {"language": "js"}, "content": [("const x = 1;\n\nconst y = 2;",)]},
        ],
    }]  # fmt: skip
    assert blocks[7]["props"]["start"] == 5 and "start" not in blocks[8]["props"]
    table = blocks[12]["content"]
    assert table["type"] == "tableContent" and table["headerRows"] == 1 and table["columnWidths"] == [None] * 3
    cell = table["rows"][1]["cells"][1]
    assert cell["type"] == "tableCell" and cell["props"]["textAlignment"] == "right"
    assert cell["content"] == [{"type": "text", "text": "5", "styles": {"bold": True}}]
    assert blocks[13]["props"] | {"url": f"/api/files/{FILE}/download", "name": "Схема", "caption": "Рис. 1"} == blocks[13]["props"]
    assert blocks[15]["props"] == {"pageId": PAGE, "title": "Связанная страница"}


@pytest.mark.parametrize(
    ("md", "expected"),
    [
        ("Заголовок\n===\nтекст", [{"type": "heading", "props": {"level": 1}, "content": [("Заголовок",)]}, {"type": "paragraph", "content": [("текст",)]}]),
        ("#### Глубокий ####", [{"type": "heading", "props": {"level": 3}, "content": [("Глубокий",)]}]),
        ("#тег и #ещё", [{"type": "paragraph", "content": [("#тег и #ещё",)]}]),
        ("snake_case_name и 2 * 3 * 4", [{"type": "paragraph", "content": [("snake_case_name и 2 * 3 * 4",)]}]),
        ("**«Название»** и __ещё__", [{"type": "paragraph", "content": [("«Название»", "bold"), (" и ",), ("ещё", "bold")]}]),
        ("a **b *c* d** e", [{"type": "paragraph", "content": [("a ",), ("b ", "bold"), ("c", "bold", "italic"), (" d", "bold"), (" e",)]}]),
        ("**незакрыто", [{"type": "paragraph", "content": [("**незакрыто",)]}]),
        ("около ~5 минут, ~10 раз", [{"type": "paragraph", "content": [("около ~5 минут, ~10 раз",)]}]),
        ("\\*не курсив\\* &amp; &copy;", [{"type": "paragraph", "content": [("*не курсив* & ©",)]}]),
        ("<b>жир</b> и <u>черта</u><br>дальше, List<int>", [{"type": "paragraph", "content": [("жир", "bold"), (" и ",), ("черта", "underline"), ("\nдальше, List<int>",)]}]),
        ("[a](https://x.y \"t\") [b][ref] [c]\n\n[ref]: https://ref.example\n[c]: <https://c.example>",
         [{"type": "paragraph", "content": [("https://x.y", "a"), (" ",), ("https://ref.example", "b"), (" ",), ("https://c.example", "c")]}]),
        ("см. (https://a.b/c_(d)), www.site.kz.", [{"type": "paragraph", "content": [("см. (",), ("https://a.b/c_(d)", "https://a.b/c_(d)"), ("), ",), ("https://www.site.kz", "www.site.kz"), (".",)]}]),
        ("до ![кот](https://x.y/cat.png) после", [
            {"type": "paragraph", "content": [("до",)]},
            {"type": "image", "props": {"name": "кот", "url": "https://x.y/cat.png"}},
            {"type": "paragraph", "content": [("после",)]}]),
        ("[клик](javascript:alert(1)) <a href=\"x\">и</a>", [{"type": "paragraph", "content": [("клик и",)]}]),
        ("1. a\n  - b\n2. c", [
            {"type": "numberedListItem", "content": [("a",)], "children": [{"type": "bulletListItem", "content": [("b",)]}]},
            {"type": "numberedListItem", "content": [("c",)]}]),
        ("В 1986 году\n1986. Год", [{"type": "paragraph", "content": [("В 1986 году\n1986. Год",)]}]),
        ("> [!WARNING] Важно\n> текст", [{"type": "callout", "props": {"tone": "warning"}, "content": [("Важно", "bold"), ("\n\nтекст",)]}]),
        ("---\ntitle: X\ntags: [a]\n---\nтекст", [
            {"type": "codeBlock", "props": {"language": "yaml"}, "content": [("title: X\ntags: [a]",)]},
            {"type": "paragraph", "content": [("текст",)]}]),
        ("```\nнезакрытый код\n", [{"type": "codeBlock", "props": {"language": "text"}, "content": [("незакрытый код",)]}]),
        ("a\n\n<!-- заметка -->\n\nb", [{"type": "paragraph", "content": [("a",)]}, {"type": "paragraph", "content": [("b",)]}]),
        ("\tКрасная строка", [{"type": "paragraph", "content": [("Красная строка",)]}]),
        ("", []),
        ("   \n\n", []),
    ],
)  # fmt: skip
def test_markdown_details(md, expected):
    blocks = markdown_to_blocks(md)
    assert shape(blocks) == expected
    once = blocks_to_markdown(blocks)
    assert blocks_to_markdown(markdown_to_blocks(once)) == once


def test_money_is_not_mathematics():
    [p] = markdown_to_blocks("Билет 50$, отель 100$ за *ночь*, а $a*b*c$ это $x$")
    assert [(i["text"], i["styles"]) for i in p["content"]] == [
        ("Билет 50$, отель 100$ за ", {}), ("ночь", {"italic": True}), (", а $a*b*c$ это $x$", {}),
    ]  # fmt: skip


def test_line_breaks_are_kept_but_wrapped_text_is_joined():
    note = "Имя: Иван\nГруппа: CS-21\nОчень длинная строка с пояснением, которая тянется почти до самого края экрана\nи ещё одна"
    assert blocks_to_text(markdown_to_blocks(note)) == note
    wrapped = (
        "Balanced trees keep their height logarithmic, which makes every lookup,\n"
        "insertion and deletion fast even when the keys arrive in sorted order\n"
        "and a plain tree would degrade into a list."
    )
    assert blocks_to_text(markdown_to_blocks(wrapped)) == wrapped.replace("\n", " ")


def test_text_that_looks_like_markup_survives():
    lines = ["# не заголовок", "1. не список", "- тоже нет", "> и не цитата", "---", "| a | b |", "[ ] пусто",
             "[x]: https://a.b", "```", "~~~", "a*b*c", "<div>", "&amp;", "C:\\new\\*", "[text](url)", "==="]  # fmt: skip
    for line in lines:
        block = make_block("paragraph", line)
        again = markdown_to_blocks(blocks_to_markdown([block]))
        assert [b["type"] for b in again] == ["paragraph"], line
        assert blocks_to_text(again) == line


def test_styles_that_markdown_cannot_express_fall_back_to_tags():
    content = [
        {"type": "text", "text": "Глава «Введение»", "styles": {"bold": True}},
        {"type": "text", "text": "и далее", "styles": {}},
        {"type": "text", "text": " подчёркнуто ", "styles": {"underline": True, "textColor": "red"}},
    ]
    md = blocks_to_markdown([make_block("paragraph", content)])
    assert md == "<strong>Глава «Введение»</strong>и далее <u>подчёркнуто</u>\n"
    assert shape(markdown_to_blocks(md))[0]["content"] == [
        ("Глава «Введение»", "bold"), ("и далее ",), ("подчёркнуто", "underline")]  # fmt: skip


def test_random_inline_content_round_trips():
    rnd = random.Random(7)
    pieces = ["слово", "x", " ", "«", "»", ".", "*", "**", "_", "~~", "`", "\\", "[", "](", ")", "<b>", "&lt;", "#",
              "- ", "1. ", "|", "$", "$a_1$", "https://a.b/c", "\n", "!", "😀"]  # fmt: skip
    for _ in range(600):
        content = [
            {"type": "text", "text": "".join(rnd.choices(pieces, k=rnd.randint(1, 5))),
             "styles": {s: True for s in ("bold", "italic", "strike", "code") if rnd.random() < 0.25}}
            for _ in range(rnd.randint(1, 4))
        ]  # fmt: skip
        once = blocks_to_markdown([make_block("bulletListItem", content)])
        assert blocks_to_markdown(markdown_to_blocks(once)) == once


def test_unknown_and_malformed_blocks_degrade_to_text():
    odd = [
        {"type": "kanban3000", "content": [{"type": "mention", "props": {"name": "Айдана"}}, "голый текст", 5, None]},
        {"type": "paragraph", "content": "строкой", "children": [{"type": "hologram", "props": {"title": "Схема"}}]},
        {"type": "table", "content": {"rows": [{"cells": ["a", [{"type": "text", "text": "b"}], {"content": "c"}]}, None]}},
        {"type": "heading", "props": {"level": "огромный"}, "content": [{"text": "Без типа"}]},
        {"type": 12, "props": [], "content": {}, "children": "нет"},
        {"type": "numberedListItem", "props": {"start": True}, "content": None},
        {"type": "image", "props": {"url": "javascript:alert(1)", "name": "кот"}},
        "мусор", None, {},
    ]  # fmt: skip
    md = blocks_to_markdown(odd)
    for word in ("Айданаголый текст", "строкой", "Схема", "| a | b | c |", "# Без типа", "кот"):
        assert word in md
    assert "javascript" not in md
    text = blocks_to_text(odd)
    assert "a | b | c" in text and "Без типа" in text
    for garbage in (None, 5, "x", {}, {"type": "x"}):
        assert blocks_to_markdown(garbage) == "" and blocks_to_text(garbage) == ""
    assert linked_pages(odd) == [] and linked_files(odd) == []


def test_deep_nesting_does_not_overflow():
    block = make_block("bulletListItem", "дно")
    for _ in range(3000):
        block = make_block("bulletListItem", "x", children=[block])
    assert blocks_to_markdown([block]) and blocks_to_text([block])
    assert markdown_to_blocks(">" * 5000 + " a") and markdown_to_blocks("- " * 5000)


def test_links_ids_and_copies():
    blocks = markdown_to_blocks(CANONICAL + f"\n- и [тут](https://orbit.example/p/{PAGE.upper()}?x=1)\n")
    assert linked_pages(blocks) == [uuid.UUID(PAGE)]
    assert linked_files(blocks) == [uuid.UUID(FILE)]
    copy = with_new_ids(blocks)
    assert blocks_to_markdown(copy) == blocks_to_markdown(blocks)
    assert not {b["id"] for b in iter_blocks(copy)} & {b["id"] for b in iter_blocks(blocks)}
    other = str(uuid.uuid4())
    moved = rewrite_ids(blocks, {PAGE: other})
    assert linked_pages(moved) == [uuid.UUID(other)] and PAGE not in str(moved).lower()


def test_unstorable_characters_are_dropped():
    assert clean_json({"a\0": ["x\0y", "\ud83d", 1, None]}) == {"a": ["xy", "", 1, None]}


@pytest.mark.parametrize("template", [t for t in templates.TEMPLATES if t.kind == "page"], ids=lambda t: t.key)
@pytest.mark.parametrize("locale", ["ru", "en"])
def test_built_in_templates_are_valid_documents(template, locale):
    body = template.text(locale).body
    blocks = markdown_to_blocks(body)
    assert {b["type"] for b in iter_blocks(blocks)} <= {
        "heading", "paragraph", "bulletListItem", "numberedListItem", "checkListItem", "table", "callout", "divider", "taskView",
    }  # fmt: skip
    once = blocks_to_markdown(blocks)
    assert blocks_to_markdown(markdown_to_blocks(once)) == once
    assert "!" not in blocks_to_text(blocks), "the voice of the product has no exclamation marks"
