"""Structure-aware chunking.

Strategy: per page, split into paragraphs, track the current section heading, split paragraphs into sentences, then
greedily pack sentences up to a target token budget. A chunk never crosses a page boundary (so page citations are exact).
Consecutive chunks on the same page overlap by up to `overlap` tokens of trailing sentences to preserve context."""
from __future__ import annotations

from dataclasses import dataclass

from .extraction import Page, is_heading
from .textutil import estimate_tokens, split_sentences


@dataclass
class ChunkDraft:
    index: int
    page: int
    section: str | None
    text: str
    tokens: int


def _units(page_text: str, current_section: str | None):
    """Yield (section, sentence) pairs, updating section on headings."""
    section = current_section
    for para in page_text.split("\n\n"):
        para = para.strip()
        if not para:
            continue
        lines = para.split("\n")
        body: list[str] = []
        for ln in lines:
            if is_heading(ln):
                for s in split_sentences("\n".join(body)):
                    yield section, s
                body = []
                section = ln.lstrip("# ").strip()[:300]
            else:
                body.append(ln)
        for s in split_sentences("\n".join(body)):
            yield section, s


def _hard_split(sentence: str, max_tokens: int) -> list[str]:
    words, out, cur = sentence.split(), [], []
    for w in words:
        cur.append(w)
        if estimate_tokens(" ".join(cur)) >= max_tokens:
            out.append(" ".join(cur))
            cur = []
    if cur:
        out.append(" ".join(cur))
    return out


def chunk_pages(pages: list[Page], *, target: int = 220, max_tokens: int = 320, overlap: int = 40,
                min_tokens: int = 30) -> list[ChunkDraft]:
    chunks: list[ChunkDraft] = []
    section: str | None = None
    for page in pages:
        sentences: list[tuple[str | None, str]] = []
        for sec, sent in _units(page.text, section):
            section = sec
            if estimate_tokens(sent) > max_tokens:
                sentences.extend((sec, part) for part in _hard_split(sent, max_tokens))
            else:
                sentences.append((sec, sent))
        cur: list[tuple[str | None, str]] = []
        cur_tokens = 0
        first_on_page = len(chunks)

        def emit(items: list[tuple[str | None, str]], page_no: int = page.number):
            text = " ".join(s for _, s in items).strip()
            if text:
                chunks.append(ChunkDraft(len(chunks), page_no, items[0][0], text, estimate_tokens(text)))

        for sec, sent in sentences:
            t = estimate_tokens(sent)
            if cur and sec != cur[-1][0] and cur_tokens >= min_tokens:  # new section: never mix two sections in a chunk
                emit(cur)
                cur, cur_tokens = [], 0
            if cur and (cur_tokens + t > max_tokens or (cur_tokens >= target and cur_tokens + t > target)):
                emit(cur)
                carry: list[tuple[str | None, str]] = []
                carried = 0
                for item in reversed(cur):
                    it = estimate_tokens(item[1])
                    if carried + it > overlap:
                        break
                    carry.insert(0, item)
                    carried += it
                cur, cur_tokens = carry, carried
            cur.append((sec, sent))
            cur_tokens += t
        # emit the remainder unless it is only overlap carried from the previous chunk
        if cur and (len(chunks) == first_on_page or "".join(s for _, s in cur) not in chunks[-1].text):
            tail_text = " ".join(s for _, s in cur)
            if estimate_tokens(tail_text) < min_tokens and len(chunks) > first_on_page and \
                    chunks[-1].tokens + estimate_tokens(tail_text) <= int(max_tokens * 1.25):
                last = chunks[-1]
                new_part = [s for _, s in cur if s not in last.text]
                if new_part:
                    last.text = (last.text + " " + " ".join(new_part)).strip()
                    last.tokens = estimate_tokens(last.text)
            else:
                emit(cur)
    for i, c in enumerate(chunks):
        c.index = i
    return chunks
