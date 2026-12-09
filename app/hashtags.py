import re

MAX_TAG_LENGTH = 64
TAG_RE = re.compile(r'(?<!\w)#(\w+)')


def iter_tags(text):
    """Yield (match, name) for each valid tag occurrence, in order.

    `name` is lower-cased; `match.span()` covers the `#` and the tag.
    Matches longer than MAX_TAG_LENGTH are skipped. Not de-duplicated.
    """
    for m in TAG_RE.finditer(text):
        name = m.group(1)
        if len(name) <= MAX_TAG_LENGTH:
            yield m, name.lower()


def parse_tags(text):
    """Return lower-cased tag names, de-duplicated in first-seen order."""
    return list(dict.fromkeys(name for _, name in iter_tags(text)))
