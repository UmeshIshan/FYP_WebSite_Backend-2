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

# Sets up a logger so we can see what the API is doing in the terminal.
# Every log message will show the time, level (INFO/ERROR), and the message.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)
logger = logging.getLogger("repath-ml")

# Load the trained ML model and config
ART = Path(__file__).parent / "artifacts"
MODEL_PATH = ART / "lgb_ranker.txt"
CFG_PATH   = ART / "config.pkl"

# Stop the app from starting if either file is missing
if not MODEL_PATH.exists():
    raise FileNotFoundError(f"Model not found: {MODEL_PATH}")
if not CFG_PATH.exists():
    raise FileNotFoundError(f"Config not found: {CFG_PATH}")

# Load the trained LightGBM model from disk
model = lgb.Booster(model_file=str(MODEL_PATH))

# Load the config file which contains the list of feature names and the confidence threshold
cfg   = joblib.load(CFG_PATH)

# Get the list of features the model expects
FEATURES   = cfg.get("ALL_FEATURES", cfg.get("FEATURES", []))
TAU_MARGIN = float(os.getenv("TAU_MARGIN_OVERRIDE", cfg.get("tau_margin", 0.0)))

# Log what was loaded so we can confirm the right files are being used
logger.info("Loaded model  : %s", MODEL_PATH)
logger.info("Loaded config : %s", CFG_PATH)
logger.info("Feature count : %d", len(FEATURES))
logger.info("Tau margin    : %.6f", TAU_MARGIN)

#Load the sentence transformer model used to compare element text using AI embeddings
sbert = SentenceTransformer("all-MiniLM-L6-v2")

# Create the FastAPI application
app = FastAPI(title="RePath XPath Healer API")


# API Request / Response Schemas
class _Base(BaseModel):
    class Config:
        extra = "ignore"


# Represents the broken element — the one whose XPath no longer works
# Contains all attributes we recorded when the element was originally found
class OldElement(_Base):
    text:           Optional[str]   = ""   # Visible text of the element
    tag:            Optional[str]   = ""   # HTML tag e.g. button, input, div
    xpath:          Optional[str]   = ""   # The original XPath that is now broken
    intent:         Optional[str]   = ""   # What this element was supposed to do
    idx:            Optional[int]   = 0    # Position among similar elements on the page
    id:             Optional[str]   = ""   # HTML id attribute
    name:           Optional[str]   = ""   # HTML name attribute
    className:      Optional[str]   = ""   # CSS class names
    placeholder:    Optional[str]   = ""   # Placeholder text for input fields
    type:           Optional[str]   = ""   # Input type e.g. text, password, submit
    value:          Optional[str]   = ""   # Current value of the element
    ariaLabel:      Optional[str]   = ""   # Accessibility label
    dataTestId:     Optional[str]   = ""   # Test automation ID set by developers
    role:           Optional[str]   = ""   # ARIA role e.g. button, checkbox
    title:          Optional[str]   = ""   # Tooltip text
    labelText:      Optional[str]   = ""   # Text of the associated form label
    headingContext: Optional[str]   = ""   # Nearest heading above the element
    parentTag:      Optional[str]   = ""   # HTML tag of the parent element
    parentText:     Optional[str]   = ""   # Text content of the parent element
    siblingText:    Optional[str]   = ""   # Text of nearby sibling elements
    childText:      Optional[str]   = ""   # Text inside child elements
    contextText:    Optional[str]   = ""   # Surrounding text context
    nearbyText:     Optional[str]   = ""   # Text from nearby elements on the page
    ancestorChain:  Optional[str]   = ""   # Chain of parent tags up the DOM tree
    domDepth:       Optional[float] = 0.0  # How deep this element is in the page structure
    isVisible:      Optional[bool]  = True # Whether the element was visible on screen
    isEnabled:      Optional[bool]  = True # Whether the element was enabled/interactive
    bboxX:          Optional[float] = 0.0  # Screen position and size (bounding box)
    bboxY:          Optional[float] = 0.0
    bboxW:          Optional[float] = 0.0
    bboxH:          Optional[float] = 0.0


# Represents one possible replacement element found on the current page
# The model ranks all candidates and picks the best one
class Candidate(_Base):
    xpath:          str              # The XPath for this candidate element (required)
    text:           Optional[str]   = ""
    tag:            Optional[str]   = ""
    idx:            Optional[int]   = 0
    id:             Optional[str]   = ""
    name:           Optional[str]   = ""
    className:      Optional[str]   = ""
    placeholder:    Optional[str]   = ""
    type:           Optional[str]   = ""
    value:          Optional[str]   = ""
    ariaLabel:      Optional[str]   = ""
    dataTestId:     Optional[str]   = ""
    role:           Optional[str]   = ""
    title:          Optional[str]   = ""
    labelText:      Optional[str]   = ""
    headingContext: Optional[str]   = ""
    parentTag:      Optional[str]   = ""
    parentText:     Optional[str]   = ""
    siblingText:    Optional[str]   = ""
    childText:      Optional[str]   = ""
    contextText:    Optional[str]   = ""
    siblingBefore:  Optional[str]   = ""   # Element directly before this one
    siblingAfter:   Optional[str]   = ""   # Element directly after this one
    nearbyText:     Optional[str]   = ""
    ancestorChain:  Optional[str]   = ""
    domDepth:       Optional[float] = 0.0
    isVisible:      Optional[bool]  = True
    isEnabled:      Optional[bool]  = True
    bboxX:          Optional[float] = 0.0
    bboxY:          Optional[float] = 0.0
    bboxW:          Optional[float] = 0.0
    bboxH:          Optional[float] = 0.0

# What the frontend/Java sends to this API
class HealRequest(_Base):
    old:        OldElement       # The element that could no longer be found
    candidates: List[Candidate]  # All elements on the current page that could be the match


class HealResponse(_Base):
    healed_xpath: Optional[str]  # The XPath model recommend using instead
    confidence:   float          # How much better the best match was vs the second best
    decision:     str            # Either "auto_heal" (confident) or "manual_review" (not sure)



# Helper / Utility Functions

# Regex to find string literals inside XPath expressions
LIT_RE       = re.compile(r"'([^']+)'|\"([^\"]+)\"")
# Regex to extract word tokens from XPaths
XPATH_TOK_RE = re.compile(r"[A-Za-z0-9_-]+")

# Cleans up a string so two strings can be fairly compared.
# Removes special characters, extra spaces, and makes everything lowercase.
def norm(s: Optional[str]) -> str:
    s = (s or "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split()).strip()

# Used when reading element attributes that might be missing.
def safe_int(v) -> int:
    try: return int(v) if v is not None else 0
    except: return 0

# Used when reading bounding box coordinates that might be missing.
def safe_float(v) -> float:
    try: return float(v) if v is not None else 0.0
    except: return 0.0

# Measures how similar two strings are character by character.
def seq_sim(a: Optional[str], b: Optional[str]) -> float:
    a, b = norm(a), norm(b)
    if not a and not b: return 1.0
    if not a or not b:  return 0.0
    return float(SequenceMatcher(None, a, b).ratio())


def token_set(s: Optional[str]) -> set:
    return {t for t in norm(s).split() if len(t) >= 2}

# Measures how much word overlap there is between two strings.
def jaccard(a: Optional[str], b: Optional[str]) -> float:
    ta, tb = token_set(a), token_set(b)
    if not ta or not tb: return 0.0
    return len(ta & tb) / len(ta | tb)

# Checks if two strings share at least one word in common.
def any_token_overlap(a: Optional[str], b: Optional[str]) -> int:
    return int(bool(token_set(a) & token_set(b)))

# Compares two XPath strings by the words they contain.
def xpath_token_sim(a: Optional[str], b: Optional[str]) -> float:
    def xt(s):
        if not s: return set()
        return {norm(t) for t in XPATH_TOK_RE.findall(s) if len(norm(t)) >= 2}
    ta, tb = xt(a), xt(b)
    if not ta or not tb: return 0.0
    return len(ta & tb) / len(ta | tb)

# Compares the CSS class names of two elements.
# Elements often keep some of their class names even when the page changes
def class_jaccard(a: Optional[str], b: Optional[str]) -> float:
    ta = {x for x in norm(a).split() if x}
    tb = {x for x in norm(b).split() if x}
    if not ta or not tb: return 0.0
    return len(ta & tb) / len(ta | tb)

# Pulls out the string values written inside an XPath expression.
def extract_xpath_literals(xpath: Optional[str]) -> List[str]:
    if not xpath: return []
    seen, out = set(), []
    for m in LIT_RE.finditer(xpath):
        lit = norm((m.group(1) or m.group(2) or "").strip())
        if lit and lit not in seen:
            seen.add(lit); out.append(lit)
    return out

# Builds a single combined text string that represents the broken element.
def sem_text_old(old: OldElement) -> str:
    lits = extract_xpath_literals(old.xpath)
    # Collect all text-like attributes from the old element
    parts = [old.text, old.intent, old.value, old.ariaLabel,
             old.placeholder, old.dataTestId, old.name, old.id]
    if lits: parts.append(" ".join(lits))
    return norm(" ".join(p for p in parts if p))


def sem_text_cand(c: Candidate) -> str:
    # Use dataTestId/id/name as primary — they are specific per element.
    primary = c.dataTestId or c.id or c.name
    if primary:
        t = norm(primary)
        parts = [primary]
        for extra in [c.ariaLabel, c.placeholder]:
            en = norm(extra)
            if en and en not in t:
                parts.append(extra)
        return norm(" ".join(p for p in parts if p))
    else:
        # No stable attribute — extract innerText from Java text field
        raw = c.text or ""
        inner = raw.split("    ")[0].strip() if "    " in raw else raw.strip()
        parts = [inner, c.ariaLabel, c.placeholder]
        return norm(" ".join(p for p in parts if p))

# Computes how similar two elements are based on their position and size on screen.
def geo_features(ox, oy, ow, oh, cx, cy, cw, ch) -> dict:
    has = ow > 0 and oh > 0 and cw > 0 and ch > 0
    if not has:
        return {"geo_iou": 0.0, "geo_center_dist": 0.0, "geo_size_ratio": 0.0,
                "bbox_dx": 0.0, "bbox_dy": 0.0, "bbox_area_ratio": 0.0}
    cx_o = ox + ow / 2;  cy_o = oy + oh / 2
    cx_c = cx + cw / 2;  cy_c = cy + ch / 2
    dist  = float(np.sqrt((cx_o - cx_c)**2 + (cy_o - cy_c)**2))
    iw    = max(0, min(ox+ow, cx+cw) - max(ox, cx))
    ih    = max(0, min(oy+oh, cy+ch) - max(oy, cy))
    inter = iw * ih
    union = ow*oh + cw*ch - inter + 1e-6
    iou   = float(np.clip(inter / union, 0, 1))
    size_ratio = float(np.log1p((ow*oh) / (cw*ch + 1e-6)))
    area_ratio = float((ow*oh) / (cw*ch + 1e-6))
    return {
        "geo_iou"        : iou,
        "geo_center_dist": dist,
        "geo_size_ratio" : size_ratio,
        "bbox_dx"        : float(abs(ox - cx)),
        "bbox_dy"        : float(abs(oy - cy)),
        "bbox_area_ratio": float(np.clip(area_ratio, 0, 100)),
    }


# Checks if every word in the old attribute value also appears in the candidate attribute value.
def token_subset(old_val: Optional[str], cand_val: Optional[str]) -> int:
    """1 if ALL tokens of old_val are present in cand_val (after norm).
    Directly captures attr-drift: 'backpack' is subset of 'add-to-cart-sauce-labs-backpack'.
    This is rank #11-14 in the trained model — critical for attr-drift healing.
    """
    ot = set(norm(old_val).split())
    ct = set(norm(cand_val).split())
    if not ot:
        return 0
    return int(ot.issubset(ct))

# Builds the feature table that the ML model uses to rank candidates.
# The model was trained on these same features, so the order and names must match exactly.
def build_feature_rows(old: OldElement, candidates: List[Candidate]) -> List[dict]:
    
    # Normalise text fields of the old (broken) element
    old_text   = norm(old.text)
    old_sem    = sem_text_old(old)
    old_tag    = norm(old.tag)
    old_idx    = safe_int(old.idx)
    old_lits   = extract_xpath_literals(old.xpath)
    n_cands    = len(candidates)

    # Prepare semantic text for all elements — used for AI embedding comparison
    old_emb_txt   = old_sem or "unknown"
    cand_sem_txts = [sem_text_cand(c) or "unknown" for c in candidates]

    # Normalise contextual text fields for old and all candidates
    old_parent_txt  = norm(old.parentText)
    old_sibling_txt = norm(old.siblingText)
    old_child_txt   = norm(old.childText)
    old_ctx_txt     = norm(old.contextText)

    cand_parent_txts  = [norm(c.parentText)  for c in candidates]
    cand_sibling_txts = [norm(c.siblingText) for c in candidates]
    cand_child_txts   = [norm(c.childText)   for c in candidates]
    cand_ctx_txts     = [norm(c.contextText) for c in candidates]

    # Collect all unique text strings and encode them all in one batch
    all_texts = (
        [old_emb_txt] + cand_sem_txts +
        [old_parent_txt, old_sibling_txt, old_child_txt, old_ctx_txt] +
        cand_parent_txts + cand_sibling_txts + cand_child_txts + cand_ctx_txts
    )
    unique_texts = list(dict.fromkeys(t if t else "unknown" for t in all_texts))

    # Use the sentence transformer (SBERT) to convert text into AI embedding vectors
    emb_map = dict(zip(unique_texts,
                       sbert.encode(unique_texts, normalize_embeddings=True)))

    def get_emb(t):
        return emb_map.get(t if t else "unknown", emb_map.get("unknown"))

     # Get the AI embedding vectors for the old element and its context
    old_emb         = get_emb(old_emb_txt)
    old_parent_emb  = get_emb(old_parent_txt)
    old_sibling_emb = get_emb(old_sibling_txt)
    old_child_emb   = get_emb(old_child_txt)
    old_ctx_emb     = get_emb(old_ctx_txt)

    # Pre-compute text similarity scores for all candidates at once
    cand_seqsims = [seq_sim(old_sem, sem_text_cand(c)) for c in candidates]

    # Rank candidates by text similarity — the most text-similar gets rank 1
    order = np.argsort(cand_seqsims)[::-1]
    ranks = np.empty(n_cands, dtype=int)
    for rank, idx in enumerate(order, 1):
        ranks[idx] = rank

     # Build one feature row per candidate
    rows = []
    for i, c in enumerate(candidates):
        new_text = sem_text_cand(c)
        new_tag  = norm(c.tag)
        c_idx    = safe_int(c.idx)

        # Get embedding vectors for this candidate and its context
        cand_emb         = get_emb(cand_sem_txts[i])
        cand_parent_emb  = get_emb(cand_parent_txts[i])
        cand_sibling_emb = get_emb(cand_sibling_txts[i])
        cand_child_emb   = get_emb(cand_child_txts[i])
        cand_ctx_emb     = get_emb(cand_ctx_txts[i])

        old_tlen = len(old_text)
        new_tlen = len(new_text)
        max_tlen = max(old_tlen, new_tlen) or 1

        row = {
            # ── Position features ───────────────────────────────────────────
            "idx_distance"          : abs(c_idx - old_idx),                                            # How far apart they are in the DOM list
            "idx_distance_log"      : float(np.log1p(abs(c_idx - old_idx))),                           # Log-scaled version

            # ── Text length features ─────────────────────────────────────────
            "old_text_len"          : old_tlen,
            "new_text_len"          : new_tlen,
            "len_diff"              : abs(old_tlen - new_tlen),                                        # Difference in text length
            "text_len_ratio"        : float(min(old_tlen, new_tlen) / max_tlen),                       # How similar the lengths are

            # ── Text match features ──────────────────────────────────────────
            "text_exact"            : int(old_text == new_text and old_text != ""),                                                 # Texts are identical
            "text_substr"           : int(old_text != "" and new_text != "" and (old_text in new_text or new_text in old_text)),    # One text contains the other
            "old_text_empty"        : int(old_text == ""),                                                                          # Old element had no text
            "new_text_empty"        : int(new_text == ""),                                             # Candidate has no text
            "lev_norm"              : float(1.0 - SequenceMatcher(None, old_text, new_text).ratio()),
            "text_token_overlap"    : any_token_overlap(old_sem, new_text),                            # Share at least one word
            "text_seqsim"           : cand_seqsims[i],     # Character-level text similarity
            "n_candidates"          : n_cands,             # Total number of candidates
            "candidate_rank_by_text": int(ranks[i]),       # Rank of this candidate by text similarity

            # ── AI semantic similarity features ─────────────────────────────
            "semantic_sim"          : float(np.dot(old_emb, cand_emb)),                       # Overall element similarity
            "parent_text_sim"       : float(np.dot(old_parent_emb,  cand_parent_emb)),        # Parent context similarity
            "sibling_text_sim"      : float(np.dot(old_sibling_emb, cand_sibling_emb)),       # Sibling context similarity
            "child_text_sim"        : float(np.dot(old_child_emb,   cand_child_emb)),         # Child content similarity
            "context_text_sim"      : float(np.dot(old_ctx_emb,     cand_ctx_emb)),           # Surrounding text similarity

            # ── Structural features ──────────────────────────────────────────
            "tag_match"             : int(old_tag != "" and old_tag == new_tag),               # Same HTML tag (e.g. both <button>)
            "depth_diff"            : abs(safe_float(old.domDepth) - safe_float(c.domDepth)),  # DOM depth difference
            "parent_tag_match"      : int(norm(old.parentTag) != "" and norm(old.parentTag) == norm(c.parentTag)),  # Same parent tag

             # ── Attribute match features ─────────────────────────────────────
            "id_match"              : int(bool(norm(old.id)) and norm(old.id) == norm(c.id)),   # Exact id match
            "class_jaccard"         : class_jaccard(old.className, c.className),                # CSS class overlap
            "aria_match"            : int(bool(norm(old.ariaLabel)) and norm(old.ariaLabel) == norm(c.ariaLabel)),  # Exact aria-label match
            "xpath_token_sim"       : xpath_token_sim(old.xpath, c.xpath),                      # XPath word overlap
            "xpath_len_diff"        : float(abs(len(old.xpath or "") - len(c.xpath or ""))),    # XPath length difference

             # ── Attribute sequence similarity features ───────────────────────
            "label_seqsim"          : seq_sim(old.labelText,      c.labelText),         # Form label similarity
            "heading_seqsim"        : seq_sim(old.headingContext,  c.headingContext),   # Nearest heading similarity
            "aria_seqsim"           : seq_sim(old.ariaLabel,       c.ariaLabel),        # Aria label similarity
            "placeholder_seqsim"    : seq_sim(old.placeholder,     c.placeholder),      # Placeholder text similarity
            "title_seqsim"          : seq_sim(old.title,           c.title),            # Title attribute similarity
            "id_seqsim"             : seq_sim(old.id,              c.id),               # id attribute similarity
            "name_seqsim"           : seq_sim(old.name,            c.name),             # name attribute similarity

            # ── Context / neighbourhood features ────────────────────────────
            "ancestor_jaccard"      : jaccard(old.ancestorChain,   c.ancestorChain),  # Common ancestor tags
            "parent_seqsim"         : seq_sim(old.parentText,      c.parentText),     # Parent text similarity
            "sibling_before_jaccard": jaccard(old.siblingText,     c.siblingBefore),  # Matches element before
            "sibling_after_jaccard" : jaccard(old.siblingText,     c.siblingAfter),   # Matches element after
            "nearby_jaccard"        : jaccard(old.nearbyText,      c.nearbyText),     # Nearby text overlap

            # ── Element state features ───────────────────────────────────────
            "role_match"            : int(bool(norm(old.role))  and norm(old.role)  == norm(c.role)),   # Same ARIA role
            "type_match"            : int(bool(norm(old.type))  and norm(old.type)  == norm(c.type)),   # Same input type
            "visible_match"         : int(bool(old.isVisible) == bool(c.isVisible)),  # Same visibility
            "enabled_match"         : int(bool(old.isEnabled) == bool(c.isEnabled)),  # Same enabled state
            "dom_depth_diff"        : abs(safe_float(old.domDepth) - safe_float(c.domDepth)),  # DOM depth difference

            # ── Screen position / geometry features ──────────────────────────
            **geo_features(
                safe_float(old.bboxX), safe_float(old.bboxY),
                safe_float(old.bboxW), safe_float(old.bboxH),
                safe_float(c.bboxX),   safe_float(c.bboxY),
                safe_float(c.bboxW),   safe_float(c.bboxH),
            ),
            # ── NEW: attribute subset features (rank #11, #14 in model) ──────
            # token_subset=1 when all tokens of old attr are in candidate attr.
            # Directly captures attr-drift healing:
            #   old.id='backpack' → candidate.id='add-to-cart-sauce-labs-backpack'
            #   token_subset('backpack', 'add-to-cart-sauce-labs-backpack') = 1
            "id_subset"         : token_subset(old.id,        c.id),
            "dataTestId_subset" : token_subset(old.dataTestId, c.dataTestId),
            "attr_subset_any"   : int(
                bool(token_subset(old.id,        c.id)) or
                bool(token_subset(old.dataTestId, c.dataTestId)) or
                bool(token_subset(old.name,       c.name))
            ),
        }

        for f in FEATURES:
            row.setdefault(f, 0.0)

        rows.append(row)

    return rows


# API Endpoints
# Used to verify the API is running and the correct model is loaded.
@app.get("/health")
def health():
    return {
        "status"      : "ok",
        "feature_count": len(FEATURES),
        "tau_margin"  : TAU_MARGIN,
        "model_path"  : str(MODEL_PATH),
    }

# The main healing endpoint — takes a broken XPath and a list of candidates, and returns the best replacement XPath.
@app.post("/heal", response_model=HealResponse)
def heal(req: HealRequest):
    try:
        # No candidates at all. nothing to heal with
        if not req.candidates:
            logger.info("No candidates for old_xpath=%s", req.old.xpath)
            return HealResponse(healed_xpath=None, confidence=0.0, decision="manual_review")

        # Only one candidate, must be it, return it with full confidence
        if len(req.candidates) == 1:
            logger.info(
                "Single candidate shortcut: old=%s best=%s",
                req.old.xpath, req.candidates[0].xpath
            )
            return HealResponse(
                healed_xpath=req.candidates[0].xpath,
                confidence=1.0,
                decision="auto_heal",
            )

        # Build feature rows for all candidates
        feat_rows = build_feature_rows(req.old, req.candidates)
        # Convert feature rows to a numpy matrix the model can process
        X = np.array([[r.get(f, 0.0) for f in FEATURES] for r in feat_rows], dtype=float)
        X = np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)

        # make sure the number of features matches what the model expects
        if X.shape[1] != len(FEATURES):
            logger.error("Feature shape mismatch: got %d expected %d", X.shape[1], len(FEATURES))
            return HealResponse(healed_xpath=None, confidence=0.0, decision="manual_review")

        # Run the model — returns a relevance score for each candidate
        scores = model.predict(X)
        if len(scores) == 0:
            return HealResponse(healed_xpath=None, confidence=0.0, decision="manual_review")

        # Find the candidate with the highest score
        order  = np.argsort(scores)[::-1]
        best_i = int(order[0])
        best   = req.candidates[best_i]

        # Calculate the margin between 1st and 2nd place scores
        s1     = float(scores[best_i])
        s2     = float(scores[order[1]]) if len(order) > 1 else s1
        margin = float(s1 - s2)

        logger.info(
            "heal old=%s best=%s margin=%.6f s1=%.4f s2=%.4f",
            req.old.xpath, best.xpath, margin, s1, s2
        )

        # If the margin is too small the two candidates are too similar do not heal
        decision = "auto_heal" if margin >= TAU_MARGIN else "manual_review"

        return HealResponse(
            healed_xpath=best.xpath,
            confidence=margin,
            decision=decision,
        )

    except Exception:
        logger.exception("Heal failed for old_xpath=%s", getattr(getattr(req, "old", None), "xpath", ""))
        return HealResponse(healed_xpath=None, confidence=0.0, decision="manual_review")
