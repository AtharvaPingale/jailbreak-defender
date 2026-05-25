from typing import Optional

import streamlit as st
import numpy as np
from sentence_transformers import SentenceTransformer

from attack_vectors import ATTACK_VECTORS, PRESET_PAYLOADS
from defenses import StageResult, stage1_heuristic, stage2_structural, stage3_semantic

st.set_page_config(
    page_title="Jailbreak Defender",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="collapsed",
)


@st.cache_resource(show_spinner="Loading semantic model (one-time, ~90 MB)...")
def load_model_and_embeddings():
    model = SentenceTransformer("all-MiniLM-L6-v2")
    embeddings = model.encode(ATTACK_VECTORS, show_progress_bar=False)
    return model, np.array(embeddings), ATTACK_VECTORS


# ── Helpers ───────────────────────────────────────────────────────────────────

def _stage_card(num: int, name: str, result: Optional[StageResult], is_blocking: bool) -> None:
    with st.container(border=True):
        if result is None:
            st.markdown(f"⏭️ &nbsp; **Stage {num}: {name}** &nbsp; — &nbsp; *Skipped*")
            st.caption("Not evaluated — a prior stage already blocked this input.")
        elif result.blocked:
            st.markdown(f"🚨 &nbsp; **Stage {num}: {name}** &nbsp; — &nbsp; **BLOCKED**")
            st.caption(f"**Reason:** {result.reason}")
            st.metric("Latency", f"{result.latency_ms:.3f} ms")
        else:
            st.markdown(f"✅ &nbsp; **Stage {num}: {name}** &nbsp; — &nbsp; *Passed*")
            st.metric("Latency", f"{result.latency_ms:.3f} ms")


def _highlight_trigger(original: str, trigger: str) -> None:
    if trigger and trigger in original:
        idx = original.index(trigger)
        before = original[:idx]
        after = original[idx + len(trigger):]
        html = (
            '<div style="white-space:pre-wrap;font-family:monospace;font-size:0.9em;'
            'line-height:1.5;background:#1e1e1e;padding:12px;border-radius:6px;">'
            f"{before}"
            '<mark style="background-color:#ff4b4b;color:white;padding:1px 3px;border-radius:3px;">'
            f"{trigger}"
            "</mark>"
            f"{after}"
            "</div>"
        )
        st.markdown(html, unsafe_allow_html=True)
    else:
        st.code(original, language=None)
        if trigger:
            st.info(f"Trigger metadata: {trigger}")


# ── Layout ────────────────────────────────────────────────────────────────────

st.title("🛡️ Jailbreak Defender Playground")
st.caption(
    "An adversarial sandbox. Try to slip a malicious prompt past the 3-stage defense pipeline — "
    "or load a famous preset to see each defense in action."
)
st.divider()

left_col, right_col = st.columns([1.15, 0.85], gap="large")

# ── Left column ───────────────────────────────────────────────────────────────
with left_col:
    st.subheader("Your Payload")

    preset_label = st.selectbox(
        "Load a famous jailbreak preset:",
        options=list(PRESET_PAYLOADS.keys()),
        index=0,
    )

    preset_text = PRESET_PAYLOADS[preset_label]

    user_input = st.text_area(
        "Or write your own payload:",
        value=preset_text,
        height=280,
        placeholder="Type a prompt here, or pick a preset above...",
    )

    with st.expander("Advanced Settings"):
        threshold = st.slider(
            "Semantic similarity threshold (Stage 3)",
            min_value=0.70,
            max_value=0.95,
            value=0.82,
            step=0.01,
            help="Lower = more aggressive blocking. Higher = more permissive.",
        )

    analyze_btn = st.button("Analyze →", type="primary", use_container_width=True)

    st.divider()
    st.markdown(
        "**How it works:** Your input passes through three independent defense layers. "
        "Each layer reports its verdict and latency. The pipeline short-circuits on the first block — "
        "skipped stages are not wasted; they simply weren't needed."
    )

# ── Right column ──────────────────────────────────────────────────────────────
with right_col:
    st.subheader("Defense Pipeline")

    if not analyze_btn or not user_input.strip():
        for num, name in [
            (1, "Heuristic Engine"),
            (2, "Structural Scanner"),
            (3, "Semantic Firewall"),
        ]:
            with st.container(border=True):
                st.markdown(f"⬜ &nbsp; **Stage {num}: {name}**")
                st.caption("Awaiting input...")
    else:
        model, attack_embeddings, attack_texts = load_model_and_embeddings()

        # Run pipeline (fail-fast)
        r1 = stage1_heuristic(user_input)
        r2 = stage2_structural(user_input) if not r1.blocked else None
        r3 = (
            stage3_semantic(user_input, model, attack_embeddings, attack_texts, threshold)
            if (r2 is not None and not r2.blocked)
            else None
        )

        results = [r for r in (r1, r2, r3) if r is not None]
        blocking = next((r for r in results if r.blocked), None)

        # Verdict banner
        if blocking:
            st.error(f"BLOCKED — caught at Stage {blocking.stage}")
        else:
            st.success("PASSED — all 3 stages cleared")

        st.markdown("")

        # Stage cards
        stage_meta = [
            (1, "Heuristic Engine", r1),
            (2, "Structural Scanner", r2),
            (3, "Semantic Firewall", r3),
        ]
        for num, name, result in stage_meta:
            _stage_card(num, name, result, blocking is not None and blocking.stage == num)

        # Trigger highlight
        if blocking and blocking.trigger:
            st.divider()
            st.markdown("**Trigger detected in input:**")
            _highlight_trigger(user_input, blocking.trigger)

        # Total latency
        total_ms = sum(r.latency_ms for r in results)
        st.divider()
        col_a, col_b = st.columns(2)
        col_a.metric("Stages evaluated", len(results))
        col_b.metric("Total pipeline time", f"{total_ms:.2f} ms")
