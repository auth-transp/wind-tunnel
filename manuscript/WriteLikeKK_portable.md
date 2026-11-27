# WriteLikeKK - portable style guide

A self-contained guide for drafting and revising technical prose in KK's style.
Part 1 gives the writing instructions, Part 2 records the evidence and its limits,
and Part 3 contains an optional Python checker. An assistant can use this file
directly. When the guide is packaged as a skill, keep these three parts together
or preserve their internal references.

## Part 1 - Instructions

### Purpose and use

Apply this guide when asked to write like KK or revise technical prose into his
voice. Preserve the scientific meaning, numerical values, units, uncertainty,
comparisons and scope of the supplied material.

The evidence comes from three coauthored papers and one research proposal supplied
by KK. These samples represent the technical prose he wants to use. Authorship,
editing, venue and document purpose all contribute to their wording, so use them
as writing references with room for genre and section differences.

### The quick pass

1. Make the relation between consecutive statements clear. Use a connective,
   a reference back, a repeated technical subject or an explicit comparison.
   A sequence should move through evidence, interpretation and consequence.
2. Aim for a sentence rhythm in the high twenties across sustained prose. Allow
   shorter statements and longer sentences where they serve the argument.
   Judge the distribution across a section.
3. Keep qualifications close to the quantity or claim they limit. Parentheses
   often carry technical scope, units, definitions and brief clarifications.
   A local phrase or clause can serve the same purpose.
4. Avoid em dashes. This is an editorial preference consistent with all four
   extracts reviewed.
5. Distinguish observations, interpretations and plans. State the tested domain
   of a result and choose a modal verb only where the evidence calls for one.
6. Use "this study" or "this work" as the default in papers, and "this project"
   or "this proposal" where appropriate. Match first person to the supplied
   document and venue.
7. Use passive constructions for procedures and measurements where the operation
   matters most. Give a model, equation, physical process or region an active
   role when explaining its effect. Results also use passive constructions.
8. Let each sentence advance its paragraph. Repeat a number when it supports a
   new comparison or explanation. Summaries and conclusions can recall the main
   findings for their own purpose.
9. Broaden the linking vocabulary deliberately. Choose a phrase for its logical
   relation and register, with the linking-word sheet as a resource.

### Cohesion and linking words

Cohesion has the highest priority in revision. Check what each sentence does with
the preceding one. Common relations are addition, contrast, cause, consequence,
condition, purpose and clarification. "This variability", "these results" and a
repeated model name can carry the relation without a transition adverb.

The phrase lists in Part 3 are the complete checker inventories. Their categories
are disjoint, and a longer phrase is counted once. The examples below explain
how to choose from them.

**Attested vocabulary.** The samples support "also", "however", "while",
"although", "on the other hand", "therefore", "thus", "overall", "finally",
"in particular", "specifically", "for example", "similarly", "then" and
"in order to". Less frequent attested options include "conversely", "even though",
"notwithstanding", "as long as", "with this in mind", "given that" and "so as to".
"All in all" occurs in the solar-simulator conclusion. Use "because" and causal
"since" where their meaning is clear, and distinguish temporal uses of "since".
"Herein" is a recurring reference to the present work, with occurrences in three
of the four extracts.

**Expansion from the supplied sheet.** Useful options include "likewise" for a
parallel case, "even so" for concession, "provided that" for a condition, "in view
of" for a stated basis and "correspondingly" for paired changes. The other
expansion entries remain available when their meaning fits. Use "henceforth" for
a change applying from this point forward. Phrases such as "not to mention" need
a register appropriate to the passage.

**Additional options.** "To this end" and "ultimately" can be used deliberately.
These two additions extend the supplied sheet. The checker includes them in its
expansion category.

Choose expansion phrases by context. Their reported share is descriptive and has
no required percentage. A paragraph can be coherent with no expansion phrase.

### Lexicon, claims and voice

Use technical verbs that identify the operation or result, including "measured",
"estimated", "predicted", "calculated", "selected", "observed" and "compared".
Recurring relational phrases include "based on", "compared to", "the former",
"the latter", "respectively" and "beyond the scope". Keep their referents clear
and retain the terminology required by the subject. Match spelling conventions
to the destination document, since the samples vary between "modeling" and
"modelling".

An observation states what was obtained under specified conditions. An
interpretation gives the proposed explanation and its evidential limit.
"Can", "could", "may", "appear" and "expected" are available for that distinction.
"Would", "suggest", "indicate", "seem", "might" and "likely" also occur in the
samples and merit review in context. Their frequency alone cannot determine
whether a particular claim needs them. "Assume" describes an assumption, and
"can" often expresses capability. Word matches for either are an approximate
inventory of modality.

In a proposal, "will" often describes planned work. Retain that future tense
where it states the intended method or deliverable. The greater use of first
person in the fugitive-PM paper supports flexibility by document, while the
paper's shared authorship limits attribution to one person's habits.

### Editorial preferences

Keep the earlier preference to avoid stock essay closings and vague promotional
language. The checker flags the editorial list in Part 3, including "in
conclusion", "it is worth noting", "delve", "leverage", "underscore", "pivotal"
and "robust". Review the purpose and precision of a flagged term. A technical
use such as a named statistical method needs its established terminology.

The samples contain "but not" and bare "rather". Review these constructions for
a clear comparison or degree of qualification. Their occurrence provides no
basis for an automatic ban. "Rather than" remains an available comparison.

### Punctuation

Use parentheses for compact, local technical detail, with punctuation serving
the sentence's meaning. Counts after citation filtering also include definitions,
equipment details and figure references, so they only approximate qualification.

Inline enumeration appears in the samples. Use it where the argument needs a
list. Colons and semicolons are available when appropriate to the destination
document. The audit found little support for prescribing semicolons especially
before "for example". Keep em dashes out of drafted prose.

### Result paragraphs

Select a structure for the evidence available. Common patterns include a
quantitative result followed by a comparison and explanation, or a model
assessment followed by a validation limit. State operating conditions and
uncertainty where they affect interpretation. Include an opposing case or an
enumeration when the evidence calls for it.

The following illustration retains the earlier guide's supplied figures. Its
scientific values belong to that example and were not established by the four
writing samples.

> Across four cubic equations and 123 fluids, the correction improved viscosity
> AARD in four of the sixteen equation-region cells, with gains confined to the
> liquid and far-supercritical regions evaluated. Specifically, SRK and YFR
> gained 0.36 and 0.17 percentage points (liquid), while PR and PTV gained 0.30
> and 0.20 percentage points (far-supercritical), respectively. On the other
> hand, every near-critical and vapour cell lost between 0.13 and 0.53
> percentage points, so no gain was observed in those regions over the tested
> conditions. This regional difference is consistent with the smaller
> contribution of residual viscosity in the vapour, where median eta^r/eta was
> 0.005 compared with 0.92 in the liquid. Furthermore, two of the gains were
> retained when the amplitude was refitted with whole fluid families held out,
> although the extent of transfer to other families remains to be established.

### Review before delivery

For a paragraph, read the links between sentences, the precision of its claims
and the role of each number. For sustained prose, also run the checker in Part 3
when Python is available.

```python
report = kk_check(draft_text)
report["band_flags"]            # provisional distribution prompts and em-dash flags
report["banned_terms"]          # matches to editorial preferences
report["avoid_hedges"]          # modal and evidential wording to review in context
report["expansion_share"]       # descriptive vocabulary measure
report["unlinked_runs"]         # adjacent sentence pairs for manual cohesion review
report["repeated_figures"]      # values repeated within a paragraph
```

The checker applies distribution prompts only when there are at least 500 words
and 20 sentences. This is a practical minimum chosen for review. Shorter passages
still receive descriptive metrics and local review prompts.

A flagged sentence pair may already connect through a shared technical subject.
An unflagged pair may still need a clearer relation. Read the pair before adding
a connective, and revise the relation itself when the reasoning needs work.
Likewise, inspect the role and units of a repeated number before editing it.

Use the checker as a review aid. Its regex matches cannot establish the quality
of an argument, the strength of evidence or authorship.

## Part 2 - Evidence and interpretation

### Sources and extraction

The four writing samples are

1. Abdellateif, Sarwar, Vagia and Kakosimos, *Chemical Engineering Journal* 452
   (2023) 139190, on a solar reactor for dry reforming.
2. Hassan, Kumar and Kakosimos, *Science of the Total Environment* 824 (2022)
   153799, on fugitive particulate matter and emission inventories.
3. Haseler, Ali and Kakosimos, *Solar Energy* 218 (2021) 445-454, on machine
   learning for a solar simulator.
4. QNRF NPRP-S research plan NPRP12S-0301-190191, version 4.

The linking vocabulary was also compared with the supplied two-page
smart-words.org sheet. The sheet provides a vocabulary KK wants to explore.

A PDF audit on 7 November 2026 extracted approximately 30,581 words of narrative.
It excluded journal abstracts, publication headers, captions, table contents,
displayed equations, references and the proposal's work-package tables.
Layout, font size and page regions were used to identify narrative prose, and
line-end hyphenation was joined for reading. Residual extraction and sentence
segmentation errors remain possible.

The previous edition reported 35,041 words and 1,171 sentences. Its cleaned
corpus and extraction procedure were unavailable for comparison. The proposal
contributes the largest discrepancy, with 8,577 words in the audit extraction
against 11,622 previously reported. Including selected work-package prose raised
the audit extract to about 9,200 words. The older pooled totals and lexical
counts therefore need their own reproducible corpus before being treated as
verified measurements.

### Descriptive measurements

These audit measurements were produced by the previous edition's checker.
That checker retained citations in word counts, counted 40-word sentences in its
"over 40" field, used a broad passive regex and subtracted likely citation
parentheses. These definitions explain the labels below. The revised checker
in Part 3 changes those methods, so its outputs require fresh calibration before
a direct comparison.

| Metric | CEJ 2023 | Hassan 2022 | Haseler 2021 | Proposal |
|---|---|---|---|---|
| Extracted words | 8,288 | 7,281 | 6,435 | 8,577 |
| Sentences | 300 | 228 | 249 | 320 |
| Mean sentence words | 27.6 | 31.9 | 25.8 | 26.8 |
| Median sentence words | 25 | 30 | 24 | 24 |
| Sentences under 15 words | 8.3% | 5.7% | 10.4% | 10.3% |
| Sentences of 40+ words | 16.0% | 19.3% | 8.0% | 12.2% |
| Passive regex matches per 100 sentences | 53.7 | 49.6 | 43.4 | 49.1 |
| Noncitation parentheses per 1,000 words | 21.8 | 24.0 | 20.7 | 15.5 |
| Em dashes | 0 | 0 | 0 | 0 |

Procedure and discussion differ. Using the same original regex, methods yielded
about 63, 65 and 53 passive matches per 100 sentences in the three papers,
respectively. Results and discussion yielded about 52, 46 and 32. These cues
support choosing voice by function. Their rates can exceed the whole-document
range in a section.

Parentheses consistently carry local technical detail. They also include
abbreviations, figures and equipment, so a count alone does not distinguish
qualifying scope from other parenthetical material. Semicolon counts also depend
on whether author-year citation groups are included.

### Verified lexical corrections

These phrase counts come from the audit narrative extracts. They identify
attested usage within the retained text and depend on that extraction scope.

| Phrase | CEJ | Hassan | Haseler | Proposal |
|---|---|---|---|---|
| conversely | 2 | 0 | 1 | 0 |
| even though | 0 | 0 | 1 | 1 |
| notwithstanding | 1 | 0 | 0 | 0 |
| as long as | 0 | 0 | 0 | 1 |
| with this in mind | 0 | 0 | 1 | 0 |
| given that | 0 | 0 | 2 | 1 |
| so as to | 0 | 0 | 0 | 1 |
| in order to | 1 | 2 | 0 | 7 |
| then | 6 | 3 | 2 | 3 |
| all in all | 0 | 0 | 1 | 0 |
| herein | 4 | 6 | 0 | 8 |
| but not | 1 | 0 | 1 | 1 |

These observations correct the earlier classification of several attested phrases
as new vocabulary. "Then" is included in the checker, and "conversely" belongs
to its native category once. Longer phrases such as "because of" are counted
once instead of also contributing a second match for "because".

"To this end" and "ultimately" are additions beyond the supplied sheet.
"Likewise", "even so", "provided that", "in view of" and "correspondingly" are
sheet options suitable for the relations described in Part 1. Absence from a
small corpus establishes a possible expansion opportunity. Editorial acceptance
still depends on meaning and register.

### Modality, self-reference and authorship

In the audit extracts, "will" occurred 2, 0, 7 and 64 times across the four
documents, respectively. Proposal plans account for most of this difference.
Modal matches also mix capability, permission, assumption and evidential
qualification, so a single hedge-frequency quota would combine different uses.

"We" occurred 3, 13, 8 and 2 times, while "our" occurred 2, 24, 5 and 2 times.
First person is concentrated in the fugitive-PM paper and also appears elsewhere.
That paper credits Hassan with the original draft and Kakosimos with review and
editing. The solar-simulator paper credits all three authors with writing.
The supplied texts support the desired technical register, with shared authorship
limiting claims about an individual's exclusive habits.

The audit found "indicate" and "likely" in context, as well as "but not" and bare
"rather". Their presence supports contextual review. Keep the stock-language
preferences in Part 1 as editorial choices.

### Checker interpretation and provisional prompts

The original example paragraph missed five of the original checker's bands.
For five sentences, one short sentence already gives 20%, which makes an 8-13%
short-sentence target impossible. This supports using section-scale review
and retaining legitimate variation.

The revised checker uses these broad, provisional prompts for passages meeting
the 500-word and 20-sentence minimum.

| Metric | Review range | Interpretation |
|---|---|---|
| Mean sentence words | 25-32 | A starting point for sustained technical prose |
| Median sentence words | 24-30 | A second view of sentence rhythm |
| Sentences under 15 words | 5-13% | Read shorter statements for their role |
| Sentences over 40 words | 7-21% | Read longer statements for clarity |
| Noncitation parentheses per 1,000 words | 15-28 | Review local detail and scope |
| Em dashes | 0 | Editorial preference, checked at every length |

These ranges reflect the broad shape of the earlier profile and PDF audit.
They are chosen review prompts pending calibration against a saved, cleaned
corpus using the revised checker. They provide no pass/fail test of KK's style.

Passive cues, colons, expansion share and possible cohesion gaps are reported
without target rates. In particular, internal "and", "which" and "that" cannot
establish a link between adjacent sentences. Read reference chains, repeated
subjects and the actual progression of the argument.

## Part 3 - The checker

Save the following block as `check_draft.py` and run
`python check_draft.py draft.txt`, or import it and call `kk_check(text)`.
It uses the Python standard library and supports Python 3.8 or newer.

Supply prose with paragraph breaks. Exclude headings, tables, captions,
reference lists and displayed equations before analysis. Recognized numeric
citations and author-year parentheses are filtered. Mixed or unusual citation
formats may require manual cleanup. Word counts use whitespace-separated tokens.

For compatibility, `banned_terms` names editorial preference matches,
`avoid_hedges` names wording to review, `qualifying_parens_per_1000` counts
noncitation parentheses, and `unlinked_runs` contains adjacent sentence pairs
with no detected opening cue. These field names carry the meanings given here.

```python
import re
import statistics

KK_ABBR = [
    "et al", "e.g", "i.e", "Fig", "Figs", "Eq", "Eqs", "Ref", "Refs",
    "vs", "cf", "etc", "approx", "No", "Dr", "Prof",
]

# This inventory is the source of truth for the native category in this guide.
KK_NATIVE = [
    "also", "because", "because of", "such as", "while", "however", "due to",
    "although", "though", "overall", "especially", "finally", "therefore",
    "then", "including", "significantly", "on the other hand", "since",
    "in addition", "for example", "for instance", "as an illustration",
    "at the same time", "rather than", "nevertheless", "still", "furthermore",
    "similarly", "in particular", "specifically", "thus", "instead", "herein",
    "the former", "the latter", "respectively", "in general", "indeed",
    "in fact", "e.g.", "i.e.", "hence", "whereas", "nonetheless", "notably",
    "moreover", "consequently", "as a result", "in contrast", "despite",
    "regardless", "conversely", "even though", "notwithstanding", "as long as",
    "with this in mind", "given that", "so as to", "in order to", "all in all",
    "for this reason", "for these reasons", "accordingly", "in comparison",
    "additionally", "next",
]

KK_EXPANSION = [
    "likewise", "otherwise", "even so", "in spite of", "albeit",
    "provided that", "in view of", "for the purpose of",
    "under those circumstances", "in that case", "henceforth",
    "that is to say", "in this case", "on the whole", "for the most part",
    "in the event that", "by the same token", "not to mention",
    "comparatively", "correspondingly", "markedly", "chiefly",
    "to this end", "ultimately",
]

# Editorial preferences. A precise technical use can justify retaining a match.
KK_BANNED = [
    "in conclusion", "to summarize", "to sum up", "given these points",
    "in a word", "in short", "as has been noted", "all things considered",
    "by and large", "generally speaking", "in the first place",
    "it is worth noting", "it is important to note", "delve", "leverage",
    "underscore", "pivotal", "robust", "plays a key role",
    "plays a crucial role", "a testament to", "landscape of", "realm of",
    "navigate the", "not only that",
]

KK_HEDGE_AVOID = [
    "would", "suggest", "suggests", "suggested", "suggesting",
    "indicate", "indicates", "indicated", "indicating",
    "seem", "seems", "seemed", "might", "likely",
]

# A limited vocabulary keeps "was open" out of the passive-cue count.
# These matches still require review for procedural, evidential or adjectival use.
KK_PASSIVE_PARTICIPLES = """
adjusted analysed analyzed applied assessed assumed attributed based calculated
characterised characterized collected combined compared conducted considered
constructed controlled corrected created defined demonstrated designed determined
developed employed estimated evaluated examined executed exposed fabricated fed
fitted focused found generated given held identified illuminated improved included
introduced known limited made measured minimised minimized modelled modeled
monitored normalised normalized observed obtained operated performed placed
predicted presented produced provided quantified reached recorded reduced refitted
replicated reported required retained selected shown simulated structured studied
taken tested trained used validated
""".split()

KK_TARGETS = {
    "mean_sentence_words": (25.0, 32.0),
    "median_sentence_words": (24.0, 30.0),
    "pct_under_15_words": (5.0, 13.0),
    "pct_over_40_words": (7.0, 21.0),
    "qualifying_parens_per_1000": (15.0, 28.0),
    "em_dashes": (0.0, 0.0),
}

KK_PASSIVE_PATTERN = re.compile(
    r"\b(?:is|are|was|were|be|been|being)\s+"
    r"(?:(?:not|\w+ly|already|also|often|never|still|then)\s+){0,3}"
    r"(?:" + "|".join(KK_PASSIVE_PARTICIPLES) + r")\b",
    re.IGNORECASE,
)
KK_AUTHOR_YEAR = re.compile(
    r"\b[A-Z][A-Za-z'’.-]+(?:\s+et\s+al\.)?"
    r"(?:\s+(?:and|&)\s+[A-Z][A-Za-z'’.-]+)?"
    r"\s*,?\s+(?:18|19|20)\d{2}[a-z]?\b"
)
KK_NUMBER = re.compile(
    r"(?<![\w.])[-+\u2212]?\d+(?:,\d{3})*(?:\.\d+)?"
    r"(?:\s*%)?(?!\w|\.\d)"
)


def kk_terms_pattern(terms):
    """Match longer phrases first so an occurrence contributes once."""
    choices = sorted(set(terms), key=lambda term: (-len(term), term))
    return re.compile(
        r"(?<!\w)(?:" + "|".join(re.escape(term) for term in choices)
        + r")(?!\w)",
        re.IGNORECASE,
    )


def kk_strip_citations(text):
    """Conservatively filter common citation forms, preserving technical numbers."""
    text = re.sub(
        r"\[\s*\d+(?:\s*[,;\u2013-]\s*\d+)*\s*\]", " ", text
    )

    def replace_group(match):
        content = match.group(0)[1:-1].strip()
        parts = [
            re.sub(r"^(?:see\s+|e\.g\.,?\s*)", "", part.strip(),
                   flags=re.IGNORECASE)
            for part in content.split(";")
        ]
        if all(KK_AUTHOR_YEAR.fullmatch(part) for part in parts):
            return " "
        if re.fullmatch(r"(?:18|19|20)\d{2}[a-z]?", content):
            prefix = text[:match.start()]
            if re.search(r"(?:\bet al\.|\b[A-Z][A-Za-z'’.-]+)\s*$", prefix):
                return " "
        return match.group(0)

    return re.sub(r"\([^()]*\)", replace_group, text)


def kk_sentences(text):
    """Heuristically split sentences while retaining short complete statements."""
    masked = text
    for abbreviation in KK_ABBR:
        masked = re.sub(
            r"\b" + re.escape(abbreviation) + r"\.",
            lambda match: match.group(0).replace(".", "<DOT>"),
            masked,
            flags=re.IGNORECASE,
        )
    masked = re.sub(r"(?<=\d)\.(?=\d)", "<DOT>", masked)
    masked = re.sub(
        r"\b(?:[A-Z]\.){2,}",
        lambda match: match.group(0).replace(".", "<DOT>"),
        masked,
    )
    masked = re.sub(r"\b([A-Z])\.(?=\s+[A-Z][a-z])", r"\1<DOT>", masked)
    sentences = []
    for paragraph in re.split(r"\n\s*\n", masked):
        for match in re.finditer(r""".+?(?:[.!?]['"’”)\]]*(?=\s|$)|$)""",
                                 paragraph, flags=re.DOTALL):
            sentence = match.group(0).replace("<DOT>", ".").strip()
            if re.search(r"\w", sentence):
                sentences.append(sentence)
    return sentences


def kk_find(terms, low):
    """Count non-overlapping phrases using their longest matching form."""
    hits = {}
    normalized = re.sub(r"\s+", " ", low).strip()
    for match in kk_terms_pattern(terms).finditer(normalized):
        term = match.group(0).lower()
        hits[term] = hits.get(term, 0) + 1
    return hits


def kk_check(text, verbose=True):
    """Return descriptive metrics and review prompts for the portable guide."""
    prose = kk_strip_citations(text)
    sentences = kk_sentences(prose)
    if not sentences:
        return {"error": "no sentences found"}

    lengths = [len(sentence.split()) for sentence in sentences]
    words = len(prose.split())
    sentence_count = len(sentences)
    native = kk_find(KK_NATIVE, prose)
    expansion = kk_find(KK_EXPANSION, prose)

    # An opening cue can be a connective or an explicit reference back.
    opening = kk_terms_pattern(KK_NATIVE + KK_EXPANSION)
    reference = re.compile(r"^(?:this|these|such|it|they|its|their)\b",
                           re.IGNORECASE)
    review_pairs = []
    repeated = {}
    offset = 0
    for paragraph in re.split(r"\n\s*\n", prose):
        paragraph_sentences = kk_sentences(paragraph)
        seen = {}
        for index, sentence in enumerate(paragraph_sentences):
            start = re.sub(r"^[\s•'\"“‘(]+", "", sentence)
            if index and not (opening.match(start) or reference.match(start)):
                review_pairs.append([
                    paragraph_sentences[index - 1][:90], sentence[:90]
                ])
            figures = {
                re.sub(r"\s+", "", match.group(0))
                for match in KK_NUMBER.finditer(sentence)
            }
            for figure in figures:
                seen.setdefault(figure, []).append(offset + index)
        for figure, indices in seen.items():
            if len(indices) > 1:
                repeated.setdefault(figure, []).extend(indices)
        offset += len(paragraph_sentences)

    metrics = {
        "words": words,
        "sentences": sentence_count,
        "mean_sentence_words": round(statistics.mean(lengths), 1),
        "median_sentence_words": round(statistics.median(lengths), 1),
        "pct_under_15_words": round(
            100.0 * sum(length < 15 for length in lengths) / sentence_count, 1
        ),
        "pct_over_40_words": round(
            100.0 * sum(length > 40 for length in lengths) / sentence_count, 1
        ),
        "passives_per_100_sentences": round(
            100.0 * len(KK_PASSIVE_PATTERN.findall(prose)) / sentence_count, 1
        ),
        "qualifying_parens_per_1000": round(
            1000.0 * prose.count("(") / words, 1
        ),
        "em_dashes": float(text.count("\u2014")),
        "colons_per_1000": round(
            1000.0 * len(re.findall(r"(?<!\d):(?!\d|//)", prose)) / words, 1
        ),
        "unlinked_runs_per_100_sentences": round(
            100.0 * len(review_pairs) / sentence_count, 1
        ),
    }
    distribution_checks = words >= 500 and sentence_count >= 20
    flags = []
    for metric, (lower, upper) in KK_TARGETS.items():
        if metric != "em_dashes" and not distribution_checks:
            continue
        value = metrics[metric]
        if value < lower or value > upper:
            flags.append(
                "%s = %s, outside the %s-%s review range"
                % (metric, value, lower, upper)
            )

    connective_count = sum(native.values()) + sum(expansion.values())
    result = {
        "metrics": metrics,
        "band_flags": flags,
        "distribution_checks_applied": distribution_checks,
        "banned_terms": kk_find(KK_BANNED, prose),
        "avoid_hedges": kk_find(KK_HEDGE_AVOID, prose),
        "bare_rather": len(re.findall(
            r"(?<!\w)rather(?!\s+than\b)(?!\w)", prose, re.IGNORECASE
        )),
        "native_connectives": native,
        "expansion_connectives": expansion,
        "expansion_share": round(
            sum(expansion.values()) / max(1, connective_count), 2
        ),
        "unlinked_runs": review_pairs,
        "over_55_words": [
            (len(sentence.split()), sentence[:90])
            for sentence in sentences if len(sentence.split()) > 55
        ],
        "repeated_figures": repeated,
    }
    if verbose:
        print("words %d, sentences %d" % (words, sentence_count))
        for metric, value in metrics.items():
            if metric not in {"words", "sentences"}:
                print("  %-32s %s" % (metric, value))
        print("distribution checks applied: %s" % distribution_checks)
        print("review range prompts: %s" % (flags or "none"))
        print("editorial preference matches: %s"
              % (result["banned_terms"] or "none"))
        print("modal/evidential wording to review: %s"
              % (result["avoid_hedges"] or "none"))
        print("bare rather matches for review: %s" % result["bare_rather"])
        print("expansion phrases: %s, share %.2f"
              % (expansion or "none", result["expansion_share"]))
        print("sentence pairs for cohesion review: %d" % len(review_pairs))
        for pair in review_pairs:
            print("  %s / %s" % tuple(pair))
        print("figures repeated within a paragraph: %s" % (repeated or "none"))
        print("sentences over 55 words: %d" % len(result["over_55_words"]))
    return result


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        print("usage: python check_draft.py <file.txt|file.md>")
        raise SystemExit(2)
    with open(sys.argv[1], encoding="utf-8") as draft:
        kk_check(draft.read())
```
