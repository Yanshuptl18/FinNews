"""Grounded structured research answer generator with bounded schema retry."""

from __future__ import annotations

from app.llm.base import BaseLLMProvider
from app.llm.context.assembler import AssembledContext
from app.llm.exceptions import LLMInvalidOutputError
from app.llm.generation.prompts import (
    STRUCTURED_ANSWER_SCHEMA,
    STYLE_INSTRUCTIONS,
    SYSTEM_INSTRUCTION,
)
from app.llm.models import (
    AnswerStyle,
    LLMGenerationRequest,
    LLMGenerationResponse,
    ModelStructuredAnswer,
)


async def generate_grounded_answer(
    *,
    provider: BaseLLMProvider,
    context: AssembledContext,
    answer_style: AnswerStyle = "detailed",
    temperature: float = 0.1,
    max_output_tokens: int = 1200,
    max_validation_retries: int = 1,
) -> tuple[ModelStructuredAnswer, LLMGenerationResponse]:
    """Generate and Pydantic-validate a grounded structured research answer."""
    style_note = STYLE_INSTRUCTIONS.get(answer_style, STYLE_INSTRUCTIONS["detailed"])
    user_prompt = (
        f"Style requirement: {style_note}\n"
        f"Valid EVIDENCE_IDs you may cite: {', '.join(context.included_evidence_ids)}\n\n"
        f"{context.prompt_text}"
    )

    last_error: LLMInvalidOutputError | None = None
    for attempt in range(max_validation_retries + 1):
        prompt = user_prompt
        if attempt > 0 and last_error is not None:
            prompt = (
                f"{user_prompt}\n\n"
                f"FORMAT CORRECTION: Your prior response failed schema validation ({last_error}). "
                "Return strictly valid JSON matching all required fields."
            )

        request = LLMGenerationRequest(
            system_instruction=SYSTEM_INSTRUCTION,
            user_prompt=prompt,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            response_schema=STRUCTURED_ANSWER_SCHEMA,
        )
        try:
            return await provider.generate_structured(request, ModelStructuredAnswer)
        except LLMInvalidOutputError as exc:
            last_error = exc
            if attempt >= max_validation_retries:
                raise

    raise last_error or LLMInvalidOutputError("Structured answer generation failed.")
