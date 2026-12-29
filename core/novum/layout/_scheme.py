import re

COMMENT_OR_TEXT = r"""/\*.*?(?:\*/|\Z)|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'"""


def with_scheme(css: str, scheme: str | None) -> str:
    """The style with this color-scheme in a :root rule, or with none. The rest stays as it was written."""
    for start, end in reversed([span for rule in _root_rules(css) for span in _settings(css, *rule)]):
        css = css[:start] + css[end:]
    rules = _root_rules(css)
    if scheme and rules:
        at = rules[-1][0]
        return f"{css[:at]}{'\n ' if css[at:at + 1] == '\n' else ''} color-scheme: {scheme};{css[at:]}"
    if scheme:
        return f"{css.rstrip()}\n\n:root {{\n  color-scheme: {scheme};\n}}\n".lstrip()
    return re.sub(r"(^|\n)\s*:root\s*\{\s*\}\s*\Z", r"\1", css)      # a rule that was made only for this


def _plain(css: str) -> str:
    """Of the same length, without what is in comments and texts."""
    return re.sub(COMMENT_OR_TEXT, lambda m: " " * len(m[0]), css, flags=re.S)


def _root_rules(css: str) -> list[tuple[int, int]]:
    """Where the inside of each :root rule begins and ends. Those in another rule, such as @media, are not for everything."""
    plain, rules, depth, start, inside = _plain(css), [], 0, 0, 0
    for m in re.finditer(r"[{};]", plain):
        if m[0] == "{":
            if not depth:
                selector, inside = plain[start:m.start()].strip(), m.end()
            depth += 1
        elif m[0] == "}" and depth:
            depth -= 1
            if not depth and selector == ":root":
                rules.append((inside, m.start()))
        if not depth:
            start = m.end()
    return rules


def _settings(css: str, begin: int, end: int) -> list[tuple[int, int]]:
    """Where color-scheme is set in a rule, with the line if there is nothing else on it."""
    spans = []
    for m in re.finditer(r"(?<![\w-])color-scheme\s*:[^;}]*;?", _plain(css)[begin:end], re.I):
        first, last = begin + m.start(), begin + m.end()
        line, after = css.rfind("\n", 0, first) + 1, css.find("\n", last) + 1
        alone = after and not css[line:first].strip() and not css[last:after].strip()
        spans.append((line, after) if alone else (first - (css[first - 1] == " "), last))
    return spans
