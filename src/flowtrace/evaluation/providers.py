"""Provider-independent multimodal model adapters and credential guards."""

from __future__ import annotations

import base64
import os
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path
from typing import Any

import dotenv

from flowtrace.schemas.evaluation import (
    EvaluationMode,
    ExecutionKind,
    ModelPricing,
    ProviderCallRequest,
    ProviderCallResult,
    ProviderCapabilities,
    ProviderName,
    ResponseStatus,
)
from flowtrace.schemas.task import AnswerType


class ProviderError(RuntimeError):
    """Base error for provider configuration or capability failures."""


class ProviderCredentialError(ProviderError):
    """Raised when required provider API credentials are missing."""


class UnsupportedCapabilityError(ProviderError):
    """Raised when a model or provider does not support requested capabilities."""


_UNSUPPORTED_MODEL_PREFIXES = (
    "text-embedding",
    "embedding-",
    "text-davinci",
    "gpt-3.5",
    "claude-instant",
    "aqa",
)


def _refresh_dotenv_once() -> None:
    """Load local .env non-destructively when present without ever logging values."""
    env_file = Path(".env")
    if env_file.is_file():
        dotenv.load_dotenv(env_file, override=False)


def _has_env_credential(var_name: str, env: dict[str, str] | None = None) -> bool:
    if env is not None:
        return bool(env.get(var_name, "").strip())
    _refresh_dotenv_once()
    return bool(os.environ.get(var_name, "").strip())


def _get_env_credential(var_name: str) -> str:
    _refresh_dotenv_once()
    value = os.environ.get(var_name, "").strip()
    if not value:
        raise ProviderCredentialError(
            f"Missing API credential environment variable {var_name}. "
            "Configure it in .env or shell environment; never auto-fallback to mock."
        )
    return value


def estimate_cost_usd(
    model: str,
    input_tokens: int | None,
    output_tokens: int | None,
    pricing_table: dict[str, ModelPricing] | None = None,
) -> float | None:
    """Compute estimated USD cost iff reliable pricing is explicitly configured."""
    if not pricing_table or model not in pricing_table:
        return None
    if input_tokens is None or output_tokens is None:
        return None
    p = pricing_table[model]
    cost = (input_tokens / 1_000_000.0) * p.input_per_million_usd + (
        output_tokens / 1_000_000.0
    ) * p.output_per_million_usd
    return round(cost, 6)


def _sanitize_error_message(exc: Exception) -> str:
    """Format an exception message concisely without echoing environment keys."""
    msg = f"{type(exc).__name__}: {exc}"
    for var_name in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY"):
        secret = os.environ.get(var_name, "").strip()
        if secret and len(secret) >= 6 and secret in msg:
            msg = msg.replace(secret, "[REDACTED]")
    return msg[:400]


class BaseModelProvider(ABC):
    """Abstract typed interface implemented by all multimodal and mock providers."""

    provider_name: ProviderName
    execution_kind: ExecutionKind
    env_var_name: str | None = None

    def __init__(self, pricing_table: dict[str, ModelPricing] | None = None) -> None:
        self.pricing_table: dict[str, ModelPricing] = pricing_table or {}

    @abstractmethod
    def get_capabilities(self, env: dict[str, str] | None = None) -> ProviderCapabilities:
        """Inspect capabilities, SDK presence, and boolean credential availability."""

    def validate_model(self, model: str, *, mode: EvaluationMode) -> None:
        """Validate requested model identifier without substituting another model."""
        cleaned = model.strip()
        if not cleaned:
            raise UnsupportedCapabilityError("Model identifier must not be empty.")
        lowered = cleaned.lower()
        if any(lowered.startswith(prefix) for prefix in _UNSUPPORTED_MODEL_PREFIXES):
            raise UnsupportedCapabilityError(
                f"Model {model!r} is marked unsupported for multimodal benchmark evaluation."
            )
        caps = self.get_capabilities()
        if mode == EvaluationMode.IMAGE and not caps.supports_images:
            raise UnsupportedCapabilityError(
                f"Provider {self.provider_name.value!r} does not support image input."
            )

    @abstractmethod
    def invoke(self, request: ProviderCallRequest, *, model: str) -> ProviderCallResult:
        """Execute a single stateless request against the configured model."""


class AnthropicProvider(BaseModelProvider):
    """Official Anthropic Python SDK multimodal adapter (`anthropic.Anthropic`)."""

    provider_name = ProviderName.ANTHROPIC
    execution_kind = ExecutionKind.LIVE
    env_var_name = "ANTHROPIC_API_KEY"

    def get_capabilities(self, env: dict[str, str] | None = None) -> ProviderCapabilities:
        try:
            import anthropic  # noqa: F401

            sdk_ok = True
        except ImportError:
            sdk_ok = False
        return ProviderCapabilities(
            provider=self.provider_name,
            execution_kind=self.execution_kind,
            supports_images=True,
            supports_system_prompt=True,
            supports_json_instruction=True,
            supports_temperature_zero=False,
            sdk_installed=sdk_ok,
            credentials_configured=_has_env_credential(self.env_var_name or "", env=env),
            env_var_name=self.env_var_name,
        )

    def _build_message_payload(
        self, request: ProviderCallRequest, *, model: str
    ) -> dict[str, Any]:
        content: list[dict[str, Any]] = []
        if request.evaluation_mode == EvaluationMode.IMAGE and request.image_bytes is not None:
            b64 = base64.standard_b64encode(request.image_bytes).decode("ascii")
            content.append(
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": request.image_media_type,
                        "data": b64,
                    },
                }
            )
        content.append({"type": "text", "text": request.user_prompt})
        return {
            "model": model,
            "max_tokens": request.max_output_tokens,
            "system": request.system_prompt,
            "messages": [{"role": "user", "content": content}],
        }

    def invoke(self, request: ProviderCallRequest, *, model: str) -> ProviderCallResult:
        self.validate_model(model, mode=request.evaluation_mode)
        api_key = _get_env_credential(self.env_var_name or "ANTHROPIC_API_KEY")
        import anthropic

        client = anthropic.Anthropic(api_key=api_key, timeout=request.timeout_seconds)
        payload = self._build_message_payload(request, model=model)
        t0 = time.perf_counter()
        try:
            response = client.messages.create(**payload)
        except anthropic.APITimeoutError as exc:
            return _failure_result(
                self.provider_name,
                model,
                self.execution_kind,
                ResponseStatus.TIMEOUT,
                exc,
                retryable=True,
                t0=t0,
            )
        except anthropic.RateLimitError as exc:
            return _failure_result(
                self.provider_name,
                model,
                self.execution_kind,
                ResponseStatus.RATE_LIMIT,
                exc,
                retryable=True,
                t0=t0,
            )
        except (anthropic.InternalServerError, anthropic.APIConnectionError) as exc:
            return _failure_result(
                self.provider_name,
                model,
                self.execution_kind,
                ResponseStatus.API_FAILURE,
                exc,
                retryable=True,
                t0=t0,
            )
        except (
            anthropic.AuthenticationError,
            anthropic.BadRequestError,
            anthropic.NotFoundError,
            anthropic.PermissionDeniedError,
        ) as exc:
            return _failure_result(
                self.provider_name,
                model,
                self.execution_kind,
                ResponseStatus.API_FAILURE,
                exc,
                retryable=False,
                t0=t0,
            )
        except anthropic.APIStatusError as exc:
            retryable = getattr(exc, "status_code", 500) in (408, 429, 500, 502, 503, 504, 529)
            cat = (
                ResponseStatus.RATE_LIMIT
                if getattr(exc, "status_code", 0) == 429
                else ResponseStatus.API_FAILURE
            )
            return _failure_result(
                self.provider_name,
                model,
                self.execution_kind,
                cat,
                exc,
                retryable=retryable,
                t0=t0,
            )
        except Exception as exc:
            return _failure_result(
                self.provider_name,
                model,
                self.execution_kind,
                ResponseStatus.API_FAILURE,
                exc,
                retryable=False,
                t0=t0,
            )

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        text_parts = [
            getattr(blk, "text", "")
            for blk in getattr(response, "content", []) or []
            if getattr(blk, "type", "") == "text"
        ]
        raw_text = "\n".join(part for part in text_parts if part)
        usage = getattr(response, "usage", None)
        in_tok = getattr(usage, "input_tokens", None) if usage is not None else None
        out_tok = getattr(usage, "output_tokens", None) if usage is not None else None
        ret_model = getattr(response, "model", None) or model
        return ProviderCallResult(
            provider=self.provider_name,
            requested_model=model,
            returned_model=ret_model,
            execution_kind=self.execution_kind,
            success=True,
            raw_response=raw_text,
            latency_ms=latency_ms,
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=estimate_cost_usd(ret_model, in_tok, out_tok, self.pricing_table),
        )


class GeminiProvider(BaseModelProvider):
    """Official Google GenAI SDK multimodal adapter (`google.genai.Client`)."""

    provider_name = ProviderName.GEMINI
    execution_kind = ExecutionKind.LIVE
    env_var_name = "GEMINI_API_KEY"

    def get_capabilities(self, env: dict[str, str] | None = None) -> ProviderCapabilities:
        try:
            from google import genai  # noqa: F401

            sdk_ok = True
        except ImportError:
            sdk_ok = False
        return ProviderCapabilities(
            provider=self.provider_name,
            execution_kind=self.execution_kind,
            supports_images=True,
            supports_system_prompt=True,
            supports_json_instruction=True,
            supports_temperature_zero=True,
            sdk_installed=sdk_ok,
            credentials_configured=_has_env_credential(self.env_var_name or "", env=env),
            env_var_name=self.env_var_name,
        )

    def _build_contents_and_config(
        self, request: ProviderCallRequest, *, model: str = ""
    ) -> tuple[list[Any], Any]:
        from google.genai import types

        parts: list[Any] = []
        if request.evaluation_mode == EvaluationMode.IMAGE and request.image_bytes is not None:
            parts.append(
                types.Part.from_bytes(
                    data=request.image_bytes,
                    mime_type=request.image_media_type,
                )
            )
        parts.append(request.user_prompt)
        cfg_kwargs: dict[str, Any] = {
            "system_instruction": request.system_prompt,
            "temperature": 0.0,
            "max_output_tokens": request.max_output_tokens,
            "http_options": types.HttpOptions(
                timeout=max(1000, int(request.timeout_seconds * 1000))
            ),
        }
        if "2.5" in model:
            cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
        cfg = types.GenerateContentConfig(**cfg_kwargs)
        return parts, cfg

    def invoke(self, request: ProviderCallRequest, *, model: str) -> ProviderCallResult:
        self.validate_model(model, mode=request.evaluation_mode)
        api_key = _get_env_credential(self.env_var_name or "GEMINI_API_KEY")
        import httpx
        from google import genai
        from google.genai import errors as genai_errors
        from google.genai import types

        hc = httpx.Client(
            transport=httpx.HTTPTransport(local_address="0.0.0.0"),
            timeout=request.timeout_seconds,
        )
        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(httpx_client=hc),
        )
        contents, cfg = self._build_contents_and_config(request, model=model)
        t0 = time.perf_counter()
        try:
            response = client.models.generate_content(model=model, contents=contents, config=cfg)
        except TimeoutError as exc:
            return _failure_result(
                self.provider_name,
                model,
                self.execution_kind,
                ResponseStatus.TIMEOUT,
                exc,
                retryable=True,
                t0=t0,
            )
        except genai_errors.APIError as exc:
            code = getattr(exc, "code", 500) or 500
            if code == 429:
                cat, retryable = ResponseStatus.RATE_LIMIT, True
            elif code in (408, 504):
                cat, retryable = ResponseStatus.TIMEOUT, True
            elif code >= 500:
                cat, retryable = ResponseStatus.API_FAILURE, True
            else:
                cat, retryable = ResponseStatus.API_FAILURE, False
            return _failure_result(
                self.provider_name,
                model,
                self.execution_kind,
                cat,
                exc,
                retryable=retryable,
                t0=t0,
            )
        except Exception as exc:
            is_to = "timeout" in type(exc).__name__.lower() or "timed out" in str(exc).lower()
            return _failure_result(
                self.provider_name,
                model,
                self.execution_kind,
                ResponseStatus.TIMEOUT if is_to else ResponseStatus.API_FAILURE,
                exc,
                retryable=is_to,
                t0=t0,
            )
        finally:
            hc.close()

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        raw_text = getattr(response, "text", None) or ""
        usage = getattr(response, "usage_metadata", None)
        in_tok = getattr(usage, "prompt_token_count", None) if usage is not None else None
        out_tok = getattr(usage, "candidates_token_count", None) if usage is not None else None
        ret_model = getattr(response, "model_version", None) or model
        return ProviderCallResult(
            provider=self.provider_name,
            requested_model=model,
            returned_model=ret_model,
            execution_kind=self.execution_kind,
            success=True,
            raw_response=raw_text,
            latency_ms=latency_ms,
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=estimate_cost_usd(ret_model, in_tok, out_tok, self.pricing_table),
        )


class OpenAIProvider(BaseModelProvider):
    """Official OpenAI Python SDK multimodal adapter (`openai.OpenAI`)."""

    provider_name = ProviderName.OPENAI
    execution_kind = ExecutionKind.LIVE
    env_var_name = "OPENAI_API_KEY"

    def get_capabilities(self, env: dict[str, str] | None = None) -> ProviderCapabilities:
        try:
            import openai  # noqa: F401

            sdk_ok = True
        except ImportError:
            sdk_ok = False
        return ProviderCapabilities(
            provider=self.provider_name,
            execution_kind=self.execution_kind,
            supports_images=True,
            supports_system_prompt=True,
            supports_json_instruction=True,
            supports_temperature_zero=True,
            sdk_installed=sdk_ok,
            credentials_configured=_has_env_credential(self.env_var_name or "", env=env),
            env_var_name=self.env_var_name,
        )

    def _build_chat_payload(
        self, request: ProviderCallRequest, *, model: str
    ) -> dict[str, Any]:
        user_content: list[dict[str, Any]] = []
        if request.evaluation_mode == EvaluationMode.IMAGE and request.image_bytes is not None:
            b64 = base64.standard_b64encode(request.image_bytes).decode("ascii")
            user_content.append(
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{request.image_media_type};base64,{b64}",
                        "detail": "high",
                    },
                }
            )
        user_content.append({"type": "text", "text": request.user_prompt})
        return {
            "model": model,
            "temperature": 0.0,
            "max_completion_tokens": request.max_output_tokens,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": user_content},
            ],
        }

    def invoke(self, request: ProviderCallRequest, *, model: str) -> ProviderCallResult:
        self.validate_model(model, mode=request.evaluation_mode)
        api_key = _get_env_credential(self.env_var_name or "OPENAI_API_KEY")
        import openai

        client = openai.OpenAI(api_key=api_key, timeout=request.timeout_seconds)
        payload = self._build_chat_payload(request, model=model)
        t0 = time.perf_counter()
        try:
            response = client.chat.completions.create(**payload)
        except openai.APITimeoutError as exc:
            return _failure_result(
                self.provider_name,
                model,
                self.execution_kind,
                ResponseStatus.TIMEOUT,
                exc,
                retryable=True,
                t0=t0,
            )
        except openai.RateLimitError as exc:
            return _failure_result(
                self.provider_name,
                model,
                self.execution_kind,
                ResponseStatus.RATE_LIMIT,
                exc,
                retryable=True,
                t0=t0,
            )
        except (openai.InternalServerError, openai.APIConnectionError) as exc:
            return _failure_result(
                self.provider_name,
                model,
                self.execution_kind,
                ResponseStatus.API_FAILURE,
                exc,
                retryable=True,
                t0=t0,
            )
        except (
            openai.AuthenticationError,
            openai.BadRequestError,
            openai.NotFoundError,
            openai.PermissionDeniedError,
        ) as exc:
            return _failure_result(
                self.provider_name,
                model,
                self.execution_kind,
                ResponseStatus.API_FAILURE,
                exc,
                retryable=False,
                t0=t0,
            )
        except Exception as exc:
            return _failure_result(
                self.provider_name,
                model,
                self.execution_kind,
                ResponseStatus.API_FAILURE,
                exc,
                retryable=False,
                t0=t0,
            )

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        choices = getattr(response, "choices", []) or []
        msg = choices[0].message if choices else None
        raw_text = getattr(msg, "content", None) or ""
        usage = getattr(response, "usage", None)
        in_tok = getattr(usage, "prompt_tokens", None) if usage is not None else None
        out_tok = getattr(usage, "completion_tokens", None) if usage is not None else None
        ret_model = getattr(response, "model", None) or model
        return ProviderCallResult(
            provider=self.provider_name,
            requested_model=model,
            returned_model=ret_model,
            execution_kind=self.execution_kind,
            success=True,
            raw_response=raw_text,
            latency_ms=latency_ms,
            input_tokens=in_tok,
            output_tokens=out_tok,
            estimated_cost_usd=estimate_cost_usd(ret_model, in_tok, out_tok, self.pricing_table),
        )


MockHandler = Callable[[ProviderCallRequest, int], ProviderCallResult]


class MockProvider(BaseModelProvider):
    """Deterministic infrastructure test provider (always labeled MOCK)."""

    provider_name = ProviderName.MOCK
    execution_kind = ExecutionKind.MOCK
    env_var_name = None

    def __init__(
        self,
        *,
        handler: MockHandler | None = None,
        pricing_table: dict[str, ModelPricing] | None = None,
    ) -> None:
        super().__init__(pricing_table=pricing_table)
        self._handler = handler
        self._lock = threading.Lock()
        self._attempts: dict[tuple[str, str], int] = {}

    def get_capabilities(self, env: dict[str, str] | None = None) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider=self.provider_name,
            execution_kind=ExecutionKind.MOCK,
            supports_images=True,
            supports_system_prompt=True,
            supports_json_instruction=True,
            supports_temperature_zero=True,
            sdk_installed=True,
            credentials_configured=True,
            env_var_name=None,
        )

    def invoke(self, request: ProviderCallRequest, *, model: str) -> ProviderCallResult:
        self.validate_model(model, mode=request.evaluation_mode)
        key = (request.task_id, request.evaluation_mode.value)
        with self._lock:
            attempt = self._attempts.get(key, 0) + 1
            self._attempts[key] = attempt

        if self._handler is not None:
            res = self._handler(request, attempt)
            return res.model_copy(
                update={
                    "provider": ProviderName.MOCK,
                    "execution_kind": ExecutionKind.MOCK,
                    "requested_model": model,
                }
            )

        # Default deterministic placeholder responses by AnswerType (for smoke/CLI verification)
        placeholder: dict[AnswerType, str] = {
            AnswerType.BOOLEAN: '{"answer": true}',
            AnswerType.INTEGER: '{"answer": 2}',
            AnswerType.CATEGORICAL: '{"answer": "open"}',
            AnswerType.HOP_COUNT: '{"answer": 3}',
            AnswerType.COMPONENT_ID: '{"answer": "T01"}',
            AnswerType.COMPONENT_SET: '{"answer": ["T01"]}',
            AnswerType.COMPONENT_PATH: '{"answer": ["T01", "T02"]}',
        }
        return ProviderCallResult(
            provider=ProviderName.MOCK,
            requested_model=model,
            returned_model=f"{model}-mock",
            execution_kind=ExecutionKind.MOCK,
            success=True,
            raw_response=placeholder[request.answer_type],
            latency_ms=1.5,
            input_tokens=120 if request.evaluation_mode == EvaluationMode.IMAGE else 65,
            output_tokens=12,
            estimated_cost_usd=None,
        )


def _failure_result(
    provider: ProviderName,
    model: str,
    execution_kind: ExecutionKind,
    status: ResponseStatus,
    exc: Exception,
    *,
    retryable: bool,
    t0: float,
) -> ProviderCallResult:
    return ProviderCallResult(
        provider=provider,
        requested_model=model,
        returned_model=None,
        execution_kind=execution_kind,
        success=False,
        error_category=status,
        error_message=_sanitize_error_message(exc),
        retryable=retryable,
        latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
    )


def create_provider(
    provider: ProviderName | str,
    *,
    pricing_table: dict[str, ModelPricing] | None = None,
    mock_handler: MockHandler | None = None,
) -> BaseModelProvider:
    """Instantiate a provider adapter without ever substituting Mock for a live provider."""
    pname = ProviderName(provider)
    if pname == ProviderName.ANTHROPIC:
        return AnthropicProvider(pricing_table=pricing_table)
    if pname == ProviderName.GEMINI:
        return GeminiProvider(pricing_table=pricing_table)
    if pname == ProviderName.OPENAI:
        return OpenAIProvider(pricing_table=pricing_table)
    if pname == ProviderName.MOCK:
        return MockProvider(handler=mock_handler, pricing_table=pricing_table)
    raise UnsupportedCapabilityError(f"Unsupported provider: {provider!r}")


def list_provider_statuses(
    env: dict[str, str] | None = None,
) -> list[ProviderCapabilities]:
    """Return capabilities & boolean credential status for all registered providers."""
    return [
        AnthropicProvider().get_capabilities(env=env),
        GeminiProvider().get_capabilities(env=env),
        OpenAIProvider().get_capabilities(env=env),
        MockProvider().get_capabilities(env=env),
    ]
