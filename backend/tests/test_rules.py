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
