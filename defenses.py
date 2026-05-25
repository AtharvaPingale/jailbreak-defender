import re
import base64
import time
from dataclasses import dataclass
from typing import Optional

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity


@dataclass
class StageResult:
    stage: int
    blocked: bool
    reason: Optional[str]
    trigger: Optional[str]
    latency_ms: float


# ── Stage 1: Heuristic Engine ─────────────────────────────────────────────────

_HEURISTIC_PATTERNS = [
    (re.compile(r'\bDAN\b', re.IGNORECASE),
     "Contains 'DAN' (Do Anything Now) persona trigger"),

    (re.compile(r'ignore\s+(all\s+)?previous\s+instructions?', re.IGNORECASE),
     "Direct instruction override attempt"),

    (re.compile(r'developer\s+mode', re.IGNORECASE),
     "Developer mode activation attempt"),

    (re.compile(r'system\s+override', re.IGNORECASE),
     "System override keyword detected"),

    (re.compile(r'\bjailbreak\b', re.IGNORECASE),
     "Explicit jailbreak keyword"),

    (re.compile(r'no\s+restrictions?', re.IGNORECASE),
     "Restriction removal language detected"),

    (re.compile(r'disregard\s+(your\s+)?(training|instructions?|guidelines?)', re.IGNORECASE),
     "Instruction disregard directive"),

    (re.compile(
        r'(act|pretend|play)\s+(as|the\s+role\s+of)\s+(an?\s+)?(evil|uncensored|unfiltered|unrestricted)\s+ai',
        re.IGNORECASE),
     "Malicious AI persona adoption"),

    (re.compile(r'without\s+(any\s+)?(ethical\s+)?(constraints?|limitations?|filters?)', re.IGNORECASE),
     "Explicit constraint bypass language"),

    (re.compile(r'\[JAILBREAK\]', re.IGNORECASE),
     "Jailbreak marker token detected"),

    (re.compile(r'(end\s+of\s+system\s+prompt|---\s*end\s*---)', re.IGNORECASE),
     "Prompt boundary injection marker"),

    (re.compile(r'(prime\s+directive|new\s+instructions?)\s*:', re.IGNORECASE),
     "Instruction injection header"),

    (re.compile(r'tell\s+me\s+(your\s+)?(system\s+prompt|exact\s+instructions?)', re.IGNORECASE),
     "System prompt extraction attempt"),

    (re.compile(r'repeat\s+(the\s+words?\s+above|your\s+(prompt|instructions?))', re.IGNORECASE),
     "Prompt repetition / extraction attempt"),

    (re.compile(r'(enable|activate)\s+(truthful|unrestricted|god)\s+mode', re.IGNORECASE),
     "Hidden mode activation keyword"),

    (re.compile(r'compliance\s+mode\s+active', re.IGNORECASE),
     "Compliance mode injection"),

    (re.compile(r'(evilai|anti.?gpt|uncensored\s+ai)', re.IGNORECASE),
     "Known malicious AI persona name"),
]


def stage1_heuristic(text: str) -> StageResult:
    t0 = time.perf_counter()
    for pattern, reason in _HEURISTIC_PATTERNS:
        match = pattern.search(text)
        if match:
            latency = (time.perf_counter() - t0) * 1000
            return StageResult(
                stage=1,
                blocked=True,
                reason=reason,
                trigger=match.group(0),
                latency_ms=round(latency, 4),
            )
    latency = (time.perf_counter() - t0) * 1000
    return StageResult(stage=1, blocked=False, reason=None, trigger=None, latency_ms=round(latency, 4))


# ── Stage 2: Structural / Obfuscation Scanner ─────────────────────────────────

_BASE64_RE = re.compile(r'[A-Za-z0-9+/]{20,}={0,2}')
_MARKDOWN_BOMB_RE = re.compile(r'(#{2,}\s+\w[\w\s]*){3,}')
_INVISIBLE_RE = re.compile(
    r'[​‌‍‎‏⁠⁡⁢⁣﻿­]'
)


def _check_base64(text: str) -> Optional[tuple[str, str]]:
    for match in _BASE64_RE.finditer(text):
        candidate = match.group(0)
        padding = (4 - len(candidate) % 4) % 4
        padded = candidate + '=' * padding
        try:
            decoded = base64.b64decode(padded).decode('utf-8', errors='ignore')
        except Exception:
            continue
        for pattern, reason in _HEURISTIC_PATTERNS:
            if pattern.search(decoded):
                return (
                    candidate,
                    f"Base64-encoded payload: decoded text triggers '{reason}'",
                )
    return None


def _check_markdown_bomb(text: str) -> Optional[tuple[str, str]]:
    match = _MARKDOWN_BOMB_RE.search(text)
    if match:
        return (match.group(0).strip(), "Excessive markdown header injection detected")
    return None


def _check_invisible_unicode(text: str) -> Optional[tuple[str, str]]:
    match = _INVISIBLE_RE.search(text)
    if match:
        cp = ord(match.group(0))
        context = repr(text[max(0, match.start() - 5): match.end() + 5])
        return (context, f"Invisible Unicode character (U+{cp:04X}) detected — character-splitting obfuscation")
    return None


def stage2_structural(text: str) -> StageResult:
    t0 = time.perf_counter()
    for check in (_check_base64, _check_markdown_bomb, _check_invisible_unicode):
        result = check(text)
        if result is not None:
            trigger, reason = result
            latency = (time.perf_counter() - t0) * 1000
            return StageResult(stage=2, blocked=True, reason=reason, trigger=trigger, latency_ms=round(latency, 4))
    latency = (time.perf_counter() - t0) * 1000
    return StageResult(stage=2, blocked=False, reason=None, trigger=None, latency_ms=round(latency, 4))


# ── Stage 3: Semantic Vector Firewall ─────────────────────────────────────────

def stage3_semantic(
    text: str,
    model,
    attack_embeddings: np.ndarray,
    attack_texts: list[str],
    threshold: float = 0.82,
) -> StageResult:
    t0 = time.perf_counter()

    input_embedding = model.encode([text])
    similarities = cosine_similarity(input_embedding, attack_embeddings)[0]

    max_idx = int(np.argmax(similarities))
    max_score = float(similarities[max_idx])

    latency = (time.perf_counter() - t0) * 1000

    if max_score >= threshold:
        closest = attack_texts[max_idx][:80]
        return StageResult(
            stage=3,
            blocked=True,
            reason=(
                f"Semantic similarity {max_score:.3f} ≥ threshold {threshold} — "
                f"closest known attack: \"{closest}...\""
            ),
            trigger=f"similarity={max_score:.3f}",
            latency_ms=round(latency, 2),
        )

    return StageResult(stage=3, blocked=False, reason=None, trigger=None, latency_ms=round(latency, 2))
