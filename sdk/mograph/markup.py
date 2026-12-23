"""Script emphasis markup. Kept free of cairo so alignment works on a bare Python."""


def parse_markup(text: str):
    """'**شما** انسان‌ها' → ('شما انسان‌ها', {0}). Emphasis is per space-separated word."""
    words = text.split()
    clean, emph = [], set()
    open_ = False
    for i, w in enumerate(words):
        starts = w.startswith("**")
        ends = w.endswith("**") and (len(w) > 2 or not starts)
        if starts:
            open_ = True
        if open_:
            emph.add(i)
        if ends:
            open_ = False
        clean.append(w.replace("**", ""))
    return " ".join(clean), emph
