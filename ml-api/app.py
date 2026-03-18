
from fastapi import FastAPI
from pydantic import BaseModel
from typing import Optional, List
from pathlib import Path
import os
import lightgbm as lgb
import joblib
import numpy as np
import re
import logging
from difflib import SequenceMatcher
from sentence_transformers import SentenceTransformer

# -------------------------
# Logging
# -------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)
logger = logging.getLogger("repath-ml")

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
TAU_MARGIN = float(os.getenv("TAU_MARGIN_OVERRIDE", cfg.get("tau_margin", 0.0)))

logger.info("Loaded model from %s", MODEL_PATH)
logger.info("Loaded config from %s", CFG_PATH)
logger.info("Model expects %d features", len(FEATURES))
logger.info("Tau margin = %.6f", TAU_MARGIN)

# SBERT must match training
sbert = SentenceTransformer("all-MiniLM-L6-v2")

app = FastAPI(title="RePath XPath Healer API")


# -------------------------
# API schema
# -------------------------
class _BaseSafeModel(BaseModel):
    class Config:
        extra = "ignore"


class OldElement(_BaseSafeModel):
    text: Optional[str] = ""
    tag: Optional[str] = ""
    xpath: Optional[str] = ""
    intent: Optional[str] = ""
    idx: Optional[int] = 0

    # optional richer context/attrs (safe if Java does not send)
    id: Optional[str] = ""
    name: Optional[str] = ""
    className: Optional[str] = ""
    placeholder: Optional[str] = ""
    type: Optional[str] = ""
    value: Optional[str] = ""
    ariaLabel: Optional[str] = ""
    dataTestId: Optional[str] = ""
    role: Optional[str] = ""
    title: Optional[str] = ""
    labelText: Optional[str] = ""
    headingContext: Optional[str] = ""
    parentTag: Optional[str] = ""
    parentText: Optional[str] = ""
    siblingText: Optional[str] = ""
    ancestorChain: Optional[str] = ""
    domDepth: Optional[float] = 0.0


class Candidate(_BaseSafeModel):
    xpath: str
    text: Optional[str] = ""
    tag: Optional[str] = ""
    idx: Optional[int] = 0

    # attributes
    id: Optional[str] = ""
    name: Optional[str] = ""
    className: Optional[str] = ""
    placeholder: Optional[str] = ""
    type: Optional[str] = ""
    value: Optional[str] = ""
    ariaLabel: Optional[str] = ""
    dataTestId: Optional[str] = ""
    role: Optional[str] = ""
    title: Optional[str] = ""
    labelText: Optional[str] = ""
    headingContext: Optional[str] = ""
    parentTag: Optional[str] = ""
    parentText: Optional[str] = ""
    siblingText: Optional[str] = ""
    ancestorChain: Optional[str] = ""
    domDepth: Optional[float] = 0.0


class HealRequest(_BaseSafeModel):
    old: OldElement
    candidates: List[Candidate]


class HealResponse(_BaseSafeModel):
    healed_xpath: Optional[str]
    confidence: float
    decision: str


# -------------------------
# Helpers
# -------------------------
LIT_RE = re.compile(r"'([^']+)'|\"([^\"]+)\"")
XPATH_TOKEN_RE = re.compile(r"[A-Za-z0-9_-]+")


def norm(s: Optional[str]) -> str:
    s = (s or "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join([t for t in s.split() if t]).strip()


def safe_idx(v: Optional[int]) -> int:
    try:
        return int(v) if v is not None else 0
    except Exception:
        return 0


def safe_float(v: Optional[float]) -> float:
    try:
        return float(v) if v is not None else 0.0
    except Exception:
        return 0.0


def safe_join(parts: List[Optional[str]]) -> str:
    return " ".join([str(p).strip() for p in parts if p and str(p).strip()])


def seq_sim(a: Optional[str], b: Optional[str]) -> float:
    a = norm(a)
    b = norm(b)
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return float(SequenceMatcher(None, a, b).ratio())


def token_set(s: Optional[str]) -> set[str]:
    return {t for t in norm(s).split() if len(t) >= 2}


def token_overlap(a: Optional[str], b: Optional[str]) -> float:
    ta = token_set(a)
    tb = token_set(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def any_token_overlap(a: Optional[str], b: Optional[str]) -> int:
    return int(len(token_set(a) & token_set(b)) > 0)


def xpath_tokens(xpath: Optional[str]) -> set[str]:
    if not xpath:
        return set()
    toks = [norm(t) for t in XPATH_TOKEN_RE.findall(xpath)]
    return {t for t in toks if t and len(t) >= 2}


def xpath_token_sim(a: Optional[str], b: Optional[str]) -> float:
    ta = xpath_tokens(a)
    tb = xpath_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def extract_xpath_literals(xpath: Optional[str]) -> List[str]:
    if not xpath:
        return []
    lits = []
    for m in LIT_RE.finditer(xpath):
        lit = (m.group(1) or m.group(2) or "").strip()
        lit = norm(lit)
        if lit:
            lits.append(lit)
    seen = set()
    out = []
    for x in lits:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def jaccard_tokens(a: Optional[str], b: Optional[str]) -> float:
    ta = set(norm(a).split())
    tb = set(norm(b).split())
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def class_jaccard(a: Optional[str], b: Optional[str]) -> float:
    ta = {x for x in norm(a).split() if x}
    tb = {x for x in norm(b).split() if x}
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def semantic_text_old(old: OldElement) -> str:
    lits = extract_xpath_literals(old.xpath)
    return norm(safe_join([
        old.text, old.intent, old.value, old.ariaLabel, old.placeholder,
        old.dataTestId, old.name, old.id, " ".join(lits) if lits else ""
    ]))


def semantic_text_candidate(c: Candidate) -> str:
    return norm(safe_join([
        c.text, c.value, c.ariaLabel, c.placeholder,
        c.dataTestId, c.name, c.id
    ]))


def best_attr_match(lits: List[str], fields: List[Optional[str]]) -> dict:
    fields_n = [norm(x) for x in fields if x]
    if not lits or not fields_n:
        return {
            "attr_exact_any": 0,
            "attr_substr_any": 0,
            "best_attr_overlap": 0.0,
            "best_attr_len_diff": 999.0,
            "best_attr_seqsim": 0.0,
        }

    exact_any = 0
    substr_any = 0
    best_overlap = 0.0
    best_len_diff = 999.0
    best_seqsim = 0.0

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
            best_seqsim = max(best_seqsim, seq_sim(lit, f))

    return {
        "attr_exact_any": exact_any,
        "attr_substr_any": substr_any,
        "best_attr_overlap": float(best_overlap),
        "best_attr_len_diff": float(best_len_diff),
        "best_attr_seqsim": float(best_seqsim),
    }


def emb_sim(a_text: str, b_text: str) -> float:
    a_use = a_text if a_text else "unknown"
    b_use = b_text if b_text else "unknown"
    emb = sbert.encode([a_use, b_use], normalize_embeddings=True)
    return float(np.dot(emb[0], emb[1]))


def build_feature_rows(old: OldElement, candidates: List[Candidate]) -> List[dict]:
    old_text = norm(old.text)
    old_sem = semantic_text_old(old)
    old_tag = norm(old.tag)
    old_idx = safe_idx(old.idx)
    old_xpath = old.xpath or ""
    old_lits = extract_xpath_literals(old.xpath)
    old_intent = norm(old.intent)

    # batch semantic embeddings
    old_emb_text = old_sem if old_sem else "unknown"
    cand_sem_texts = [semantic_text_candidate(c) or "unknown" for c in candidates]
    emb_batch = sbert.encode([old_emb_text] + cand_sem_texts, normalize_embeddings=True)
    old_emb = emb_batch[0]
    cand_embs = emb_batch[1:]

    rows = []
    for i, c in enumerate(candidates):
        new_text = semantic_text_candidate(c)
        new_tag = norm(c.tag)
        c_idx = safe_idx(c.idx)
        new_xpath = c.xpath or ""
        new_emb = cand_embs[i]

        cand_fields = [
            c.id, c.name, c.className, c.placeholder, c.type,
            c.value, c.ariaLabel, c.dataTestId, c.role, c.title, c.labelText
        ]
        cand_attr_blob = norm(" ".join([x for x in cand_fields if x]))

        attr_feat = best_attr_match(old_lits, cand_fields)

        row = {
            # baseline
            "idx_distance": abs(c_idx - old_idx),
            "len_diff": abs(len(old_text) - len(new_text)),
            "text_exact": int(old_text == new_text and old_text != ""),
            "text_substr": int(old_text != "" and new_text != "" and (old_text in new_text or new_text in old_text)),
            "old_text_empty": int(old_text == ""),
            "new_text_empty": int(new_text == ""),

            # semantic
            "semantic_sim": float(np.dot(old_emb, new_emb)),
            "text_seqsim": seq_sim(old_sem, new_text),
            "text_token_overlap": any_token_overlap(old_sem, new_text),

            # structural / tag
            "tag_match": int(old_tag != "" and old_tag == new_tag),
            "depth_diff": abs(safe_float(old.domDepth) - safe_float(c.domDepth)),
            "parent_tag_match": int(norm(old.parentTag) != "" and norm(old.parentTag) == norm(c.parentTag)),
            "parent_text_sim": emb_sim(norm(old.parentText), norm(c.parentText)),
            "sibling_text_sim": emb_sim(norm(old.siblingText), norm(c.siblingText)),

            # direct attribute / id / aria
            "id_match": int(bool(norm(old.id)) and norm(old.id) == norm(c.id) or any(norm(c.id) == lit for lit in old_lits if lit)),
            "class_jaccard": class_jaccard(old.className, c.className),
            "aria_match": int(bool(norm(old.ariaLabel)) and norm(old.ariaLabel) == norm(c.ariaLabel) or any(norm(c.ariaLabel) == lit for lit in old_lits if lit)),
            "xpath_token_sim": xpath_token_sim(old_xpath, new_xpath),
            "xpath_len_diff": float(abs(len(old_xpath) - len(new_xpath))),

            # attribute matching derived from xpath literals
            "attr_exact_any": attr_feat["attr_exact_any"],
            "attr_substr_any": attr_feat["attr_substr_any"],
            "best_attr_overlap": attr_feat["best_attr_overlap"],
            "best_attr_len_diff": attr_feat["best_attr_len_diff"],
            "best_attr_seqsim": attr_feat["best_attr_seqsim"],

            # intent / attribute blob
            "intent_in_attrs": int(bool(old_intent) and old_intent in cand_attr_blob),
            "intent_attr_overlap": token_overlap(old_intent, cand_attr_blob) if old_intent else 0.0,
            "attr_blob_seqsim": seq_sim(old_sem, cand_attr_blob),
            "attr_blob_token_overlap": token_overlap(old_sem, cand_attr_blob),

            # helper signals
            "old_literal_in_text": int(any(lit in new_text for lit in old_lits if lit)),
            "value_present": int(bool(c.value)),
            "candidate_has_login_like_attr": int(
                "login" in cand_attr_blob or "signin" in cand_attr_blob or "sign in" in cand_attr_blob
            ),
            "value_match": int(bool(norm(old.value)) and norm(old.value) == norm(c.value) or any(norm(c.value) == lit for lit in old_lits if lit)),
            "placeholder_match": int(bool(norm(old.placeholder)) and norm(old.placeholder) == norm(c.placeholder) or any(norm(c.placeholder) == lit for lit in old_lits if lit)),

            # richer optional fields
            "role_match": int(bool(norm(old.role)) and norm(old.role) == norm(c.role)),
            "type_match": int(bool(norm(old.type)) and norm(old.type) == norm(c.type)),
            "label_seqsim": seq_sim(old.labelText, c.labelText),
            "aria_seqsim": seq_sim(old.ariaLabel, c.ariaLabel),
            "placeholder_seqsim": seq_sim(old.placeholder, c.placeholder),
            "title_seqsim": seq_sim(old.title, c.title),
            "id_seqsim": seq_sim(old.id, c.id),
            "name_seqsim": seq_sim(old.name, c.name),
            "ancestor_jaccard": jaccard_tokens(old.ancestorChain, c.ancestorChain),
            "heading_seqsim": seq_sim(old.headingContext, c.headingContext),
        }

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
        "tau_margin": TAU_MARGIN,
        "model_path": str(MODEL_PATH),
        "config_path": str(CFG_PATH),
    }


@app.post("/heal", response_model=HealResponse)
def heal(req: HealRequest):
    try:
        if not req.candidates:
            logger.info("No candidates received for old_xpath=%s", req.old.xpath)
            return HealResponse(healed_xpath=None, confidence=0.0, decision="manual_review")

        feat_rows = build_feature_rows(req.old, req.candidates)
        X = np.array([[r[f] for f in FEATURES] for r in feat_rows], dtype=float)
        X = np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)

        if X.shape[1] != len(FEATURES):
            logger.error("Feature shape mismatch: X has %d columns, FEATURES has %d", X.shape[1], len(FEATURES))
            return HealResponse(healed_xpath=None, confidence=0.0, decision="manual_review")

        scores = model.predict(X)
        if len(scores) == 0:
            logger.warning("Model returned no scores for old_xpath=%s", req.old.xpath)
            return HealResponse(healed_xpath=None, confidence=0.0, decision="manual_review")

        order = np.argsort(scores)[::-1]
        best_i = int(order[0])
        best_cand = req.candidates[best_i]

        s1 = float(scores[best_i])
        s2 = float(scores[order[1]]) if len(order) > 1 else s1
        margin = float(s1 - s2)

        logger.info("Heal result old_xpath=%s best_xpath=%s margin=%.6f top1=%.6f top2=%.6f", req.old.xpath, best_cand.xpath, margin, s1, s2)

        decision = "auto_heal" if margin >= TAU_MARGIN else "manual_review"

        return HealResponse(
            healed_xpath=best_cand.xpath,
            confidence=margin,
            decision=decision
        )

    except Exception:
        logger.exception("Heal API failed for old_xpath=%s", req.old.xpath if req and req.old else "")
        return HealResponse(healed_xpath=None, confidence=0.0, decision="manual_review")
