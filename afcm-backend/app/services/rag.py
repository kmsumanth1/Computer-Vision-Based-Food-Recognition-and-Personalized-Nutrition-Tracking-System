
"""
RAG helpers for NutriVision AI.

Features:
- FastEmbed query embeddings
- TiDB nutrition knowledge-base retrieval
- In-memory cosine similarity search
- Retrieval IDs and similarity distances for evaluation
- Embedding and retrieval latency measurements
- Personalized user nutrition snapshots
- Gemini and Anthropic LLM support
- Gemini fallback and last-working-model memory
- LLM generation and fallback timing
"""

import datetime as dt
import json
import logging
import os
import re
import time

from functools import lru_cache

import anthropic
import numpy as np

from dotenv import load_dotenv
from fastembed import TextEmbedding
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services import (
    meal_service,
    nutrition_plan,
    profile_service
)


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

load_dotenv()

logger = logging.getLogger("afcm.rag")

EMBED_MODEL = "BAAI/bge-small-en-v1.5"

LLM_PROVIDER = (
    os.getenv("LLM_PROVIDER")
    or (
        "gemini"
        if os.getenv("GEMINI_API_KEY")
        else "anthropic"
    )
).lower()

CHAT_MODEL = os.getenv(
    "CHAT_MODEL",
    "claude-haiku-5-5"
)

GEMINI_MODEL = os.getenv("GEMINI_MODEL")

TOP_K = 5

MAX_DISTANCE = 0.6


SYSTEM_PROMPT = """
You are the nutrition assistant inside the NutriVision AI app.

You receive:
- CONTEXT: nutrition facts retrieved from the app's food database
  (values are per 100 g unless stated).
- USER DATA: JSON from the app with what this user logged
  for the day and their daily targets.

Rules:
- Use CONTEXT and USER DATA to answer.
- Never show raw JSON to the user.
- If a number is not in CONTEXT or USER DATA, say it is an
  estimate or that you don't know.
- Never invent exact values.
- For today, left or remaining questions, calculate the answer
  from USER DATA (targets minus what is logged).
- To scale a food, multiply per-100 g values by (grams / 100)
  and show the quick math.
- Keep answers short, friendly and practical.
- Prefer Indian food examples when suggesting meals.
- Give general nutrition information, not medical advice.
- For medical conditions, suggest a doctor or dietitian.
"""


# --------------------------------------------------
# EMBEDDING MODEL
# --------------------------------------------------

@lru_cache(maxsize=1)
def get_embedder() -> TextEmbedding:
    """Load and cache the embedding model."""

    logger.info("Loading embedding model: %s", EMBED_MODEL)

    return TextEmbedding(EMBED_MODEL)


def embed_one(query: str) -> list[float]:
    """Generate one query embedding."""

    start = time.perf_counter()

    embedding = next(
        iter(get_embedder().embed([query]))
    ).tolist()

    elapsed = time.perf_counter() - start

    logger.info(
        "Embedding generation time: %.4f seconds",
        elapsed
    )

    return embedding


# --------------------------------------------------
# ANTHROPIC CLIENT
# --------------------------------------------------

@lru_cache(maxsize=1)
def get_llm() -> anthropic.Anthropic:
    """Create and cache Anthropic client."""

    return anthropic.Anthropic()


# --------------------------------------------------
# IN-MEMORY KNOWLEDGE BASE INDEX
# --------------------------------------------------

_index = {
    "n": -1,
    "matrix": None,
    "rows": []
}


def _load_index(db: Session) -> None:
    """
    Load nutrition chunks and their embeddings from TiDB.

    The index is cached in memory to avoid repeatedly
    loading all embeddings for every user question.
    """

    start = time.perf_counter()

    count = db.execute(
        text(
            "SELECT COUNT(*) FROM nutrition_chunks"
        )
    ).scalar()

    if (
        count == _index["n"]
        and _index["matrix"] is not None
    ):
        return

    rows = db.execute(
        text("""
            SELECT id, source, content, embedding
            FROM nutrition_chunks
            ORDER BY id
        """)
    ).fetchall()

    if not rows:
        _index.update(
            n=0,
            matrix=None,
            rows=[]
        )

        logger.warning("Nutrition knowledge base is empty.")

        return

    matrix = np.array(
        [
            json.loads(row.embedding)
            for row in rows
        ],
        dtype=np.float32
    )

    # Normalize embeddings for cosine similarity.
    matrix /= (
        np.linalg.norm(
            matrix,
            axis=1,
            keepdims=True
        ) + 1e-9
    )

    _index.update(
        n=count,
        matrix=matrix,
        rows=[
            (
                row.id,
                row.source,
                row.content
            )
            for row in rows
        ]
    )

    elapsed = time.perf_counter() - start

    logger.info(
        "Knowledge index loaded: %d chunks in %.4f seconds",
        len(rows),
        elapsed
    )


# --------------------------------------------------
# RAG RETRIEVAL WITH EVALUATION DATA
# --------------------------------------------------

def retrieve_scored(
    db: Session,
    question: str,
    k: int = TOP_K
) -> list[dict]:
    """
    Retrieve relevant knowledge chunks.

    Returns:
        id       : Actual database chunk ID
        source   : Chunk source
        content  : Nutrition information
        distance : Cosine distance

    Also records embedding and retrieval latency.
    """

    total_start = time.perf_counter()

    if not question.strip():
        return []

    if k <= 0:
        return []

    # Load the knowledge base.
    index_start = time.perf_counter()

    _load_index(db)

    index_load_time = (
        time.perf_counter() - index_start
    )

    if _index["matrix"] is None:
        return []

    # Generate query embedding.
    embedding_start = time.perf_counter()

    query_vector = np.asarray(
        embed_one(question),
        dtype=np.float32
    )

    embedding_time = (
        time.perf_counter() - embedding_start
    )

    # Normalize query vector.
    query_vector /= (
        np.linalg.norm(query_vector) + 1e-9
    )

    # Cosine distance = 1 - cosine similarity.
    similarity = (
        _index["matrix"] @ query_vector
    )

    distances = 1.0 - similarity

    # Select top K results.
    top_indices = np.argsort(distances)[:k]

    results = []

    for index in top_indices:

        distance = float(distances[index])

        # Preserve your existing distance threshold.
        if distance <= MAX_DISTANCE:

            chunk_id, source, content = (
                _index["rows"][index]
            )

            results.append({
                "id": str(chunk_id),
                "source": source,
                "content": content,
                "distance": distance,
                "similarity": 1.0 - distance
            })

    total_time = (
        time.perf_counter() - total_start
    )

    logger.info(
        "RAG RETRIEVAL | "
        "Embedding: %.4fs | "
        "Index loading: %.4fs | "
        "Total retrieval: %.4fs | "
        "Retrieved: %d/%d",
        embedding_time,
        index_load_time,
        total_time,
        len(results),
        k
    )

    for item in results:

        logger.debug(
            "Retrieved chunk ID=%s source=%s distance=%.5f",
            item["id"],
            item["source"],
            item["distance"]
        )

    return results


def retrieve(
    db: Session,
    question: str,
    k: int = TOP_K
) -> list[str]:
    """
    Backward-compatible retrieval function.

    Existing application code continues receiving
    a list of text chunks.
    """

    results = retrieve_scored(
        db,
        question,
        k
    )

    return [
        f"[{item['source']}] {item['content']}"
        for item in results
    ]


# --------------------------------------------------
# USER DATA SNAPSHOT
# --------------------------------------------------

def _dump(obj):
    """Convert Pydantic objects into JSON-compatible data."""

    return (
        obj.model_dump(mode="json")
        if hasattr(obj, "model_dump")
        else obj
    )


def user_snapshot(
    db: Session,
    user,
    day: dt.date
) -> str:
    """
    Collect today's meal information and nutrition targets.
    Uses existing application services.
    """

    parts = []

    try:

        view = meal_service.day_view(
            db,
            user.id,
            day
        )

        parts.append(
            f"MEALS AND TOTALS FOR {day.isoformat()}:\n"
            + json.dumps(
                _dump(view),
                default=str
            )[:6000]
        )

    except Exception:

        logger.exception(
            "Failed to retrieve user's meal snapshot."
        )

    try:

        profile = profile_service.get_profile(
            db,
            user
        )

        plan = nutrition_plan.compute_plan(
            profile
        )

        parts.append(
            "DAILY TARGETS:\n"
            + json.dumps(
                _dump(plan),
                default=str
            )[:3000]
        )

    except Exception:

        logger.exception(
            "Failed to retrieve user's nutrition plan."
        )

    return (
        "\n\n".join(parts)
        if parts
        else "User data unavailable."
    )


# --------------------------------------------------
# GEMINI CLIENT
# --------------------------------------------------

@lru_cache(maxsize=1)
def _gemini_client():

    from google import genai
    from google.genai import types

    return genai.Client(
        api_key=os.getenv("GEMINI_API_KEY"),
        http_options=types.HttpOptions(
            timeout=12_000
        )
    )


# --------------------------------------------------
# GEMINI MODEL DISCOVERY
# --------------------------------------------------

def _version_key(name: str) -> tuple:

    match = re.search(
        r"(\d+(?:\.\d+)*)",
        name
    )

    return (
        tuple(
            int(x)
            for x in match.group(1).split(".")
        )
        if match
        else (0,)
    )


@lru_cache(maxsize=1)
def _gemini_candidates() -> list[str]:
    """
    Discover available Gemini generation models.

    Order:
    1. Configured GEMINI_MODEL
    2. Newest standard Flash models
    3. Flash-Lite fallback
    """

    names = []

    for model in _gemini_client().models.list():

        if (
            "generateContent"
            in (
                getattr(
                    model,
                    "supported_actions",
                    None
                ) or []
            )
        ):

            names.append(
                model.name.removeprefix("models/")
            )

    skip = (
        "preview",
        "exp",
        "image",
        "tts",
        "live",
        "audio",
        "thinking",
        "vision",
        "robotics",
        "computer",
        "embed",
        "latest",
        "learn"
    )

    flash = sorted(
        (
            name
            for name in names
            if (
                "flash" in name
                and not any(
                    term in name
                    for term in skip
                )
            )
        ),
        key=_version_key,
        reverse=True
    )

    plain = [
        name
        for name in flash
        if "lite" not in name
    ]

    lite = [
        name
        for name in flash
        if "lite" in name
    ]

    order = (
        ([GEMINI_MODEL] if GEMINI_MODEL else [])
        + plain[:2]
        + lite[:1]
    )

    # Remove duplicate model names.
    seen = set()

    order = [
        name
        for name in order
        if not (
            name in seen
            or seen.add(name)
        )
    ]

    if not order:
        order = names[:3]

    if not order:
        raise RuntimeError(
            "No Gemini model with generateContent "
            "is available for this API key."
        )

    logger.info(
        "Gemini models discovered: %s",
        order
    )

    return order


# Remember the last successfully working model.
_last_ok: list[str] = []


def _ordered_candidates() -> list[str]:

    base = _gemini_candidates()

    if _last_ok and _last_ok[0] in base:

        return (
            [_last_ok[0]]
            + [
                model
                for model in base
                if model != _last_ok[0]
            ]
        )

    return base


def _gemini_model() -> str:

    return _ordered_candidates()[0]


# --------------------------------------------------
# LLM GENERATION
# --------------------------------------------------

def generate(
    history: list[dict],
    user_text: str
) -> str:
    """
    Generate an answer using the configured LLM.

    Supports Gemini model fallback and Anthropic.
    """

    total_start = time.perf_counter()

    # ----------------------------------------------
    # GEMINI
    # ----------------------------------------------

    if LLM_PROVIDER == "gemini":

        from google.genai import types

        contents = [
            types.Content(
                role=(
                    "user"
                    if item["role"] == "user"
                    else "model"
                ),
                parts=[
                    types.Part(
                        text=item["content"]
                    )
                ]
            )
            for item in history
        ]

        contents.append(
            types.Content(
                role="user",
                parts=[
                    types.Part(text=user_text)
                ]
            )
        )

        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=0.4,
            max_output_tokens=2048
        )

        last_error = None

        candidates = _ordered_candidates()

        logger.info(
            "Starting Gemini generation. Models: %s",
            candidates
        )

        for attempt, model in enumerate(
            candidates,
            start=1
        ):

            model_start = time.perf_counter()

            try:

                response = (
                    _gemini_client()
                    .models.generate_content(
                        model=model,
                        contents=contents,
                        config=config
                    )
                )

                reply = (
                    response.text or ""
                ).strip()

                elapsed = (
                    time.perf_counter() - model_start
                )

                if reply:

                    _last_ok[:] = [model]

                    logger.info(
                        "GEMINI SUCCESS | "
                        "Model: %s | "
                        "Attempt: %d | "
                        "Time: %.4fs",
                        model,
                        attempt,
                        elapsed
                    )

                    logger.info(
                        "Total LLM generation time: %.4fs",
                        time.perf_counter() - total_start
                    )

                    return reply

                last_error = RuntimeError(
                    f"{model} returned an empty reply."
                )

                logger.warning(
                    "Gemini model %s returned an empty reply.",
                    model
                )

            except Exception as error:

                elapsed = (
                    time.perf_counter() - model_start
                )

                last_error = error

                status_code = getattr(
                    error,
                    "code",
                    None
                )

                logger.error(
                    "GEMINI FAILURE | "
                    "Model: %s | "
                    "Attempt: %d | "
                    "Status: %s | "
                    "Time: %.4fs | "
                    "Error: %s",
                    model,
                    attempt,
                    status_code,
                    elapsed,
                    str(error)[:200]
                )

                # These errors generally cannot be fixed
                # by trying a different model.
                if status_code in (400, 401, 403):

                    raise

        logger.error(
            "All Gemini fallback models failed."
        )

        raise (
            last_error
            or RuntimeError(
                "Gemini returned no answer."
            )
        )

    # ----------------------------------------------
    # ANTHROPIC
    # ----------------------------------------------

    if LLM_PROVIDER == "anthropic":

        start = time.perf_counter()

        response = get_llm().messages.create(
            model=CHAT_MODEL,
            max_tokens=500,
            system=SYSTEM_PROMPT,
            messages=(
                history
                + [
                    {
                        "role": "user",
                        "content": user_text
                    }
                ]
            )
        )

        reply = response.content[0].text

        elapsed = time.perf_counter() - start

        logger.info(
            "ANTHROPIC SUCCESS | "
            "Model: %s | "
            "Generation time: %.4fs",
            CHAT_MODEL,
            elapsed
        )

        return reply

    raise ValueError(
        f"Unsupported LLM provider: {LLM_PROVIDER}"
    )


# --------------------------------------------------
# COMPLETE RAG ANSWER
# --------------------------------------------------

def answer(
    db: Session,
    user,
    day: dt.date,
    message: str,
    history: list[dict]
) -> str:
    """
    Complete RAG pipeline:

    1. Retrieve relevant nutrition chunks.
    2. Collect personalized user data.
    3. Prepare conversation history.
    4. Generate LLM response.
    """

    total_start = time.perf_counter()

    logger.info(
        "Starting RAG answer generation."
    )

    # Step 1: Retrieve knowledge.
    retrieval_start = time.perf_counter()

    chunks = retrieve(
        db,
        message
    )

    retrieval_time = (
        time.perf_counter() - retrieval_start
    )

    context = (
        "\n".join(chunks)
        if chunks
        else "(no relevant nutrition data found)"
    )

    # Step 2: Retrieve personalized user data.
    snapshot_start = time.perf_counter()

    snapshot = user_snapshot(
        db,
        user,
        day
    )

    snapshot_time = (
        time.perf_counter() - snapshot_start
    )

    # Step 3: Prepare conversation history.
    clean_history = [
        {
            "role": item["role"],
            "content": item["content"]
        }
        for item in history[-6:]
        if (
            item.get("role") in ("user", "assistant")
            and item.get("content")
        )
    ]

    while (
        clean_history
        and clean_history[0]["role"] != "user"
    ):

        clean_history.pop(0)

    user_text = (
        f"CONTEXT:\n{context}\n\n"
        f"USER DATA:\n{snapshot}\n\n"
        f"QUESTION: {message}"
    )

    # Step 4: Generate response.
    generation_start = time.perf_counter()

    reply = generate(
        clean_history,
        user_text
    )

    generation_time = (
        time.perf_counter() - generation_start
    )

    total_time = (
        time.perf_counter() - total_start
    )

    logger.info(
        "COMPLETE RAG PIPELINE | "
        "Retrieval: %.4fs | "
        "User snapshot: %.4fs | "
        "LLM generation: %.4fs | "
        "Total: %.4fs",
        retrieval_time,
        snapshot_time,
        generation_time,
        total_time
    )

    return reply
