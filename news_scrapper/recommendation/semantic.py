"""Optional lazy MiniLM affinity for private recommendation behavior."""

from __future__ import annotations

import threading
from collections import OrderedDict
from functools import lru_cache
from typing import Any


_model = None
_model_failed = False
_lock = threading.RLock()


def _load_model():
    global _model, _model_failed
    if _model is not None or _model_failed:
        return _model
    with _lock:
        if _model is not None or _model_failed:
            return _model
        try:
            from sentence_transformers import SentenceTransformer
            from core.settings import model_path

            path = model_path("all-MiniLM-L6-v2", "local_miniLM_model")
            if not path.is_dir():
                raise FileNotFoundError("Local MiniLM model directory not found")
            _model = SentenceTransformer(str(path), local_files_only=True)
        except Exception as error:
            _model_failed = True
            print(
                f"[FOR YOU] Semantic affinity unavailable; exact V1 scoring remains active: {error}",
                flush=True,
            )
    return _model


@lru_cache(maxsize=4096)
def _embedding(text: str):
    model = _load_model()
    if model is None or not text:
        return None
    try:
        with _lock:
            return model.encode(text, normalize_embeddings=True)
    except Exception:
        return None


def _similarity(left: str, right: str) -> float:
    left_vector = _embedding(left[:4000])
    right_vector = _embedding(right[:4000])
    if left_vector is None or right_vector is None:
        return 0.0
    try:
        return max(0.0, min(1.0, float(left_vector @ right_vector)))
    except Exception:
        return 0.0


def semantic_similarity(left: str, right: str) -> float:
    """Public bounded similarity helper for private followed-story threads."""

    return _similarity(str(left or ""), str(right or ""))


def semantic_affinity(article_text: str, events: list[dict[str, Any]]) -> tuple[float, float]:
    positives = []
    negatives = []
    for event in events[-80:]:
        detail = event.get("detail") if isinstance(event.get("detail"), dict) else {}
        title = str(detail.get("title") or "").strip()
        if not title:
            continue
        action = str(event.get("action") or "")
        if action in {"save", "select", "interested", "dossier_dwell", "source_open"}:
            positives.append(title)
        elif action in {"hide", "not_interested", "less_like_this"}:
            negatives.append(title)
    positive = max((_similarity(article_text, value) for value in positives), default=0.0)
    negative = max((_similarity(article_text, value) for value in negatives), default=0.0)
    return positive, negative


# Candidate embeddings contain shared article text only; private anchor vectors
# are request-local. Bounded shared cache and one non-blocking inference lane.
_v2_vectors = OrderedDict()


def semantic_scores(texts, anchors):
    if not texts or not anchors or not _lock.acquire(blocking=False):
        return None
    try:
        model = _load_model()
        if model is None:
            return None
        texts = [str(t)[:2000] for t in texts[:96]]
        missing = list(dict.fromkeys(t for t in texts if t not in _v2_vectors))
        if missing:
            vectors = model.encode(missing, batch_size=16, normalize_embeddings=True,
                                   show_progress_bar=False)
            for text, vector in zip(missing,vectors):
                _v2_vectors[text] = vector
            while len(_v2_vectors)>2048:
                _v2_vectors.popitem(last=False)
        vectors = []
        for text in texts:
            vectors.append(_v2_vectors[text])
            _v2_vectors.move_to_end(text)
        anchors = anchors[:8]
        av = model.encode([title[:500] for _,_,title in anchors], batch_size=8,
                          normalize_embeddings=True, show_progress_bar=False)
        result=[]
        for vector in vectors:
            pos=neg=0.0
            for (direction,weight,_),anchor in zip(anchors,av):
                similarity=max(0.0,min(1.0,(float(vector @ anchor)-.30)/.70))
                similarity *= min(1.0,weight/2)
                if direction>0:
                    pos=max(pos,similarity)
                else:
                    neg=max(neg,similarity)
            result.append((pos,neg))
        return result
    except Exception:
        # Model failure must not prevent an otherwise valid feed from loading.
        return None
    finally:
        _lock.release()
