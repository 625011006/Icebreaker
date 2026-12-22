"""Draft an outreach email about the paper that matched a student's interest.

    from backend.draft.email_draft import draft_email
    draft_email(match, "dark matter")  # match comes from backend.match.engine

Nothing here calls an AI or the network. Every claim about the paper is copied
from its abstract. When no sentence is safe to copy, the draft says less instead
of guessing. Nothing is sent: the student edits the draft and sends it themselves.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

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
PROBLEM_QUESTION = "How close is the field to answering that now?"
LEAD_IN = re.compile(
    r"^(?:i(?:'m|’m| am) interested in|i (?:want|would like|hope) to "
    r"(?:work on|study|research|learn about|do research (?:in|on)))\s+", re.IGNORECASE)

# The blanks this module leaves for the student. Listed by their first word, because
# paper titles have brackets too, such as "[2+2] cycloaddition".
BLANK = re.compile(r"\[(?:your|year|major|relevant|skills|Add)\b[^\]]*\]")


@dataclass
class Draft:
    to: str
    subject: str
    body: str
    paper: dict | None  # the paper the draft is about
    warning: str = ""   # for the student, not part of the email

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


def paper_detail(paper: dict, meanings: Meanings) -> tuple[str, str]:
    """(sentence about the paper, question to ask), or ("", ...) if unsure.

    Prefers what the paper found, then what it did, then a problem it names.
    Within each kind, the sentence sharing most words with the interest wins.
    """
    options = sentences(paper.get("abstract"))

    def best(kind: re.Pattern) -> str:
        return max((s for s in options if kind.search(s)), default="",
                   key=lambda s: len(mentioned(meanings, s)))

    finding = best(FINDING)
    if finding:
        verb, claim = FINDING.match(finding).groups()
        # A claim that says "we" or "our" again reads oddly when retold.
        if not re.search(r"\b(?:we|our|us)\b", claim, re.IGNORECASE):
            who = "you" if paper.get("author_count") == 1 else "you and your coauthors"
            return f"In it, {who} {verb.lower()} that {claim}", NEXT_QUESTION
    line = finding or best(CONTRIBUTION) or best(RESULT)
    if line:
        return f"One line in the abstract stood out to me: \"{line}\"", NEXT_QUESTION
    problem = best(OPEN_PROBLEM)
    if problem:
        return f"The abstract points to an open problem: \"{problem}\"", PROBLEM_QUESTION
    return "", NEXT_QUESTION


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


def draft_email(match: Match, interest: str) -> Draft:
    prof = match.professor
    # Every paper is scored with the department's name, so "cells" finds all of Cell
    # Biology's. The best five can then be ones that never mention it.
    paper = (pick_paper(match.matched_papers, match.meanings)
             or pick_paper([p for _, p in build_documents(prof) if p], match.meanings))
    topic = LEAD_IN.sub("", interest.strip()).rstrip(".!? ") or "[your research interest]"
    last = prof.get("last_name") or match.name.split()[-1]
    intro = "My name is [your name], and I'm a [year] [major] major at UCI. "

    if paper:
        title = clean(paper.get("title")).rstrip(".")
        year = f" ({paper['year']})" if paper.get("year") else ""
        yours = "your paper" if paper.get("led_by_professor") else "a paper you co-wrote,"
        subject = f"Question about \"{title}\""
        detail, question = paper_detail(paper, match.meanings)
        question = suggested_question(prof, paper) or question
        about = (f"{intro}I'm interested in {topic}, and while looking for "
                 f"related UCI research I found {yours} \"{title}\"{year}.\n\n"
                 + (f"{detail} " if detail else
                    "[Add one sentence about what caught your eye in the paper.] ")
                 + question)
        warning = loose_match_warning(paper, match.meanings)
        if re.search(r"[\\$]", title):
            warning = (warning + " The title contains formula code. Copy the title "
                       "from the paper's own page.").strip()
    else:
        subject = "Undergraduate interested in your research"
        about = (f"{intro}I'm interested in {topic}, and I'm looking for UCI "
                 f"faculty who work on it.\n\n"
                 "[Add one sentence about something specific on their website.]")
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

    body = (f"Dear Professor {last},\n\n{about}\n\n"
            "I've taken [relevant courses] and have experience with [skills]. "
            "Would you be open to a short meeting about whether I could help with "
            "your group's work? I'm happy to start with reading or small tasks.\n\n"
            "Thank you for your time,\n[your name]")
    return Draft(match.email, subject, body, paper, warning)
