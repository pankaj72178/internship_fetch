"""scam_clf.py - small text classifier: legit (0) vs suspicious (1)."""
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline


def train(texts: list[str], labels: list[int], min_df: int = 2):
    x_tr, x_te, y_tr, y_te = train_test_split(texts, labels, test_size=0.2,
                                              stratify=labels, random_state=7)
    pipe = make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), min_df=min_df, sublinear_tf=True),
        LogisticRegression(max_iter=1000, class_weight="balanced"),
    )
    pipe.fit(x_tr, y_tr)
    print(classification_report(y_te, pipe.predict(x_te)))
    return pipe


def risk(pipe, text: str) -> float:
    return float(pipe.predict_proba([text])[0][1])
