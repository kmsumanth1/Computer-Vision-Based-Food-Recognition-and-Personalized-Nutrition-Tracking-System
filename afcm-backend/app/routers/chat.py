
"""
Chat API router.

Features:
- Authenticated chatbot requests
- Rate limiting
- RAG-based response generation
- API execution time measurement
- Success and failure logging
"""

import datetime as dt
import logging
import time

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response
)

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import client_today, get_current_user
from app.core.rate_limit import SlidingWindowLimiter, enforce
from app.db.session import get_db
from app.services.rag import answer


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

logger = logging.getLogger("afcm.chat")

router = APIRouter(
    prefix="/chat",
    tags=["chat"]
)

# 20 messages per minute per user
chat_limiter = SlidingWindowLimiter(
    max_calls=20,
    window_seconds=60
)


# --------------------------------------------------
# REQUEST AND RESPONSE SCHEMAS
# --------------------------------------------------

class ChatMessage(BaseModel):
    role: str
    content: str = Field(max_length=2000)


class ChatIn(BaseModel):
    message: str = Field(
        min_length=1,
        max_length=1000
    )

    history: list[ChatMessage] = Field(
        default_factory=list
    )


class ChatOut(BaseModel):
    reply: str


# --------------------------------------------------
# CHAT ENDPOINT
# --------------------------------------------------

@router.post(
    "",
    response_model=ChatOut
)
def chat(
    body: ChatIn,
    request: Request,
    response: Response,
    user=Depends(get_current_user),
    day: dt.date = Depends(client_today),
    db: Session = Depends(get_db),
):

    # Start endpoint timer
    api_start = time.perf_counter()

    try:

        # ------------------------------------------
        # STEP 1: RATE LIMITING
        # ------------------------------------------

        enforce(
            chat_limiter,
            request,
            extra=str(user.id)
        )

        # ------------------------------------------
        # STEP 2: PREPARE CHAT HISTORY
        # ------------------------------------------

        message = body.message.strip()

        history = [
            item.model_dump()
            for item in body.history
        ]

        # ------------------------------------------
        # STEP 3: GENERATE RAG RESPONSE
        # ------------------------------------------

        rag_start = time.perf_counter()

        reply = answer(
            db,
            user,
            day,
            message,
            history
        )

        rag_time = (
            time.perf_counter() - rag_start
        )

        # ------------------------------------------
        # STEP 4: CALCULATE API EXECUTION TIME
        # ------------------------------------------

        api_time = (
            time.perf_counter() - api_start
        )

        # Expose endpoint processing time in response.
        response.headers["Server-Timing"] = (
            f"chat;dur={api_time * 1000:.2f}"
        )

        response.headers["X-Chat-Processing-Time"] = (
            f"{api_time:.4f}"
        )

        # ------------------------------------------
        # STEP 5: LOG RESULTS
        # ------------------------------------------

        logger.info(
            "CHAT API SUCCESS | "
            "User: %s | "
            "RAG time: %.4fs | "
            "API processing time: %.4fs",
            user.id,
            rag_time,
            api_time
        )

        return {
            "reply": reply
        }

    except HTTPException:
        raise

    except Exception:

        api_time = (
            time.perf_counter() - api_start
        )

        logger.exception(
            "CHAT API FAILURE | "
            "User: %s | "
            "Processing time: %.4fs",
            user.id,
            api_time
        )

        raise HTTPException(
            status_code=500,
            detail="Chat service failed. Try again."
        )
