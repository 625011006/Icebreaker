"""Draft an outreach email about the paper that matched a student's interest.

    from backend.draft.email_draft import draft_email
    draft_email(match, "dark matter")  # match comes from backend.match.engine
    all_drafts(match, "dark matter")  # the same facts in every format

Nothing here calls an AI or the network, so a draft costs nothing. The wording comes
from the formats in formats.txt. Every claim about the paper is copied
from its abstract. When no sentence is safe to copy, the draft says less instead
of guessing. Nothing is sent: the student edits the draft and sends it themselves.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

from backend.draft.formats import FORMATS
from backend.match.engine import Match, Meanings, mentioned, words
from backend.match.profile import build_documents, paper_text

MIN_SENTENCE, MAX_SENTENCE = 50, 320

# "We find that X", "Here, we show that X", "In this paper we prove that X".
FINDING = re.compile(
    r"^(?:(?:here|in this (?:paper|work|study|article|letter)|in particular|"
    r"specifically|furthermore|moreover|additionally|finally|overall),? )?"
    r"we (?:also |further |then )?"
    r"(find|found|show|showed|prove|proved|demonstrate|demonstrated|discover|"
    r"discovered|report|reported|conclude|concluded|observe|observed) that (.+)$",
    re.IGNORECASE)
# Sentences that say what the authors did, for abstracts with no such finding.
CONTRIBUTION = re.compile(
    r"\bwe (?!(?:still|lack|do|did|can|cannot|could|may|might|must|need|know|have|"
    r"live|are|were|will|would|should)\b)\w+", re.IGNORECASE)
# The same without a "we": "Our results suggest X", "This paper surveys X".
RESULT = re.compile(
    r"\b(?:our (?:\w+ )?(?:results?|findings?|analysis|model|approach|method|work|study)|"
    r"(?:this|the present) (?:paper|work|study|article|review|chapter|project|guide)|"
    r"(?:results|findings|simulations|experiments|observations) "
    r"(?:show|suggest|indicate|reveal|demonstrate))\b", re.IGNORECASE)
# Sentences that name something nobody has worked out yet.
OPEN_PROBLEM = re.compile(
    r"\b(?:we (?:still )?(?:lack|do not (?:yet )?understand)|"
    r"(?:remains?|is still|are still) (?:\w+ )?(?:unclear|unknown|open|elusive|"
    r"uncertain|debated|unresolved|a challenge)|(?:poorly|not (?:well|fully)) understood)\b",
    re.IGNORECASE)
NEXT_QUESTION = "What do you see as the biggest open question that follows from this work?"
# Each format always uses the same wording from these lists. The first is the classic.
NEXT_QUESTIONS = (
    NEXT_QUESTION,
    "What would you want to find out next?",
    "Which part of this turned out to be the hardest?",
    "Has anything you've learned since then changed the picture?",
    "What would it take to go one step further?",
)
FINDINGS = (
    "In it, {who} {verb} that {claim}",
    "According to the abstract, {who} {verb} that {claim}",
    "The part of the abstract I noticed first is that {who} {verb} that {claim}",
    "The abstract says that {who} {verb} that {claim}",
)
QUOTES = (
    "One line in the abstract stood out to me: \"{line}\"",
    "The abstract puts it this way: \"{line}\"",
    "This is the line in the abstract that made me curious: \"{line}\"",
    "I'd like to understand this line from the abstract better: \"{line}\"",
)
PROBLEMS = (
    "The abstract points to an open problem: \"{line}\"",
    "The abstract names something that isn't settled yet: \"{line}\"",
    "What caught my attention is a gap the abstract mentions: \"{line}\"",
)
PROBLEM_QUESTION = "How close is the field to answering that now?"
LEAD_IN = re.compile(
    r"^(?:i(?:'m|’m| am) interested in|i (?:want|would like|hope) to "
    r"(?:work on|study|research|learn about|do research (?:in|on)))\s+", re.IGNORECASE)

# An interest typed as a question or sentence: "how do cells divide".
SPOKEN = re.compile(r"(?:how|why|what|when|where|which|who|do|does|is|are|can|i|i'm|i’m)\b",
                    re.IGNORECASE)

# The blanks this module leaves for the student. Listed by their first word, because
# paper titles have brackets too, such as "[2+2] cycloaddition". The website looks for
# the same words, in frontend/src/components/draft-editor.tsx.
BLANK = re.compile(r"\[(?:your|year|major|relevant|skills|Add)\b[^\]]*\]")


@dataclass
class Draft:
    to: str
    subject: str
    body: str
    paper: dict | None  # the paper the draft is about
    warning: str = ""   # for the student, not part of the email
    format: str = ""    # the name of its format

    @property
    def blanks(self) -> list[str]:
        """The [brackets] the student has to fill in, each one once, in order."""
        return list(dict.fromkeys(BLANK.findall(self.body)))


def clean(text: str | None) -> str:
    """Plain text without HTML tags or odd spacing."""
    text = re.sub(r"</?[a-zA-Z][^<>]*>", "", html.unescape(text or ""))
    return " ".join(text.split())


def sentences(abstract: str | None) -> list[str]:
    """Whole sentences that read well in an email.

    Stored abstracts are cut at 900 characters, so the last piece is dropped
    unless it ends properly. Sentences with formula code are dropped too.
    """
    # A single capital before the dot is an initial ("J. Smith"), not an ending.
    parts = re.split(r"(?:(?<=[a-z0-9)%][.!?])|(?<=[A-Za-z][A-Z][.!?]))\s+(?=[A-Z])",
                     re.sub(r"^abstract[:.]?\s+", "", clean(abstract), flags=re.I))
    return [p for p in parts
            if p.endswith((".", "!", "?")) and MIN_SENTENCE <= len(p) <= MAX_SENTENCE
            and not re.search(r"[\\${}^_]", p)
            # "We show that this helps" makes no sense without the line before.
            and not re.search(r"\bthat (?:this|these|it|they|such)\b", p)]


def paper_detail(paper: dict, meanings: Meanings, wording: int = 0) -> tuple[str, str]:
    """(sentence about the paper, question to ask), or ("", ...) if unsure.

    `wording` picks how the sentence is introduced, not what it says.

    Prefers what the paper found, then what it did, then a problem it names.
    Within each kind, the sentence sharing most words with the interest wins.
    """
    options = sentences(paper.get("abstract"))
    question = NEXT_QUESTIONS[wording % len(NEXT_QUESTIONS)]

    def best(kind: re.Pattern) -> str:
        return max((s for s in options if kind.search(s)), default="",
                   key=lambda s: len(mentioned(meanings, s)))

    finding = best(FINDING)
    if finding:
        verb, claim = FINDING.match(finding).groups()
        # A claim that says "we" or "our" again reads oddly when retold.
        if not re.search(r"\b(?:we|our|us)\b", claim, re.IGNORECASE):
            who = "you" if paper.get("author_count") == 1 else "you and your coauthors"
            return FINDINGS[wording % len(FINDINGS)].format(
                who=who, verb=verb.lower(), claim=claim), question
    line = finding or best(CONTRIBUTION) or best(RESULT)
    if line:
        return QUOTES[wording % len(QUOTES)].format(line=line), question
    problem = best(OPEN_PROBLEM)
    if problem:
        return PROBLEMS[wording % len(PROBLEMS)].format(line=problem), PROBLEM_QUESTION
    return "", question


def suggested_question(prof: dict, paper: dict) -> str:
    """The AI-written question, only if it was written about this same paper."""
    summary = prof.get("summary") or {}
    if summary.get("groundable") and summary.get("_source_paper") == paper.get("title"):
        return clean(summary.get("suggested_question"))
    return ""


def loose_match_warning(paper: dict, meanings: Meanings) -> str:
    """Warn when the paper shares under half of the student's words."""
    shared = mentioned(meanings, paper_text(paper))
    if len(shared) * 2 >= len(meanings):
        return ""
    return (f"Loose match: of your words, this paper only mentions "
            f"{', '.join(shared)}. Check that it fits before you write.")


def pick_paper(papers: list[dict], meanings: Meanings) -> dict | None:
    """The paper that mentions the most of the student's words, or None if none does.

    Chosen from the papers the matcher ranked (its best five), but not by its
    score: a paper can top that by repeating one word, as Rignot's snow-energy
    paper did for "how fast are the ice sheets melting" over his Greenland Ice
    Stream speed-up paper. Counting distinct words favours the paper about more
    of the interest. Ties keep the matcher's order, so its score decides them.
    """
    papers = [p for p in papers if mentioned(meanings, paper_text(p))]
    return max(papers, default=None,
               key=lambda p: len(mentioned(meanings, paper_text(p))))


def short_topic(topic: str) -> str:
    """The interest for a subject line, or "your field" when it wouldn't read well."""
    if not topic or len(topic) > 50 or SPOKEN.match(topic):
        return "your field"
    return topic


def _write(match: Match, interest: str, numbers: list[int]) -> list[Draft]:
    """One draft for each format number. They share the paper and the facts."""
    prof = match.professor
    # Every paper is scored with the department's name, so "cells" finds all of Cell
    # Biology's. The best five can then be ones that never mention it.
    paper = (pick_paper(match.matched_papers, match.meanings)
             or pick_paper([p for _, p in build_documents(prof) if p], match.meanings))
    # For a list, write about the one topic this professor fits, not all of them.
    topic = LEAD_IN.sub("", (match.topic or interest).strip()).rstrip(".!? ")
    slots = {"last": prof.get("last_name") or match.name.split()[-1],
             # In quotes, "I'm interested in how do cells divide" reads well enough.
             "topic": (f'"{topic}"' if SPOKEN.match(topic) else topic)
             or "[your research interest]",
             "short_topic": short_topic(topic)}

    if paper:
        title = clean(paper.get("title")).rstrip(".")
        year = f" ({paper['year']})" if paper.get("year") else ""
        yours = "your paper" if paper.get("led_by_professor") else "your co-authored paper"
        slots |= {"title": title, "paper": f"{yours} \"{title}\"{year}"}
        warning = loose_match_warning(paper, match.meanings)
        if re.search(r"[\\$]", title):
            warning = (warning + " The title contains formula code. Copy the title "
                       "from the paper's own page.").strip()
    else:
        has_papers = any(paper for _, paper in build_documents(prof))
        if not has_papers:
            warning = ("We have no confirmed papers for this professor. Look at their "
                       "website before you write.")
        elif words(interest):
            warning = ("None of this professor's papers mention your words. Look at "
                       "their website before you write.")
        else:
            warning = ("This draft isn't about a paper yet. Say what you want to "
                       "research first, and it will use a paper that matches.")

    drafts = []
    for number in numbers:
        style = FORMATS[number]
        if paper:
            detail, question = paper_detail(paper, match.meanings, number)
            # "How close is the field to answering that?" needs the problem before it.
            if question == PROBLEM_QUESTION and "{detail}" not in "".join(style.lines):
                question = NEXT_QUESTIONS[number % len(NEXT_QUESTIONS)]
            slots |= {
                "detail": detail or
                "[Add one sentence about what caught your eye in the paper.]",
                "question": suggested_question(prof, paper) or question}
        subject, body = style.fill(slots, about_paper=bool(paper))
        drafts.append(Draft(match.email, subject, body, paper, warning, style.name))
    return drafts


def draft_email(match: Match, interest: str, number: int = 0) -> Draft:
    """The draft in one format. Number 0 is the classic one."""
    return _write(match, interest, [number])[0]


def all_drafts(match: Match, interest: str) -> list[Draft]:
    """One draft in each format, in the order of formats.txt."""
    return _write(match, interest, list(range(len(FORMATS))))
