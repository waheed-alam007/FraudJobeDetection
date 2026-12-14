import pickle
import re
import os
from typing import Optional
import logging

from services.rules import FRAUD_THRESHOLD, evaluate_rules

logger = logging.getLogger(__name__)

MAX_LEN = 300

class FraudAnalyzer:
    def __init__(self):
        try:
            # Try multiple possible locations
            possible_paths = [
                '/app/bilstm_model.h5',
                'bilstm_model.h5',
                '/home/user/app/bilstm_model.h5'
            ]
            
            model_path = None
            for path in possible_paths:
                logger.info(f"Checking path: {path} -> exists: {os.path.exists(path)}")
                if os.path.exists(path):
                    model_path = path
                    break
            
            if model_path is None:
                raise FileNotFoundError("bilstm_model.h5 not found in any expected location")
            
            tokenizer_path = model_path.replace('bilstm_model.h5', 'tokenizer.pkl')
            
            logger.info(f"Loading model from: {model_path}")
            logger.info(f"Loading tokenizer from: {tokenizer_path}")

            # TensorFlow is optional so the rules API can run on a free host.
            # Hugging Face Docker Spaces require a Pro plan.
            from tensorflow.keras.models import load_model
            from nltk.corpus import stopwords
            import nltk
            nltk.download("stopwords")

            self.model = load_model(model_path)
            with open(tokenizer_path, "rb") as f:
                self.tokenizer = pickle.load(f)
            self.stop_words = set(stopwords.words("english"))
            logger.info("✅ BiLSTM model and tokenizer loaded successfully")
        except Exception as e:
            logger.error(f"❌ Failed to load model: {e}")
            self.model = None
            self.tokenizer = None

    def clean_text(self, text):
        if not text:
            return ""
        text = str(text).lower()
        text = re.sub(r'http\S+|www\S+', '', text)
        text = re.sub(r'[^a-zA-Z\s]', '', text)
        text = ' '.join([w for w in text.split() if w not in self.stop_words])
        return text.strip()

    def analyze_posting(
        self,
        description: str,
        requirements: str,
        benefits: str,
        has_logo: Optional[bool] = None,
        telecommuting: bool = False,
    ):
        # Rules see the raw text. clean_text() drops stopwords such as "no",
        # which used to erase "no experience" before any keyword could match.
        rule_result = evaluate_rules(description, requirements, benefits)
        red_flags = list(rule_result["red_flags"])

        model_prob = 0.0
        model_score = 0.0
        if self.model is not None and self.tokenizer is not None:
            combined = (
                self.clean_text(description) + ' ' +
                self.clean_text(requirements) + ' ' +
                self.clean_text(benefits)
            )
            from tensorflow.keras.preprocessing.sequence import pad_sequences
            sequence = self.tokenizer.texts_to_sequences([combined])
            padded = pad_sequences(sequence, maxlen=MAX_LEN, truncating="post", padding="post")
            model_prob = float(self.model.predict(padded, verbose=0)[0][0])
            model_score = round(model_prob * 100, 2)

        # The form has no logo field, so None means "not provided" — not missing.
        if has_logo is False and "No company logo" not in red_flags:
            red_flags.append("No company logo")

        risk_score = round(min(100.0, max(model_score, float(rule_result["rule_score"]))), 2)
        is_fraud = risk_score > FRAUD_THRESHOLD

        if is_fraud and not red_flags:
            red_flags.append("Suspicious language patterns detected by BiLSTM")

        return {
            "is_fraud": bool(is_fraud),
            "risk_score": risk_score,
            "red_flags": red_flags,
            "feature_importance": {
                "bilstm_confidence": model_prob,
                "text_weight": 0.8,
                "metadata_weight": 0.2,
                "rule_score": rule_result["rule_score"],
            },
        }

analyzer = FraudAnalyzer()
