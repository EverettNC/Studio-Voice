"""
Studio Voice — Speech Normalization & Pronunciation Rules.
Honors Everett Christman's Mouth-Cooperation Pronunciation Notes (TCAP-V-0020):
  - Dashes become real stops so cadence never accelerates.
  - Stray terminal/symbol dots are never announced out loud.
  - "misread" always renders as "mis-red" (/mɪsˈrɛd/).
  - Past-tense "read" renders as "red" (/rɛd/); imperative/present stays "read" (/riːd/).
  - Technical identifiers, URLs, emojis, and code blocks are cleaned for human speech.
"""
import re

# Past-tense triggers directly preceding "read"
_PAST_READ_BEFORE = re.compile(
    r"\b(have|has|had|was|were|is|are|been|already|just|never|recently|fully|"
    r"i|we|they|he|she|vault)\s+read\b",
    re.IGNORECASE,
)

# Standalone sentence-opening "Read it." / "Read in full." (when followed by period/comma/in)
_PAST_READ_HEAD = re.compile(r"(^|[.!?]\s+)Read(?=\s+(?:it|in\s+full|end\s+to\s+end|both)\b)")


def _replace_past_read(match: re.Match) -> str:
    prefix = match.group(1)
    # Keep "I read" / "we read" / "they read" past unless preceded by modal/infinitive elsewhere
    return f"{prefix} red"


def apply_pronunciation_rules(text: str) -> str:
    if not text:
        return ""

    # 1. Strip fenced code blocks and inline backticks
    text = re.sub(r"\x60{3}[\s\S]*?\x60{3}", " ", text)
    text = text.replace("\x60", " ")

    # 2. Clean URLs and loopback addresses
    text = re.sub(r"https?://127\.0\.0\.1:\d+\S*", "local server", text)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"\b127\.0\.0\.1(?::\d+)?\b", "localhost", text)

    # 3. Clean version strings like v1.1.0 -> version 1 point 1
    def _ver(m: re.Match) -> str:
        nums = m.group(1).split(".")
        if len(nums) == 3 and nums[2] == "0":
            nums = nums[:2]
        return "version " + " point ".join(nums)

    text = re.sub(r"\bv(\d+\.\d+(?:\.\d+)?)\b", _ver, text, flags=re.IGNORECASE)

    # 4. Remove emojis and invisible variation selectors
    text = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE00-\uFE0F\u200D]", " ", text)

    # 5. Dash cadence ruling (TCAP-V-0020): em-dashes and en-dashes become real stops
    text = re.sub(r"\s*[—–]\s*", ". ", text)
    text = re.sub(r"\s*[·•|]\s*", ", ", text)

    # 6. Expand common abbreviations cleanly
    text = re.sub(r"\be\.g\.", "for example", text, flags=re.IGNORECASE)
    text = re.sub(r"\bi\.e\.", "that is", text, flags=re.IGNORECASE)
    text = re.sub(r"\betc\.", "and so on", text, flags=re.IGNORECASE)
    text = re.sub(r"\bvs\.", "versus", text, flags=re.IGNORECASE)

    # 7. SNAKE_CASE and hyphenated slugs -> natural spoken words
    text = re.sub(
        r"\b[A-Z]{2,}_[A-Z0-9_]+\b",
        lambda m: m.group(0).replace("_", " ").lower(),
        text,
    )
    text = re.sub(r"\b([A-Za-z]+)-([A-Za-z]+)-([A-Za-z]+)\b", r"\1 \2 \3", text)
    text = re.sub(r"\b([A-Za-z]+)-([A-Za-z]+)\b", r"\1 \2", text)

    # 8. TCAP-V-0020 word rulings
    # "misread" -> always MISRED (never "Miss Reed")
    text = re.sub(r"\bmisread\b", "misred", text, flags=re.IGNORECASE)
    # Past-tense "read" -> "red" (keep "to read", "will read", "can read", "go read" untouched)
    text = _PAST_READ_BEFORE.sub(_replace_past_read, text)
    text = _PAST_READ_HEAD.sub(r"\1Red", text)
    # "haptic" -> ensure clean flat-a syllable split if needed, keep clean spelling
    # Clean filenames so Piper never announces stray "dot" unnecessarily
    text = re.sub(r"\b([A-Za-z0-9_-]+)\.(py|js|ts|tsx|sh|md|json|html)\b", r"\1", text)

    # 9. Strip leftover markdown punctuation and collapse multiple dots
    text = re.sub(r"[*_#>~]+", " ", text)
    text = re.sub(r"\.{2,}", ". ", text)
    text = re.sub(r",\s*,+", ", ", text)
    text = re.sub(r"\.\s*\.+", ". ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text
