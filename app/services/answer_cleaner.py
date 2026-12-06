"""Remove citations and links from a streamed answer.

The model writes markers such as ``[1]``, ``[1-2]``, and ``[web:1]`` into the
text, and sometimes a URL. The overlay shows the words only, so neither is
forwarded.
"""

import re

# [1], [1, 2], [1-2], [web:1]. A following "(" is a markdown link.
_CITE_BODY = r"(?:\d{1,3}(?:\s*[,–-]\s*\d{1,3})*|[a-z][a-z0-9_-]{0,20}:\d{1,3})"
_CITATION_RE = re.compile(
    rf"(?:\[{_CITE_BODY}\](?!\()|【{_CITE_BODY}】)",
    re.IGNORECASE,
)
_IMAGE_RE = re.compile(r"!\[[^\]]*\]\(https?://[^)\s]+\)")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(https?://[^)\s]+\)")
_URL_RE = re.compile(r"https?://[^\s)>\]]+")
_EMPTY_PARENS_RE = re.compile(r"\(\s*\)")
_MULTI_SPACE_RE = re.compile(r"[^\S\n]{2,}")
_SPACE_BEFORE_PUNCT_RE = re.compile(r"[^\S\n]+([.,;:!?])")
_CITATION_LABEL_RE = re.compile(_CITE_BODY, re.IGNORECASE)
_URL_TRAILING_PUNCT = ".,;:!?"

# A suffix that may still become a citation, link, or URL.
# The scheme must start a token. Otherwise "health" is held back at the "h".
_HOLD_RE = re.compile(
    r"(?:"
    r"!\[[^\]\n]{0,120}(?:\](?:\([^)\n]{0,300})?)?"
    r"|\[[^\]\n]{0,120}(?:\](?:\([^)\n]{0,300})?)?"
    r"|【[^】\n]{0,120}】?"
    r"|https?://\S{0,300}"
    r"|(?:^|[\s(\[])https?:/{0,2}"
    r"|(?:^|[\s(\[])h(?:t(?:t(?:p(?:s)?)?)?)?"
    r")$"
)


class AnswerCleaner:
    """Strips citations and links without cutting a marker split across chunks."""

    def __init__(self) -> None:
        self._pending = ""
        self._emitted = False

    def push(self, text: str) -> str:
        if not text:
            return ""
        self._pending += text
        return self._drain(final=False)

    def finish(self) -> str:
        out = self._drain(final=True)
        return out

    def _drain(self, *, final: bool) -> str:
        self._pending = _strip_complete(self._pending, final=final)
        if final:
            out = self._pending.rstrip()
            self._pending = ""
        else:
            hold = _hold_suffix(self._pending)
            emit_end = len(self._pending) - hold
            # Keep a trailing space in the buffer so "fire " + "[1]."
            # becomes "fire." once the marker is removed.
            while emit_end > 0 and self._pending[emit_end - 1] in " \t":
                emit_end -= 1
                hold += 1
            out = self._pending[:emit_end]
            self._pending = self._pending[emit_end:]

        if not self._emitted:
            out = out.lstrip()
        if out:
            self._emitted = True
        return out


def _strip_complete(text: str, *, final: bool) -> str:
    text = _IMAGE_RE.sub("", text)
    text = _MD_LINK_RE.sub(_link_label, text)
    text = _strip_citations(text, final=final)
    text = _strip_urls(text, final=final)
    text = _EMPTY_PARENS_RE.sub("", text)
    text = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", text)
    return _MULTI_SPACE_RE.sub(" ", text)


def _link_label(match: re.Match[str]) -> str:
    label = match.group(1).strip()
    if _CITATION_LABEL_RE.fullmatch(label):
        return ""
    return label


def _strip_citations(text: str, *, final: bool) -> str:
    def repl(match: re.Match[str]) -> str:
        # The next chunk may be "(https://...)", which is a link, not a marker.
        if not final and match.end() == len(text):
            return match.group(0)
        return ""

    return _CITATION_RE.sub(repl, text)


def _strip_urls(text: str, *, final: bool) -> str:
    def repl(match: re.Match[str]) -> str:
        url = match.group(0).rstrip(_URL_TRAILING_PUNCT)
        trailing = match.group(0)[len(url) :]
        if not final and match.end() == len(text):
            return match.group(0)
        return trailing

    return _URL_RE.sub(repl, text)


def _hold_suffix(text: str) -> int:
    match = _HOLD_RE.search(text)
    if match is None:
        return 0
    return len(text) - match.start()
