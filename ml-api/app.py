from fastapi import FastAPI
from pydantic import BaseModel
from typing import Optional
from pathlib import Path
import lightgbm as lgb
import joblib
import numpy as np
import re
from sentence_transformers import SentenceTransformer

# -------------------------
# Load artifacts
# -------------------------
ART = Path(__file__).parent / "artifacts"
MODEL_PATH = ART / "lgb_ranker.txt"
CFG_PATH = ART / "config.pkl"

if not MODEL_PATH.exists():
    raise FileNotFoundError(f"Model not found: {MODEL_PATH}")
if not CFG_PATH.exists():
    raise FileNotFoundError(f"Config not found: {CFG_PATH}")

model = lgb.Booster(model_file=str(MODEL_PATH))
cfg = joblib.load(CFG_PATH)

FEATURES = cfg["FEATURES"]
TAU_MARGIN = float(cfg.get("tau_margin", 0.0))

# SBERT (must match training)
sbert = SentenceTransformer("all-MiniLM-L6-v2")

app = FastAPI(title="RePath XPath Healer API")


# -------------------------
# API schema
# -------------------------
class OldElement(BaseModel):
    text: str = ""
    tag: str = ""
    xpath: str = ""     # sent from Java
    intent: str = ""    # sent from Java
    idx: int = 0


class Candidate(BaseModel):
    xpath: str
    text: str = ""
    tag: str = ""
    idx: int

    # attributes
    id: str = ""
    name: str = ""
    className: str = ""
    placeholder: str = ""
    type: str = ""
    value: str = ""
    ariaLabel: str = ""
    dataTestId: str = ""


class HealRequest(BaseModel):
    old: OldElement
    candidates: list[Candidate]


class HealResponse(BaseModel):
    healed_xpath: Optional[str]
    confidence: float
    decision: str


# -------------------------
# Feature builder helpers
# -------------------------
SYN = {
    "passcode": "password", "pwd": "password", "passwd": "password", "pin": "password", "pass": "password",
    "user": "username", "userid": "username", "uname": "username", "loginid": "username",
    "signin": "login", "sign": "login", "signon": "login", "logon": "login", "sign-in": "login",
    "mail": "email", "e-mail": "email", "emailaddress": "email",
    "qty": "quantity", "quant": "quantity", "amount": "quantity",
}

def norm(s: str) -> str:
    s = (s or "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    toks = [t for t in s.split() if t]
    toks = [SYN.get(t, t) for t in toks]
    return " ".join(toks).strip()

LIT_RE = re.compile(r"'([^']+)'|\"([^\"]+)\"")

def extract_xpath_literals(xpath: str) -> list[str]:
    """Pull quoted literals from an XPath: //input[@data-test='login'] -> ['login']"""
    if not xpath:
        return []
    lits = []
    for m in LIT_RE.finditer(xpath):
        lit = (m.group(1) or m.group(2) or "").strip()
        lit = norm(lit)
        if lit:
            lits.append(lit)
    # de-dup but keep order
    seen = set()
    out = []
    for x in lits:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out

def token_overlap(a: str, b: str) -> float:
    """Jaccard overlap on normalized tokens."""
    ta = set(a.split()) if a else set()
    tb = set(b.split()) if b else set()
    ta = {t for t in ta if len(t) >= 3}
    tb = {t for t in tb if len(t) >= 3}
    if not ta and not tb:
        return 0.0
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)

def best_attr_match(lits: list[str], fields: list[str]) -> dict:
    """
    Compare old-xpath literals against candidate attribute fields.
    Returns strong signals the model can learn.
    """
    fields_n = [norm(x) for x in fields if x]
    if not lits or not fields_n:
        return {
            "attr_exact_any": 0,
            "attr_substr_any": 0,
            "best_attr_overlap": 0.0,
            "best_attr_len_diff": 999.0,
        }

    exact_any = 0
    substr_any = 0
    best_overlap = 0.0
    best_len_diff = 999.0

    for lit in lits:
        for f in fields_n:
            if not lit or not f:
                continue
            if lit == f:
                exact_any = 1
            if lit in f or f in lit:
                substr_any = 1
            best_overlap = max(best_overlap, token_overlap(lit, f))
            best_len_diff = min(best_len_diff, float(abs(len(lit) - len(f))))

    return {
        "attr_exact_any": exact_any,
        "attr_substr_any": substr_any,
        "best_attr_overlap": float(best_overlap),
        "best_attr_len_diff": float(best_len_diff),
    }


def build_feature_rows(old: OldElement, candidates: list[Candidate]) -> list[dict]:
    old_text = norm(old.text)
    old_tag = norm(old.tag)
    old_idx = int(old.idx) if old.idx is not None else 0

    # NEW: literals from old xpath + canonical intent
    old_lits = extract_xpath_literals(old.xpath)
    old_intent = norm(old.intent)

    # Encode old once
    old_emb = sbert.encode([old_text], normalize_embeddings=True)[0]

    # Batch encode candidate texts
    cand_texts = [norm(c.text) for c in candidates]
    cand_embs = sbert.encode(cand_texts, normalize_embeddings=True)

    rows = []
    for i, c in enumerate(candidates):
        new_text = cand_texts[i]
        new_tag = norm(c.tag)
        new_emb = cand_embs[i]

        # Candidate attribute fields (already coming from Java)
        fields = [
            c.id, c.name, c.className, c.placeholder, c.type,
            c.value, c.ariaLabel, c.dataTestId
        ]

        attr_feat = best_attr_match(old_lits, fields)

        # Intent vs attributes
        cand_attr_blob = norm(" ".join([x for x in fields if x]))
        intent_in_attrs = int(bool(old_intent) and (old_intent in cand_attr_blob))
        intent_overlap = token_overlap(old_intent, cand_attr_blob) if old_intent else 0.0

        row = {
            # baseline
            "idx_distance": abs(int(c.idx) - old_idx),

            "len_diff": abs(len(old_text) - len(new_text)),
            "text_exact": int(old_text == new_text and old_text != ""),
            "text_substr": int(
                old_text != "" and new_text != "" and (old_text in new_text or new_text in old_text)
            ),
            "old_text_empty": int(old_text == ""),
            "new_text_empty": int(new_text == ""),

            # semantic
            "semantic_sim": float(np.dot(old_emb, new_emb)),

            # DOM-ish
            "tag_match": int(old_tag != "" and old_tag == new_tag),

            # attribute-aware features
            "attr_exact_any": attr_feat["attr_exact_any"],
            "attr_substr_any": attr_feat["attr_substr_any"],
            "best_attr_overlap": attr_feat["best_attr_overlap"],
            "best_attr_len_diff": attr_feat["best_attr_len_diff"],

            # intent vs attributes
            "intent_in_attrs": intent_in_attrs,
            "intent_attr_overlap": float(intent_overlap),
        }

        # Any extra features expected by the model but not computed -> fill 0
        for f in FEATURES:
            row.setdefault(f, 0)

        rows.append(row)

    return rows


# -------------------------
# Routes
# -------------------------
@app.get("/health")
def health():
    return {
        "status": "ok",
        "features": FEATURES,
        "tau_margin": TAU_MARGIN
    }


@app.post("/heal", response_model=HealResponse)
def heal(req: HealRequest):
    if not req.candidates:
        return HealResponse(healed_xpath=None, confidence=0.0, decision="manual_review")

    feat_rows = build_feature_rows(req.old, req.candidates)

    X = np.array([[r[f] for f in FEATURES] for r in feat_rows], dtype=float)
    scores = model.predict(X)

    # Ranking confidence = margin between top1 and top2
    order = np.argsort(scores)[::-1]  # descending
    best_i = int(order[0])

    s1 = float(scores[best_i])
    s2 = float(scores[order[1]]) if len(order) > 1 else s1
    margin = float(s1 - s2)

    decision = "auto_heal" if margin >= TAU_MARGIN else "manual_review"

    return HealResponse(
        healed_xpath=req.candidates[best_i].xpath,
        confidence=margin,
        decision=decision
    )
