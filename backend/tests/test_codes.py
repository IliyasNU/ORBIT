"""The server answers with codes and the interface puts them into words: none of them may stay without a translation."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SOURCES = [p.read_text() for p in (ROOT / "backend/orbit").rglob("*.py")]
RAISED = re.compile(r'(?:OrbitError|Conflict|ProviderError|Forbidden)\(\s*"([a-z_]+)"|^\s*code = "([a-z_]+)"|^[A-Z_]+ = "(ai_[a-z_]+)"', re.M)


def words(language: str, name: str, block: str) -> set[str]:
    text = (ROOT / f"frontend/src/i18n/{language}/{name}.ts").read_text()
    start = text.index(f"{block}: {{")
    indent = re.search(r"[ ]*$", text[:start]).group()  # type: ignore[union-attr]
    return set(re.findall(r"\b([a-z_0-9]+): [`'(]", text[start : text.index(f"\n{indent}}}", start)]))


@pytest.mark.parametrize("language", ["ru", "en"])
def test_every_error_code_is_translated(language):
    raised = {next(filter(None, m)) for source in SOURCES for m in RAISED.findall(source)}
    assert len(raised) > 60
    assert sorted(raised - words(language, "common", "errors")) == []


@pytest.mark.parametrize("language", ["ru", "en"])
def test_every_import_warning_is_translated(language):
    folder = ROOT / "backend/orbit/modules/imports"
    codes = {c for p in folder.glob("*.py") for c in re.findall(r'code="([a-z_0-9]+)"|"(weights_not_100)"', p.read_text()) for c in c if c}
    assert len(codes) > 8
    assert sorted(codes - words(language, "imports", "warnings")) == []
