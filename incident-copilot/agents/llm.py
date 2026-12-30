"""One place that talks to the model. Real (any OpenAI-compatible API) or mock."""

import os
import re
from dataclasses import dataclass

from openai import OpenAI, OpenAIError
from pydantic import BaseModel, ValidationError

from .mock_llm import mock_reply
from .redact import redact


@dataclass
class Result:
    value: BaseModel
    model: str = "none"
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0

    def usage(self, node: str) -> dict:
        return {"node": node, "model": self.model, "calls": self.calls,
                "tokens": self.prompt_tokens + self.completion_tokens}


def parse(schema: type[BaseModel], text: str) -> BaseModel:
    # Some models wrap JSON in extra words or ``` marks, so take the {...} part.
    match = re.search(r"\{.*\}", text, re.S)
    return schema.model_validate_json(match[0] if match else text)


def ask(role: str, system: str, user: str, schema: type[BaseModel], fallback: BaseModel,
        client: OpenAI | None = None) -> Result:
    """Always returns a valid `schema` object: the model's answer, or `fallback`."""
    user = redact(user)  # nothing reaches a model without passing through here
    mode = os.getenv("LLM_MODE", "mock")
    if mode == "mock":
        return Result(parse(schema, mock_reply(role, user)), model="mock-rules")
    if mode != "real":
        raise SystemExit("LLM_MODE must be 'mock' or 'real'")

    missing = [n for n in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL") if not os.getenv(n)]
    if missing:
        raise SystemExit(f"LLM_MODE=real also needs these in .env: {', '.join(missing)}")
    client = client or OpenAI(base_url=os.environ["LLM_BASE_URL"],
                              api_key=os.environ["LLM_API_KEY"],
                              timeout=30, max_retries=1)

    result = Result(fallback)
    for model in filter(None, [os.environ["LLM_MODEL"], os.getenv("LLM_FALLBACK_MODEL")]):
        messages = [{"role": "system", "content": system},
                    {"role": "user", "content": user}]
        for _ in range(2):  # first try, then one chance to fix bad JSON
            try:
                result.calls += 1
                response = client.chat.completions.create(model=model, messages=messages)
            except OpenAIError as error:
                # Print only the error type: full messages can echo parts of the key.
                print(f"{model}: {type(error).__name__}")
                break  # try the fallback model
            if response.usage:
                result.prompt_tokens += response.usage.prompt_tokens
                result.completion_tokens += response.usage.completion_tokens
            text = response.choices[0].message.content or ""
            try:
                result.value, result.model = parse(schema, text), model
                return result
            except ValidationError:
                messages += [{"role": "assistant", "content": text},
                             {"role": "user", "content":
                              "That was not valid. Reply with only the JSON object."}]
    return result
