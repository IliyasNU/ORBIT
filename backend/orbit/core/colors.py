from typing import Literal, get_args

# Named hues; the actual light/dark values live in the frontend theme.
Color = Literal["blue", "teal", "violet", "orange", "green", "pink", "amber", "red", "cyan", "slate"]
PALETTE: tuple[str, ...] = get_args(Color)


def pick_color(used: list[str]) -> str:
    """Next colour that is used least, in palette order, so neighbours stay distinguishable."""
    options = PALETTE[:-1]
    return min(options, key=lambda c: (used.count(c), options.index(c)))
