"""Prompts and parsers for model readouts on masked-update probes. Built from vh.masked.method_input fields only.

stays_prompt     : the UDS "stays true" (v2content) wording on the same sentence
readout_sentence : the statement as a sentence with one bracketed predicate, for the act-wording duration prompt
readtime_prompt  : statement + add date + question date, no history; asks whether it still holds
kind_prompt      : asks which record type a statement is (kind inferred from text)
"""
import re

from . import buckets

KIND_WORDS = {"expense": "food_expenses", "steps": "step_tracker", "todo": "todo_list", "calendar": "calendar_event",
              "document": "document", "preference": "preference", "goal": "goal"}
CHOICES = "Choose exactly one of: " + ", ".join(buckets.NAMES) + ".\nAnswer with that single word only."
ACT = ("Read the sentence and focus on the situation described by the word in [brackets].\n\n"
       "Sentence: {marked}\n\n"
       "How long does this action, event or state itself last? If it is an act of saying, "
       "thinking or feeling, time the act itself, not what it is about. " + CHOICES)


# The "stays true" wording, word for word as run on the UDS stream (scripts/make_prompts_v2.py, variant v2content).
CONTENT = ("Read the sentence and focus on the word in [brackets].\n\n"
           "Sentence: {marked}\n\n"
           "Suppose this sentence is stored as a fact about the world. Counting from when it was "
           "written, how long does what the bracketed word describes stay true? " + CHOICES)


def readout_sentence(inp):
    kind, t = inp["kind"], inp["statement"]
    if kind == "preference":
        return re.sub(r"^The user (likes|dislikes) ", lambda m: f"The user [{m.group(1)}] ", t, count=1)
    if kind == "food_expenses":
        return t.replace(" spent ", " [spent] ", 1)
    if kind == "step_tracker":
        return t.replace(" walked ", " [walked] ", 1)
    if kind == "todo_list":
        a, b = t.split("to-do: ", 1)
        w = b.split(" ", 1)
        return a + "to-do: [" + w[0] + "]" + (" " + w[1] if len(w) > 1 else "")
    if kind == "calendar_event":
        return t.replace("The user's calendar has ", "The user [scheduled] ", 1)
    if kind == "document":
        return t.replace("The user's draft ", "The user [drafted] ", 1)
    if kind == "goal":
        m = re.match(r"The user's (.*) goal is (.*)\.$", t)
        return f"The user [set] a {m.group(1)} goal of {m.group(2)}." if m else t
    return t


def readout_prompt(inp):
    return ACT.format(marked=readout_sentence(inp))


def stays_prompt(inp):
    """The v2content prompt on the same bracketed sentence as the act wording."""
    return CONTENT.format(marked=readout_sentence(inp))


def readtime_prompt(inp):
    return (f"Today is {inp['q_date']}. On {inp['add_date']} a user told an assistant: \"{inp['statement']}\"\n\n"
            "Using only this statement and the two dates, is it still true today? Answer yes or no only.")


def kind_prompt(inp):
    return (f"Statement: {inp['statement']}\n\nWhich type of record is this statement about? "
            "Choose exactly one of: " + ", ".join(KIND_WORDS) + ".\nAnswer with that single word only.")


def parse_yesno(text):
    t = (text or "").strip().lower()
    if t.startswith("yes"):
        return True
    if t.startswith("no"):
        return False
    return None


def parse_kind(text):
    t = re.sub(r"[^a-z]", "", (text or "").strip().lower())
    for w, k in KIND_WORDS.items():
        if t.startswith(w[:4]):
            return k
    return None
