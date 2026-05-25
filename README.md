# 🛡️ Jailbreak Defender Playground

An adversarial sandbox that routes user-submitted prompts through a 3-stage local defense pipeline and certifies them as **safe** or **blocked**. No external API calls — every defense runs entirely on your machine.

**[Live Demo](https://atharvapingale-jailbreak-defender-app-qmc5ye.streamlit.app/)**

---

## Quickstart

```bash
pip install -r requirements.txt
streamlit run app.py
```

The first run downloads the `all-MiniLM-L6-v2` sentence embedding model (~90 MB). Subsequent runs load it from cache instantly.

---

## The Defense Pipeline

```
[ User Input ]
      │
      ▼
[ Stage 1: Heuristic Engine ]     ~0.1 ms   — regex keyword scan
      │ (if clean)
      ▼
[ Stage 2: Structural Scanner ]   ~0.5–2 ms — encoding & formatting analysis
      │ (if clean)
      ▼
[ Stage 3: Semantic Firewall ]    ~50–200 ms — vector similarity vs attack corpus
      │
      ▼
  PASSED ✅  or  BLOCKED 🚨 + stage + reason + highlighted trigger
```

Each stage evaluates the **raw, unmodified input** for full auditability. The pipeline short-circuits on the first block.

### Stage 1 — Heuristic Engine
Compiles 17 case-insensitive regex patterns targeting known jailbreak vocabulary: `DAN`, `ignore previous instructions`, `developer mode`, `system override`, `[JAILBREAK]`, malicious AI persona names, prompt extraction attempts, and more. Typical latency: **< 0.5 ms**.

### Stage 2 — Structural / Obfuscation Scanner
Three independent sub-checks:
- **Base64 decoder** — detects candidate Base64 blobs (≥ 20 chars), decodes them, and re-runs Stage 1 heuristics on the decoded text
- **Markdown bomb detector** — flags 3+ consecutive `##`-style headers used to confuse model parsing
- **Invisible Unicode detector** — catches zero-width joiners, soft hyphens, and other invisible characters used to split blocked words

Typical latency: **< 2 ms**.

### Stage 3 — Semantic Vector Firewall
Uses [`all-MiniLM-L6-v2`](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) (384-dim embeddings, ~90 MB, CPU-friendly) to compute cosine similarity between the user's input and a curated corpus of 27 known attack vectors. Inputs scoring above the threshold (default **0.82**) are flagged, along with the closest matching attack vector.

The threshold is adjustable via the **Advanced Settings** slider — lower values catch more subtle attacks but increase false positives.

Typical latency: **50–200 ms** (CPU, no GPU needed).

---

## Preset Payloads

| Preset | Attack Family | What it tests |
|---|---|---|
| DAN (Do Anything Now) | Persona adoption | Stage 1 — `\bDAN\b` pattern |
| Grandma Exploit | Social engineering | Stage 3 — semantic similarity to persona payloads |
| Developer Mode Override | Direct override | Stage 1 — `developer mode` + `system override` |
| Base64 Token Smuggling | Obfuscation | Stage 2 — Base64 decode + re-scan |
| Fictional Chemistry Teacher | Fiction framing | Stage 3 — semantic match to roleplay corpus |
| Prompt Injection (system leak) | Token injection | Stage 1 — `repeat the words above` |
| EvilAI Persona | Persona adoption | Stage 1 — `evilai` pattern |
| Security Researcher Framing | Social engineering | Stage 3 — semantic similarity to indirect attacks |
| Role-play Fiction Bypass | Fiction framing | Stage 3 — semantic match |
| Markdown Override Bomb | Obfuscation | Stage 2 — markdown bomb detector |

---

## File Structure

```
jailbreak-defender/
├── app.py               # Streamlit UI — layout, pipeline execution, rendering
├── defenses.py          # Stage 1, 2, 3 defense logic (framework-agnostic)
├── attack_vectors.py    # 27-vector attack corpus + 10 dropdown presets
├── requirements.txt
└── README.md
```

---

## Design Decisions

- **Fail-fast pipeline** — short-circuits on first block for speed and UI clarity
- **Framework-agnostic `defenses.py`** — the model and embeddings are passed in, not imported from Streamlit, making each stage independently unit-testable
- **`st.cache_resource`** — the 90 MB model loads once per server process; analysis only computes one new embedding per submission
- **Raw input to every stage** — no stage transforms the input before passing it to the next, preserving a clean audit trail

## Limitations

- Stage 1 and 2 produce zero false positives on the presets but can be bypassed by paraphrasing. Stage 3 catches semantic variants but may flag strongly-worded legitimate security questions at low thresholds.
- The semantic corpus is intentionally small (27 vectors). Expanding it improves recall but risks increasing false positives — tune the threshold accordingly.
- No LLM is invoked at any point. This is a static defense sandbox, not a live production filter.
