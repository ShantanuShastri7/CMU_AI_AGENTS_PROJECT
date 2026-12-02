"""Prompt for the LLM lifetime predictor and the parser for its answer.

The question mirrors what UDS-Time annotators were asked: how long the situation named
by one word in the sentence lasts, on the same 11 buckets. The model sees no labels.
"""
import re

from . import buckets

VERSION = "v1"

TEMPLATE = (
    "Read the sentence and focus on the situation described by the word in [brackets].\n\n"
    "Sentence: {marked}\n\n"
    "How long does this situation last? Choose exactly one of: "
    + ", ".join(buckets.NAMES) + ".\n"
    "Answer with that single word only."
)


def mark(item):
    toks = item["sentence"].split(" ")
    k = item["token_index"] - 1
    toks[k] = "[" + toks[k] + "]"
    return " ".join(toks)


def render(item):
    return TEMPLATE.format(marked=mark(item))


_PAT = re.compile(r"\b(" + "|".join(buckets.NAMES) + r")\b", re.I)


def parse(text):
    """Bucket index of the first bucket word in the reply, or None if there is none."""
    m = _PAT.search(text or "")
    return buckets.INDEX[m.group(1).lower()] if m else None
