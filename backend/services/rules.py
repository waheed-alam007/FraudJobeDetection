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
    preposition (on/via/through/…) or the word 'only'. An invite to join
    that app's group or channel counts too.
    """
    app = r"telegram|whatsapp|signal(?!\s+processing)"
    # "join our telegram group" / "join the whatsapp channel" — the app name
    # has to sit between the invite and group/channel, so "join our team" does not.
    if re.search(
        rf"\bjoin(?:ing)?\b(?:\W+\w+){{0,6}}\W+\b(?:{app})\b(?:\W+\w+){{0,3}}\W+\b(?:groups?|channels?)\b",
        text,
    ):
        return True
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


# Pay-to-unlock and the fee rule are one family. A posting that hits both
# is scored once, at the higher weight (this flag wins a tie).
_FEE_FLAG = "Requests a fee, deposit, or upfront payment"
_UNLOCK_FLAG = "Asks you to recharge or deposit money to unlock tasks"

_PAY_VERB = r"recharg(?:e|ing|ed)|top[\s-]?ups?|deposit(?:ing|ed)?|fund(?:ing|ed)?|load(?:ing|ed)?"
_PAY_DEST = r"(?:your|the|our|a)\s+(?:\w+\s+){0,2}(?:wallets?|accounts?|balance)"

_PERIOD = (
    r"daily|weekly|a\s+day|a\s+week|each\s+day|each\s+week|"
    r"(?:/|per)\s*day|(?:/|per)\s*week"
)
_DAILY = r"daily|a\s+day|each\s+day|(?:/|per)\s*day"
_CURRENCY_AMOUNT = (
    r"(?:pkr|rs\.?|usd|\$)\s*\d[\d,]*(?:\.\d+)?"
    r"|\d[\d,]*(?:\.\d+)?\s*(?:pkr|rs\.?|rupees|usd|dollars)"
)
_TASK_ACTION = (
    r"lik(?:e|es|ing)|rate|rating|reviews?|reviewing|"
    r"follow(?:ing)?|subscrib(?:e|ing)|click(?:s|ing)?"
)
_TASK_OBJECT = r"products?|videos?|posts?|ads?|items?"
_TRIVIAL_TASK = r"lik(?:e|es|ing)|rate|rating|click(?:s|ing)?|typing|data\s+entry"
_PAYOUT = r"withdraw(?:als?|s|ing)?|payouts?|cash(?:\s*|-)?out"


def _pay_to_unlock(text):
    """Wallet top-up or an unlock/activate step, not a fintech product mention.

    The pay verb has to come before the wallet or account, so
    "digital wallet and payment recharge API" does not match. "security
    deposit" alone stays on the fee rule: there is no wallet or account after it.
    """
    if _near(text, rf"\b(?:{_PAY_VERB})\b", rf"\b{_PAY_DEST}\b", 6):
        return True
    if _near(text, r"\bunlock(?:ing)?\b", r"\btasks?\b", 3):
        return True
    if _near(text, r"\bactivat(?:e|ing)\b", r"\baccounts?\b", 4):
        return True
    return _near(text, r"\badd(?:ing)?\s+balance\b", r"\b(?:earn(?:ing)?|start)\b", 8)


def _has_periodic_earning(text):
    """Daily or weekly pay glued to the amount.

    'PKR 8,000 daily' and 'earn 5,000 per day' count. A monthly salary does
    not, and neither does 'each week' sitting near a separate salary figure.
    """
    glued = rf"(?:{_CURRENCY_AMOUNT})\s*(?:{_PERIOD})\b"
    earned = (
        rf"\b(?:earn(?:ings|ing)?|income|paid|make)\b"
        rf"(?:\W+\w+){{0,6}}\W+\d[\d,]*(?:\.\d+)?\s*(?:{_PERIOD})\b"
    )
    # "daily earnings of PKR 8,000" — the period word has to modify the pay,
    # not a nearby schedule ("meet each week. Salary PKR 55,000").
    reverse = (
        rf"\b(?:daily|weekly)\s+(?:earnings?|income|pay|salary)\b"
        rf"(?:\W+\w+){{0,5}}\W+(?:{_CURRENCY_AMOUNT})"
    )
    return re.search(rf"{glued}|{earned}|{reverse}", text) is not None


def _task_scheme(text):
    """Like/rate/click work, task sets, or boost orders — not the word 'task' alone."""
    if re.search(r"\btask\s+sets?\b", text):
        return True
    if re.search(r"\bcomplet(?:e|ing|ed)\b(?:\W+\w+){0,5}\W+\btasks?\b", text):
        return True
    if _near(text, r"\borders?\b", r"\bboost(?:ing)?\b", 4) or _near(
        text, r"\bboost(?:ing)?\b", r"\borders?\b", 4
    ):
        return True
    return _near(text, rf"\b(?:{_TASK_ACTION})\b", rf"\b(?:{_TASK_OBJECT})\b", 6) or _near(
        text, rf"\b(?:{_TASK_OBJECT})\b", rf"\b(?:{_TASK_ACTION})\b", 4
    )


def _task_based_earning(text):
    """Trivial online tasks only when the post also states daily or weekly pay."""
    return _task_scheme(text) and _has_periodic_earning(text)


def _conditional_withdrawal(text):
    """Payout held until tasks/orders are done, or until a minimum balance."""
    payout = rf"\b(?:{_PAYOUT})\b"
    if re.search(payout, text) is None:
        return False
    balance = r"\b(?:minimum|min\.?)\s+balance\b"
    if _near(text, payout, balance, 10) or _near(text, balance, payout, 10):
        return True
    gate = r"\b(?:after|once|until|only)\b"
    work = r"\b(?:tasks?|sets?|orders?)\b"
    done = r"\bcomplet(?:e|ing|ed)\b"
    if _near(text, payout, gate, 8) and (
        _near(text, payout, done, 12) or _near(text, gate, work, 8)
    ):
        return True
    if _near(text, gate, payout, 14) and (
        _near(text, done, payout, 14) or _near(text, work, payout, 12)
    ):
        return True
    return False


def _snippet_amount_is_large(snippet, amount):
    lowered = snippet.lower()
    if "$" in lowered or re.search(r"\b(?:usd|dollars)\b", lowered):
        return amount >= 100
    return amount >= 3000


def _trivial_task_near(text, start, end, window):
    before = re.findall(r"[a-z0-9']+", text[:start])
    after = re.findall(r"[a-z0-9']+", text[end:])
    nearby = " ".join(before[-window:] + after[:window])
    return re.search(rf"\b(?:{_TRIVIAL_TASK})\b", nearby) is not None


def _large_daily_pay_for_trivial_work(text):
    """High per-day pay sitting next to like/rate/click/typing/data-entry work.

    Same cutoffs as the older high-pay helper: PKR 3,000/day, USD 100/day.
    'PKR 60,000' with no daily word, and 'product ratings' without 'rate',
    do not match.
    """
    bound = re.compile(
        rf"(?:(?:pkr|rs\.?|usd|\$)\s*)?(\d{{1,3}}(?:,\d{{3}})+|\d+(?:\.\d+)?)"
        rf"(?:\s*(?:pkr|rs\.?|rupees|usd|dollars))?\s*(?:{_DAILY})\b",
        re.IGNORECASE,
    )
    for match in bound.finditer(text):
        amount = _to_number(match.group(1))
        if not _snippet_amount_is_large(match.group(0), amount):
            continue
        if _trivial_task_near(text, match.start(), match.end(), 16):
            return True
    return False


def _collapse_fee_family(matched):
    by_name = {rule["name"]: rule for rule in matched}
    if _FEE_FLAG not in by_name or _UNLOCK_FLAG not in by_name:
        return matched
    drop = (
        _FEE_FLAG
        if by_name[_UNLOCK_FLAG]["weight"] >= by_name[_FEE_FLAG]["weight"]
        else _UNLOCK_FLAG
    )
    return [rule for rule in matched if rule["name"] != drop]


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
        "weight": 20,
        "match": _hiring_on_messenger,
    },
    {
        "name": "Requests a fee, deposit, or upfront payment",
        "weight": 40,
        "match": _requests_fee,
    },
    {
        "name": _UNLOCK_FLAG,
        "weight": 40,
        "match": _pay_to_unlock,
    },
    {
        "name": "Task-based earning scheme (like/rate/click for pay)",
        "weight": 25,
        "match": _task_based_earning,
    },
    {
        "name": "Withdrawals locked behind task completion",
        "weight": 25,
        "match": _conditional_withdrawal,
    },
    {
        "name": "High daily pay for trivial online tasks",
        "weight": 15,
        "match": _large_daily_pay_for_trivial_work,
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

    matched = []
    for rule in RULES:
        name = rule["name"]
        if any(item["name"] == name for item in matched) or not _rule_matches(rule, text):
            continue
        matched.append(rule)

    matched = _collapse_fee_family(matched)
    flags = [rule["name"] for rule in matched]
    total = sum(rule["weight"] for rule in matched)

    rule_score = min(100, total)
    return {
        "rule_score": rule_score,
        "risk_score": float(rule_score),
        "is_fraud": rule_score > FRAUD_THRESHOLD,
        "red_flags": flags,
    }
