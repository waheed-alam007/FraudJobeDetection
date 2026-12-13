"""Rule-layer tests. Importing this module does not load TensorFlow."""

from services.rules import evaluate_rules

CHEQUE_SCAM = (
    "We are hiring Remote Customer Support Executives for an international firm. "
    "Salary PKR 150,000/month, flexible hours, no experience required. "
    "Interviews are conducted by chat on Telegram. After selection, send a copy of "
    "your CNIC and bank account details for payroll setup. You will receive a "
    "company cheque to purchase your work laptop from our approved vendor; the "
    "remaining amount is yours to keep."
)

CLASSIC_SCAM = (
    "Urgent! Work from home guaranteed income up to $5000/week. "
    "Send bitcoin upfront for your starter kit. No experience needed, apply now!"
)

LEGIT_BACKEND = (
    "We are looking for a backend engineer with experience in Node.js, TypeScript, "
    "REST APIs, AWS Lambda and PostgreSQL. Responsibilities: build and maintain APIs, "
    "write tests, participate in code reviews. Benefits: medical insurance."
)

LEGIT_FINTECH = (
    "We are hiring an engineer to work on payment systems, Stripe, PayPal, bank integrations."
)


def test_cheque_identity_scam_is_high_risk():
    result = evaluate_rules(CHEQUE_SCAM)
    assert result["risk_score"] >= 60
    assert result["is_fraud"] is True
    assert "Asks for CNIC/bank/ID details" in result["red_flags"]
    assert "Fake cheque / equipment purchase pattern" in result["red_flags"]
    assert "Hiring only via Telegram/WhatsApp" in result["red_flags"]


def test_classic_keyword_scam_still_scores_high():
    result = evaluate_rules(CLASSIC_SCAM)
    assert result["risk_score"] >= 90
    assert result["is_fraud"] is True
    # "upfront" is the fee rule. It must not also be scored as its own keyword.
    assert result["red_flags"].count("Requests a fee, deposit, or upfront payment") == 1


def test_upfront_and_western_union_are_one_fee_rule():
    result = evaluate_rules("Send the upfront fee by Western Union.")
    assert result["rule_score"] == 40
    assert result["red_flags"].count("Requests a fee, deposit, or upfront payment") == 1


def test_legit_backend_posting_stays_low():
    result = evaluate_rules(LEGIT_BACKEND)
    assert result["risk_score"] < 30
    assert result["is_fraud"] is False
    assert result["red_flags"] == []


def test_legit_fintech_mentions_do_not_trip_sensitive_or_fee_rules():
    result = evaluate_rules(LEGIT_FINTECH)
    assert result["risk_score"] < 30
    assert "Asks for CNIC/bank/ID details" not in result["red_flags"]
    assert "Requests a fee, deposit, or upfront payment" not in result["red_flags"]
    assert result["red_flags"] == []


TASK_RECHARGE_SCAM = (
    "Part-time online work: like and rate products on our platform and earn PKR 8,000 daily. "
    "Create an account and recharge your wallet with PKR 5,000 to unlock tasks. "
    "Withdrawals are available after completing 3 task sets. "
    "Join our Telegram group for details."
)

LEGIT_WALLET_API = (
    "We are hiring a backend engineer to build a digital wallet and payment recharge API "
    "for our fintech app using Node.js and PostgreSQL. Interviews are in person. "
    "Apply via our careers page."
)

LEGIT_SUPPORT_REVIEWS = (
    "Customer support executive for our e-commerce store: respond to customer reviews and "
    "product ratings, handle returns and refunds. Salary PKR 60,000. Join our team in "
    "Karachi. Interview at our office."
)

LEGIT_CREDIT_ANALYST = (
    "Credit Analyst at a commercial bank in Karachi. Review loan applications, verify "
    "customers' CNIC and bank account details as per KYC policy, and prepare credit reports. "
    "Interviews will be held in person at our head office. Apply through our careers portal."
)

LEGIT_GMAIL_DESIGNER = (
    "We are a small Lahore agency hiring a graphic designer with 2 years of experience in "
    "Photoshop and Illustrator. Salary PKR 70,000. Send your CV to hr.pixellane@gmail.com. "
    "Shortlisted candidates will be called for an in-person interview."
)

NEW_FLAGS = (
    "Asks you to recharge or deposit money to unlock tasks",
    "Task-based earning scheme (like/rate/click for pay)",
    "Withdrawals locked behind task completion",
    "High daily pay for trivial online tasks",
)


def test_task_recharge_scam_is_high_risk():
    result = evaluate_rules(TASK_RECHARGE_SCAM)
    assert result["rule_score"] >= 60
    assert result["is_fraud"] is True
    matched = [flag for flag in NEW_FLAGS if flag in result["red_flags"]]
    assert len(matched) >= 3
    assert "Hiring only via Telegram/WhatsApp" in result["red_flags"]


def test_recharge_does_not_stack_with_fee_rule():
    result = evaluate_rules(
        "Pay the registration fee and recharge your wallet to unlock tasks."
    )
    assert result["rule_score"] == 40
    assert "Asks you to recharge or deposit money to unlock tasks" in result["red_flags"]
    assert "Requests a fee, deposit, or upfront payment" not in result["red_flags"]


def _assert_low_without_new_flags(text):
    result = evaluate_rules(text)
    assert result["rule_score"] < 30
    assert result["is_fraud"] is False
    for flag in NEW_FLAGS:
        assert flag not in result["red_flags"]


def test_legit_wallet_api_stays_low():
    _assert_low_without_new_flags(LEGIT_WALLET_API)


def test_legit_support_reviews_stay_low():
    _assert_low_without_new_flags(LEGIT_SUPPORT_REVIEWS)


def test_legit_credit_analyst_stays_low():
    _assert_low_without_new_flags(LEGIT_CREDIT_ANALYST)


def test_legit_gmail_designer_stays_low():
    _assert_low_without_new_flags(LEGIT_GMAIL_DESIGNER)
