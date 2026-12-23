from typing import Literal, get_args

# Named hues; the actual light/dark values live in the frontend theme.
# The order is chosen so that neighbours stay distinguishable with colour vision deficiencies in both themes.
Color = Literal["blue", "orange", "teal", "amber", "pink", "green", "violet", "red", "cyan", "slate"]
PALETTE: tuple[str, ...] = get_args(Color)


def pick_color(used: list[str]) -> str:
    """Next colour that is used least, in palette order, so neighbours stay distinguishable."""
    options = PALETTE[:-1]
    return min(options, key=lambda c: (used.count(c), options.index(c)))
