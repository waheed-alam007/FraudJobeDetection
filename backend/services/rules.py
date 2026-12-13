"""Weighted scam rules for a job posting.

Rules run on the raw description + requirements + benefits. They do not use
the BiLSTM's stopword-cleaned text — that cleaning deletes words like "no",
so phrases such as "no experience" never reached the old keyword list.

Add a rule by appending a dict to RULES:

    {
        "name": "Red flag text shown in the UI",
        "weight": 20,
        "pattern": r"\\bphrase to match\\b",   # regex, case-insensitive
    }

or, when a regex is not enough, omit "pattern" and set "match" to a
function (text) -> bool. Text passed to match() is already lowercased,
with messenger and wallet names folded together (WhatsApp, JazzCash, …).

A rule fires at most once. rule_score = min(100, sum of weights).
The API risk score is max(model score, rule_score). is_fraud stays the
old check: final score strictly above FRAUD_THRESHOLD (model used p > 0.5).
"""

import re

# Same cutoff the model used: probability > 0.5, now applied to the 0-100 score.
FRAUD_THRESHOLD = 50

# Request verb within this many words of a document/account phrase.
_SENSITIVE_WINDOW = 12

_SENSITIVE_TERM = (
    r"cnic|passports?|"
    r"bank account(?: details)?|"
    r"account numbers?|"
    r"card (?:number|details|info)|"
    r"(?:your|the) (?:debit |credit |atm )?cards?|"
    r"pins?|otps?"
)
_REQUEST_VERB = r"send|share|provid(?:e|ing)|submit(?:ting)?|email(?:ing)?"


def _near(text, left, right, window):
    """True when `right` sits within `window` words after `left`."""
    gap = rf"(?:\W+\w+){{0,{window}}}\W+"
    return re.search(left + gap + right, text, re.IGNORECASE) is not None


def _asks_for_sensitive_details(text):
    """Copy of an ID or a bank/card secret, asked for — not the word 'bank' alone.

    Legit fintech lines ('bank integrations', 'card payments') do not match:
    the noun has to be an ID, an account, or a card/PIN/OTP, and a request
    verb has to sit next to it.
    """
    verb = rf"\b(?:{_REQUEST_VERB})\b"
    term = rf"\b(?:{_SENSITIVE_TERM})\b"
    if _near(text, verb, term, _SENSITIVE_WINDOW):
        return True
    return _near(text, term, verb, _SENSITIVE_WINDOW)


def _fake_cheque(text):
    """Company cheque/check together with an equipment-purchase hook.

    Both halves are required, so a plain 'background check' or a laptop
    stipend on its own does not fire.
    """
    has_instrument = re.search(r"\bcompany\s+che(?:que|ck)s?\b", text) is not None
    has_hook = re.search(
        r"\blaptops?\b|\bequipment\b|\bvendors?\b|\bremaining amount\b|\bkeep the rest\b",
        text,
    ) is not None
    return has_instrument and has_hook


def _hiring_on_messenger(text):
    """Interview or contact on Telegram, WhatsApp, or Signal.

    'Signal' as in signal processing does not count. The app name needs a
    preposition (on/via/through/…) or the word 'only'.
    """
    app = r"telegram|whatsapp|signal(?!\s+processing)"
    if re.search(rf"\b(?:{app})\s+only\b", text):
        return True
    if re.search(rf"\bonly\s+(?:on|via|through|by|at)\s+(?:{app})\b", text):
        return True

    hiring = r"interviews?|interviewed|contact(?:ed|ing)?|hiring|chats?|messag(?:e|es|ing)|reach|dm"
    for match in re.finditer(rf"\b(?:on|via|through|over|by|at)\s+(?:{app})\b", text):
        words = re.findall(r"[a-z0-9']+", text[: match.start()])
        if re.search(rf"\b(?:{hiring})\b", " ".join(words[-12:])):
            return True
    return re.search(
        rf"\b(?:{app})\b(?:\W+\w+){{0,4}}\W+\b(?:interview|chat|contact|hiring)\b",
        text,
    ) is not None


def _to_number(raw):
    return float(raw.replace(",", ""))


def _has_high_pay(text):
    """Per-day/week rates, or a large USD / PKR figure.

    Thresholds are deliberate: a normal monthly salary does not qualify,
    '$5000/week' and 'PKR 150,000' do.
    """
    for match in re.finditer(
        r"\$\s?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(?:/|per)\s*(day|week)\b",
        text,
    ):
        amount = _to_number(match.group(1))
        if match.group(2) == "day" and amount >= 100:
            return True
        if match.group(2) == "week" and amount >= 500:
            return True

    for match in re.finditer(
        r"\b(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(?:usd|dollars)\s*(?:/|per)\s*(day|week)\b",
        text,
    ):
        amount = _to_number(match.group(1))
        if match.group(2) == "day" and amount >= 100:
            return True
        if match.group(2) == "week" and amount >= 500:
            return True

    for match in re.finditer(
        r"(?:pkr|rs\.?)\s?(\d{1,3}(?:,\d{3})+|\d+)\s*(?:/|per)\s*(day|week)\b",
        text,
    ):
        amount = _to_number(match.group(1))
        if match.group(2) == "day" and amount >= 3000:
            return True
        if match.group(2) == "week" and amount >= 15000:
            return True

    for match in re.finditer(r"\$\s?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)", text):
        if _to_number(match.group(1)) >= 1000:
            return True
    for match in re.finditer(r"\b(\d{1,3}(?:,\d{3})+|\d+)\s*(?:usd|dollars)\b", text):
        if _to_number(match.group(1)) >= 1000:
            return True
    for match in re.finditer(r"(?:pkr|rs\.?)\s?(\d{1,3}(?:,\d{3})+|\d+)", text):
        if _to_number(match.group(1)) >= 100000:
            return True
    for match in re.finditer(r"\b(\d{1,3}(?:,\d{3})+|\d+)\s*(?:pkr|rupees)\b", text):
        if _to_number(match.group(1)) >= 100000:
            return True
    return False


def _no_experience_required(text):
    return re.search(r"\bno\s+(?:experience|qualifications?)\b", text) is not None


def _no_experience_with_high_pay(text):
    return _no_experience_required(text) and _has_high_pay(text)


def _normalize(text):
    text = (text or "").lower().replace("\u2019", "'")
    text = re.sub(r"what'?s\s*app", "whatsapp", text)
    text = re.sub(r"easy\s*paisa", "easypaisa", text)
    text = re.sub(r"jazz\s*cash", "jazzcash", text)
    text = re.sub(r"money\s*gram", "moneygram", text)
    return text


# Fee / upfront / transfer family. "upfront" and "western union" used to be
# their own keywords. They live only here so a posting that says both is
# scored once (weight 40), not twice.
_FEE_PATTERN = re.compile(
    r"\b(?:registration|security|training|processing|joining|kit)\s+(?:fees?|deposits?)\b"
    r"|(?<!non-)\brefundable\b"
    r"|\b(?:easypaisa|jazzcash|western union|moneygram)\b"
    r"|\bupfront\b",
    re.IGNORECASE,
)


def _requests_fee(text):
    return _FEE_PATTERN.search(text) is not None


# ---------------------------------------------------------------------------
# Rule list. Order is the order flags appear in the UI.
# Weights on the legacy keyword rules are what push a classic scam
# ("urgent / work from home / guaranteed / bitcoin / upfront / no experience
# / $5000 a week") to 100. One of those keywords on its own stays under 30.
# ---------------------------------------------------------------------------
RULES = [
    {
        "name": "Asks for CNIC/bank/ID details",
        "weight": 35,
        "match": _asks_for_sensitive_details,
    },
    {
        "name": "Fake cheque / equipment purchase pattern",
        "weight": 40,
        "match": _fake_cheque,
    },
    {
        "name": "Hiring only via Telegram/WhatsApp",
        "weight": 25,
        "match": _hiring_on_messenger,
    },
    {
        "name": "Requests a fee, deposit, or upfront payment",
        "weight": 40,
        "match": _requests_fee,
    },
    {
        "name": "No interview or instant hiring",
        "weight": 25,
        # "no interview required" is the same claim as "no interview needed".
        "pattern": r"\bno interview (?:needed|required)\b|\binstant hiring\b|\bhired immediately\b",
    },
    {
        "name": "No experience required with unusually high pay",
        "weight": 15,
        "match": _no_experience_with_high_pay,
    },
    {
        "name": "Recruiter uses a free email domain",
        "weight": 10,
        "pattern": r"[\w.+-]+@(?:gmail|yahoo|hotmail)\.(?:com|co\.[a-z]{2})\b",
    },
    # --- legacy keyword signals (previously unweighted flags) ---
    {"name": "Requests wire transfer", "weight": 25, "pattern": r"\bwire transfer\b"},
    {"name": "Requests cryptocurrency payment", "weight": 25, "pattern": r"\bbitcoin\b"},
    {"name": "Creates false urgency", "weight": 15, "pattern": r"\burgent\b"},
    {"name": "Makes unrealistic guarantees", "weight": 20, "pattern": r"\bguaranteed\b"},
    {"name": "Suspiciously low requirements", "weight": 10, "pattern": r"\bno experience\b"},
    {"name": "Requests gift card payment", "weight": 25, "pattern": r"\bgift cards?\b"},
    {"name": "Requests money order", "weight": 25, "pattern": r"\bmoney order\b"},
    {"name": "Unverified remote work claim", "weight": 10, "pattern": r"\bwork from home\b"},
]


def _rule_matches(rule, text):
    matcher = rule.get("match")
    if matcher is not None:
        return bool(matcher(text))
    return re.search(rule["pattern"], text, re.IGNORECASE) is not None


def evaluate_rules(description="", requirements="", benefits=""):
    """Score raw posting text. Does not load the model.

    risk_score and is_fraud here treat the model score as 0, which is
    max(0, rule_score). The API then takes max(model_score, rule_score).
    """
    text = _normalize(" ".join(part for part in (description, requirements, benefits) if part))

    flags = []
    total = 0
    for rule in RULES:
        name = rule["name"]
        if name in flags or not _rule_matches(rule, text):
            continue
        flags.append(name)
        total += rule["weight"]

    rule_score = min(100, total)
    return {
        "rule_score": rule_score,
        "risk_score": float(rule_score),
        "is_fraud": rule_score > FRAUD_THRESHOLD,
        "red_flags": flags,
    }
