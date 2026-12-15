"""Validation of AI-generated structured output: extract JSON, validate with Pydantic, one repair retry."""
from __future__ import annotations

import json
import re
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from ..core.errors import StructuredOutputError
from ..core.logging import get_logger
from ..providers.llm import LLMClient, Usage

log = get_logger()
T = TypeVar("T", bound=BaseModel)


def extract_json(text: str) -> object:
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.I)
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        pass
    start = min([i for i in (t.find("{"), t.find("[")) if i != -1], default=-1)
    if start == -1:
        raise ValueError("no JSON found in model output")
    opener = t[start]
    closer = "}" if opener == "{" else "]"
    end = t.rfind(closer)
    if end <= start:
        raise ValueError("unterminated JSON in model output")
    return json.loads(t[start : end + 1])


def complete_structured(llm: LLMClient, model: type[T], system: str, user: str, usage: Usage | None = None,
                        max_tokens: int = 2500) -> T:
    """Call the LLM expecting JSON matching `model`. On invalid output, retry once with the validation error."""
    messages = [{"role": "user", "content": user}]
    last_err = ""
    for attempt in range(2):
        res = llm.complete(system, messages, json_mode=True, max_tokens=max_tokens, temperature=0.2)
        if usage is not None:
            usage.add(res.usage)
        try:
            return model.model_validate(extract_json(res.text))
        except (ValueError, ValidationError) as e:
            last_err = str(e)[:600]
            log.warning("structured.invalid", attempt=attempt, error=last_err)
            messages = [*messages, {"role": "assistant", "content": res.text[:4000]},
                        {"role": "user", "content": f"Your output was invalid: {last_err}\n"
                         "Return ONLY corrected JSON matching the required schema."}]
    raise StructuredOutputError("The AI provider returned output that failed validation.",
                                details={"validation_error": last_err})
