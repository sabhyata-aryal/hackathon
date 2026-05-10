"""
GPT-2 perplexity-based heuristic for "AI vs human" text (hackathon / demo).

Lower perplexity means the language model predicts the next tokens more easily;
machine-generated text often (not always) scores lower under the same LM.
Thresholds are tunable and not forensic-grade.
"""
from __future__ import annotations

import logging
import math
import os
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# Lazy singletons so the model loads once per process (important for Django).
_MODEL = None
_TOKENIZER = None
_DEVICE = None

# Tunable thresholds on *mean* perplexity (GPT-2 on CPU/GPU). Adjust after calibration.
DEFAULT_PERPLEXITY_AI_MAX = float(os.environ.get("AI_DETECTION_PPL_AI_MAX", "42"))
DEFAULT_PERPLEXITY_HUMAN_MIN = float(os.environ.get("AI_DETECTION_PPL_HUMAN_MIN", "58"))

# Chunk size in tokens (GPT-2 context is 1024; stay below for headroom)
DEFAULT_CHUNK_TOKENS = int(os.environ.get("AI_DETECTION_CHUNK_TOKENS", "512"))
MIN_CHUNK_TOKENS = 8


def _get_torch_device():
    import torch

    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def _load_model():
    global _MODEL, _TOKENIZER, _DEVICE
    if _MODEL is not None:
        return _MODEL, _TOKENIZER, _DEVICE

    import torch
    from transformers import GPT2LMHeadModel, GPT2TokenizerFast

    model_name = os.environ.get("GPT2_MODEL_NAME", "gpt2")
    _DEVICE = _get_torch_device()
    _TOKENIZER = GPT2TokenizerFast.from_pretrained(model_name)
    _MODEL = GPT2LMHeadModel.from_pretrained(model_name)
    _MODEL.eval()
    _MODEL.to(_DEVICE)
    return _MODEL, _TOKENIZER, _DEVICE


def _token_id_chunks(
    text: str, tokenizer, chunk_tokens: int
) -> List[List[int]]:
    """Split text into non-overlapping token-id chunks for long documents."""
    ids = tokenizer.encode(text)
    if not ids:
        return []
    chunks: List[List[int]] = []
    for i in range(0, len(ids), chunk_tokens):
        chunk = ids[i : i + chunk_tokens]
        if len(chunk) < MIN_CHUNK_TOKENS:
            if chunks:
                chunks[-1] = chunks[-1] + chunk
            elif chunk:
                chunks.append(chunk)
            break
        chunks.append(chunk)
    return chunks


def _aggregate_perplexity(
    text: str,
    model,
    tokenizer,
    device,
    chunk_tokens: int,
) -> Tuple[float, int, int]:
    """
    Weighted mean NLL across token chunks → single perplexity.

    Returns (perplexity, total_predicted_tokens, num_chunks).
    """
    import torch

    chunks = _token_id_chunks(text, tokenizer, chunk_tokens)
    if not chunks:
        return 0.0, 0, 0

    total_nll = 0.0
    total_tokens = 0

    with torch.no_grad():
        for chunk_ids in chunks:
            input_ids = torch.tensor([chunk_ids], device=device)
            if input_ids.size(1) < 2:
                continue
            outputs = model(input_ids, labels=input_ids)
            n_tokens = input_ids.size(1) - 1
            if n_tokens <= 0:
                continue
            chunk_nll = outputs.loss.item() * n_tokens
            total_nll += chunk_nll
            total_tokens += n_tokens

    if total_tokens == 0:
        return 0.0, 0, len(chunks)

    mean_nll = total_nll / total_tokens
    return math.exp(mean_nll), total_tokens, len(chunks)


def _perplexity_to_ai_probability(
    perplexity: float, p_ai: float, p_human: float
) -> float:
    """Map perplexity to a 0-100 'AI-like' score (heuristic, not calibrated)."""
    if p_human <= p_ai:
        return 50.0
    if perplexity <= p_ai:
        return min(100.0, 85.0 + (p_ai - perplexity) * 0.5)
    if perplexity >= p_human:
        return max(0.0, 15.0 - (perplexity - p_human) * 0.3)
    # linear between p_ai and p_human: 85 -> 15
    t = (perplexity - p_ai) / (p_human - p_ai)
    return round(85.0 * (1 - t) + 15.0 * t, 1)


def _classify(
    perplexity: float, p_ai: float, p_human: float
) -> str:
    if perplexity <= p_ai:
        return "Likely AI Generated"
    if perplexity >= p_human:
        return "Likely Human Written"
    return "Uncertain"


def detect_ai_generated(
    text: str,
    *,
    perplexity_ai_max: Optional[float] = None,
    perplexity_human_min: Optional[float] = None,
    chunk_tokens: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Score extracted document text with GPT-2 perplexity (chunked for long inputs).

    Returns a dict with:
        perplexity: float | None
        classification: str
        ai_probability: float | None  # 0-100 heuristic "AI-likeness"
        chunks_used: int
        total_tokens_scored: int
        available: bool
        error: str | None
    """
    p_ai = perplexity_ai_max if perplexity_ai_max is not None else DEFAULT_PERPLEXITY_AI_MAX
    p_human = perplexity_human_min if perplexity_human_min is not None else DEFAULT_PERPLEXITY_HUMAN_MIN
    ct = chunk_tokens if chunk_tokens is not None else DEFAULT_CHUNK_TOKENS

    base: Dict[str, Any] = {
        "perplexity": None,
        "classification": "Unavailable",
        "ai_probability": None,
        "chunks_used": 0,
        "total_tokens_scored": 0,
        "available": False,
        "error": None,
    }

    if os.environ.get("DISABLE_AI_DETECTION", "").lower() in ("1", "true", "yes"):
        base["error"] = "AI detection disabled (DISABLE_AI_DETECTION)."
        return base

    cleaned = (text or "").strip()
    if len(cleaned) < 20:
        base["error"] = "Text too short for reliable perplexity (need more content)."
        base["classification"] = "Unavailable"
        return base

    try:
        model, tokenizer, device = _load_model()
    except ImportError as e:
        base["error"] = f"Missing dependency: {e}. Install torch and transformers."
        logger.warning("AI detection skipped: %s", e)
        return base
    except Exception as e:
        base["error"] = f"Model load failed: {e}"
        logger.exception("GPT-2 load failed")
        return base

    try:
        perplexity, n_tok, n_chunks = _aggregate_perplexity(
            cleaned, model, tokenizer, device, ct
        )
    except Exception as e:
        base["error"] = f"Scoring failed: {e}"
        logger.exception("Perplexity scoring failed")
        return base

    if n_tok == 0 or perplexity <= 0:
        base["error"] = "Could not compute perplexity (no valid token windows)."
        return base

    classification = _classify(perplexity, p_ai, p_human)
    ai_prob = _perplexity_to_ai_probability(perplexity, p_ai, p_human)

    return {
        "perplexity": round(perplexity, 2),
        "classification": classification,
        "ai_probability": ai_prob,
        "chunks_used": n_chunks,
        "total_tokens_scored": n_tok,
        "available": True,
        "error": None,
    }
