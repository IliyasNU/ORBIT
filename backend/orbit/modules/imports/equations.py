"""Equations of Word documents as LaTeX, so that lecture notes keep their mathematics.

Word stores an equation as a tree of fractions, roots, sums and so on. Each of them has a counterpart, and what is not
known is replaced by its contents: a formula that is slightly simpler than the original is better than none.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
MAX_DEPTH = 40

_FUNCTIONS = frozenset(
    ["arccos", "arcsin", "arctan", "arg", "cos", "cosh", "cot", "coth", "csc", "deg", "det", "dim", "exp", "gcd", "hom", "inf", "ker", "lg", "lim", "liminf", "limsup", "ln", "log", "max", "min", "sec", "sin", "sinh", "sup", "tan", "tanh"]
)
# Names in Russian textbooks that LaTeX does not know under these letters.
_LOCAL = {"tg": r"\operatorname{tg}", "ctg": r"\operatorname{ctg}", "arctg": r"\operatorname{arctg}", "arcctg": r"\operatorname{arcctg}", "sh": r"\operatorname{sh}", "ch": r"\operatorname{ch}"}
_BIG = {
    "∑": r"\sum", "∏": r"\prod", "∐": r"\coprod", "∫": r"\int", "∬": r"\iint", "∭": r"\iiint", "∮": r"\oint", "⋃": r"\bigcup", "⋂": r"\bigcap",
    "⋁": r"\bigvee", "⋀": r"\bigwedge",
}  # fmt: skip
_ACCENTS = {
    "\u0302": "hat", "\u0303": "tilde", "\u0304": "bar", "\u0305": "overline", "\u0307": "dot", "\u0308": "ddot", "\u20d7": "vec", "\u20d6": "overleftarrow",
    "^": "hat", "~": "tilde", "¯": "bar", "→": "vec",
}  # fmt: skip
_FENCES = {"{": r"\{", "}": r"\}", "⟨": r"\langle", "⟩": r"\rangle", "‖": r"\|", "⌊": r"\lfloor", "⌋": r"\rfloor", "⌈": r"\lceil", "⌉": r"\rceil", "": "."}
_ESCAPED = {**{c: "\\" + c for c in "%#&_{}$"}, "\\": r"\backslash ", "~": r"\sim ", "^": r"\hat{} ", **dict.fromkeys("∙⋅·", r"\cdot ")}


def to_latex(math: Any) -> str:
    """The LaTeX of an `oMath` element; empty when it holds nothing."""
    return re.sub(r" {2,}", " ", _all(math, 0)).strip()


def _all(node: Any, depth: int) -> str:
    if node is None or depth > MAX_DEPTH:
        return ""
    return "".join(_one(child, depth + 1) for child in node.iterchildren() if isinstance(child.tag, str))


def _one(node: Any, depth: int) -> str:
    name = node.tag.removeprefix(M)
    if name == node.tag:  # formatting and revisions of the text around it
        return ""

    def part(tag: str) -> str:
        return _all(node.find(M + tag), depth).strip()

    def option(tag: str, usual: str = "") -> str:
        found = node.find(f"{M}{name}Pr/{M}{tag}")
        return usual if found is None else found.get(M + "val", "")

    def hidden(tag: str) -> bool:
        return node.find(f"{M}{name}Pr/{M}{tag}") is not None and option(tag, "1") not in ("0", "off", "false")

    match name:
        case "r":
            return _run(node)
        case "f":
            return f"{part('num')}/{part('den')}" if option("type") == "lin" else rf"\frac{{{part('num')}}}{{{part('den')}}}"
        case "sSup":
            return f"{_base(part('e'))}^{{{part('sup')}}}"
        case "sSub":
            return f"{_base(part('e'))}_{{{part('sub')}}}"
        case "sSubSup":
            return f"{_base(part('e'))}_{{{part('sub')}}}^{{{part('sup')}}}"
        case "sPre":
            return f"{{}}_{{{part('sub')}}}^{{{part('sup')}}}{_base(part('e'))}"
        case "rad":
            degree = "" if hidden("degHide") else part("deg")
            return rf"\sqrt[{degree}]{{{part('e')}}}" if degree else rf"\sqrt{{{part('e')}}}"
        case "nary":
            sign = _BIG.get(option("chr", "∫"), r"\int")
            sub, sup = "" if hidden("subHide") else part("sub"), "" if hidden("supHide") else part("sup")
            return sign + (f"_{{{sub}}}" if sub else "") + (f"^{{{sup}}}" if sup else "") + f" {part('e')} "
        case "d":
            left, right = (_FENCES.get(c, c) for c in (option("begChr", "("), option("endChr", ")")))
            inner = f" {option('sepChr', '|')} ".join(_all(e, depth).strip() for e in node.iterchildren(M + "e"))
            return rf"\left{left} {inner} \right{right}"
        case "func":
            return f"{_name(part('fName'))} {part('e')}"
        case "limLow":
            return f"{_name(part('e'))}_{{{part('lim')}}}"
        case "limUpp":
            return rf"\overset{{{part('lim')}}}{{{part('e')}}}"
        case "acc":
            return rf"\{_ACCENTS.get(option('chr', chr(0x302)), 'hat')}{{{part('e')}}}"
        case "bar":
            return rf"\{'underline' if option('pos', 'bot') == 'bot' else 'overline'}{{{part('e')}}}"
        case "groupChr":
            return rf"\{'overbrace' if option('pos', 'bot') == 'top' else 'underbrace'}{{{part('e')}}}"
        case "m":
            rows = [" & ".join(_all(e, depth).strip() for e in row.iterchildren(M + "e")) for row in node.iterchildren(M + "mr")]
            return rf"\begin{{matrix}} {r' \\ '.join(rows)} \end{{matrix}}"
        case "eqArr":
            # Here an ampersand is not a character but the place where the lines stand under each other.
            lines = [
                "".join(_run(c, aligned=True) if c.tag == M + "r" else _one(c, depth + 1) for c in e.iterchildren() if isinstance(c.tag, str)).strip()
                for e in node.iterchildren(M + "e")
            ]
            return rf"\begin{{aligned}} {r' \\ '.join(lines)} \end{{aligned}}"
        case _:
            return "" if name.endswith("Pr") else _all(node, depth)


def _run(node: Any, aligned: bool = False) -> str:
    text = "".join(t.text or "" for t in node.iterchildren(M + "t"))
    plain = node.find(f"{M}rPr/{M}nor") is not None
    return " & ".join(_letters(x, plain) for x in text.split("&")) if aligned else _letters(text, plain)


def _letters(text: str, plain: bool) -> str:
    # Letters from the block of mathematical alphabets are ordinary letters in a style that LaTeX applies by itself.
    text = "".join(unicodedata.normalize("NFKC", c) if 0x1D400 <= ord(c) <= 0x1D7FF else c for c in text)
    if text.strip() in _FUNCTIONS or text.strip() in _LOCAL:
        return _name(text.strip()) + " "
    escaped = "".join(_ESCAPED.get(c, c) for c in text)
    return rf"\text{{{escaped}}}" if plain and re.search(r"[^\W\d_]{2}", text) else escaped


def _name(value: str) -> str:
    bare = value.strip()
    if bare in _FUNCTIONS:
        return "\\" + bare
    return _LOCAL.get(bare, value)


def _base(value: str) -> str:
    """What an index is attached to: more than one letter needs braces of its own."""
    return value if len(value) == 1 or re.fullmatch(r"\\[a-z]+(?:\{[^{}]*\})?", value) else f"{{{value}}}"
