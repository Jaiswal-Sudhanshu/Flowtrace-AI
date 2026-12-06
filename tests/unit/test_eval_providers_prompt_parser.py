"""Unit tests for Phase 06 providers, credential safety, prompt isolation, and parser."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from flowtrace.evaluation.parser import parse_model_response, score_parsed_answer
from flowtrace.evaluation.prompt import (
    PROMPT_VERSION,
    build_model_payload,
    compute_prompt_hash,
)
from flowtrace.evaluation.providers import (
    AnthropicProvider,
    GeminiProvider,
    MockProvider,
    OpenAIProvider,
    ProviderCredentialError,
    UnsupportedCapabilityError,
    create_provider,
    estimate_cost_usd,
)
from flowtrace.schemas.evaluation import (
    EvaluationMode,
    ExecutionKind,
    ModelPricing,
    ProviderName,
    ResponseStatus,
)
from flowtrace.schemas.task import AnswerType, ModelFacingTask


def _sample_model_task(tmp_path: Path) -> ModelFacingTask:
    img_dir = tmp_path / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    # 1x1 valid header PNG bytes
    (img_dir / "img_abc123456789.png").write_bytes(b"\x89PNG\r\n\x1a\nFAKEPNG")
    return ModelFacingTask(
        task_id="ft_abc123456789",
        image_path="images/img_abc123456789.png",
        question="Which destination tanks receive flow from T01?",
        answer_type=AnswerType.COMPONENT_SET,
        response_format_instructions='Return JSON: {"answer": ["T02"]}',
    )


def test_prompt_isolation_image_vs_question_only(tmp_path: Path) -> None:
    task = _sample_model_task(tmp_path)
    img_req = build_model_payload(
        task,
        dataset_dir=tmp_path,
        evaluation_mode=EvaluationMode.IMAGE,
        max_output_tokens=256,
        timeout_seconds=30.0,
    )
    assert img_req.image_bytes is not None
    assert img_req.task_id in img_req.user_prompt
    assert "reference_answer" not in img_req.user_prompt
    assert "pair_id" not in img_req.user_prompt

    txt_req = build_model_payload(
        task,
        dataset_dir=tmp_path,
        evaluation_mode=EvaluationMode.QUESTION_ONLY,
        max_output_tokens=256,
        timeout_seconds=30.0,
    )
    assert txt_req.image_bytes is None
    assert "No diagram image is provided" in txt_req.user_prompt
    assert len(compute_prompt_hash()) == 16
    assert PROMPT_VERSION == "flowtrace_eval_v1.0"

    with pytest.raises(TypeError, match="ModelFacingTask"):
        build_model_payload(
            {"task_id": "x"},  # type: ignore[arg-type]
            dataset_dir=tmp_path,
            evaluation_mode=EvaluationMode.IMAGE,
            max_output_tokens=256,
            timeout_seconds=30.0,
        )


def test_missing_credentials_fail_explicitly_without_mock_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for var in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.chdir(tmp_path)

    req = build_model_payload(
        _sample_model_task(tmp_path),
        dataset_dir=tmp_path,
        evaluation_mode=EvaluationMode.QUESTION_ONLY,
        max_output_tokens=128,
        timeout_seconds=10.0,
    )

    for pname, model in (
        (ProviderName.ANTHROPIC, "claude-sonnet-4-20250514"),
        (ProviderName.GEMINI, "gemini-2.5-flash"),
        (ProviderName.OPENAI, "gpt-4o"),
    ):
        adapter = create_provider(pname)
        assert adapter.execution_kind == ExecutionKind.LIVE
        assert adapter.get_capabilities(env={}).credentials_configured is False
        with pytest.raises(ProviderCredentialError):
            adapter.invoke(req, model=model)


def test_unsupported_model_rejected_and_not_substituted(tmp_path: Path) -> None:
    adapter = OpenAIProvider()
    req = build_model_payload(
        _sample_model_task(tmp_path),
        dataset_dir=tmp_path,
        evaluation_mode=EvaluationMode.IMAGE,
        max_output_tokens=128,
        timeout_seconds=10.0,
    )
    with pytest.raises(UnsupportedCapabilityError):
        adapter.validate_model("gpt-3.5-turbo", mode=EvaluationMode.IMAGE)
    with pytest.raises(UnsupportedCapabilityError):
        adapter.invoke(req, model="text-embedding-3-large")


def test_mocked_sdk_request_construction_and_usage(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    task = _sample_model_task(tmp_path)
    img_req = build_model_payload(
        task,
        dataset_dir=tmp_path,
        evaluation_mode=EvaluationMode.IMAGE,
        max_output_tokens=200,
        timeout_seconds=25.0,
    )
    txt_req = build_model_payload(
        task,
        dataset_dir=tmp_path,
        evaluation_mode=EvaluationMode.QUESTION_ONLY,
        max_output_tokens=200,
        timeout_seconds=25.0,
    )

    # 1. Mock Anthropic SDK
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-secret-123456")
    import anthropic

    fake_ant_client = MagicMock()
    fake_ant_client.messages.create.return_value = SimpleNamespace(
        model="claude-sonnet-4-20250514",
        content=[SimpleNamespace(type="text", text='{"answer": ["T02"]}')],
        usage=SimpleNamespace(input_tokens=150, output_tokens=10),
    )
    monkeypatch.setattr(anthropic, "Anthropic", lambda **kw: fake_ant_client)
    ant_res = AnthropicProvider().invoke(img_req, model="claude-sonnet-4-20250514")
    assert ant_res.success is True
    assert ant_res.returned_model == "claude-sonnet-4-20250514"
    assert ant_res.input_tokens == 150
    ant_call = fake_ant_client.messages.create.call_args.kwargs
    inspect.signature(anthropic.resources.messages.Messages.create).bind(None, **ant_call)
    assert ant_call["messages"][0]["content"][0]["type"] == "image"
    assert ant_call["messages"][0]["content"][1]["type"] == "text"
    # Verify question-only omits image block
    AnthropicProvider().invoke(txt_req, model="claude-sonnet-4-20250514")
    ant_txt_call = fake_ant_client.messages.create.call_args.kwargs
    assert len(ant_txt_call["messages"][0]["content"]) == 1
    assert ant_txt_call["messages"][0]["content"][0]["type"] == "text"

    # 2. Mock OpenAI SDK
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai-secret-123456")
    import openai

    fake_oai_client = MagicMock()
    fake_oai_client.chat.completions.create.return_value = SimpleNamespace(
        model="gpt-4o-2024-11-20",
        choices=[SimpleNamespace(message=SimpleNamespace(content='{"answer": ["T02"]}'))],
        usage=SimpleNamespace(prompt_tokens=220, completion_tokens=12),
    )
    monkeypatch.setattr(openai, "OpenAI", lambda **kw: fake_oai_client)
    oai_res = OpenAIProvider().invoke(img_req, model="gpt-4o")
    assert oai_res.success is True
    assert oai_res.returned_model == "gpt-4o-2024-11-20"
    oai_call = fake_oai_client.chat.completions.create.call_args.kwargs
    inspect.signature(openai.resources.chat.completions.Completions.create).bind(None, **oai_call)
    assert oai_call["messages"][1]["content"][0]["type"] == "image_url"

    # 3. Mock Google GenAI SDK
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-secret-123456")
    from google import genai

    fake_gem_client = MagicMock()
    fake_gem_client.models.generate_content.return_value = SimpleNamespace(
        text='{"answer": ["T02"]}',
        model_version="gemini-2.5-flash",
        usage_metadata=SimpleNamespace(prompt_token_count=180, candidates_token_count=9),
    )
    monkeypatch.setattr(genai, "Client", lambda **kw: fake_gem_client)
    gem_res = GeminiProvider().invoke(img_req, model="gemini-2.5-flash")
    assert gem_res.success is True
    gem_call = fake_gem_client.models.generate_content.call_args.kwargs
    assert len(gem_call["contents"]) == 2  # image Part + text prompt

    # Verify pricing returns None unless reliably configured, and computes cleanly when provided
    assert estimate_cost_usd("gpt-4o", 1000, 100, None) is None
    pricing = {"gpt-4o": ModelPricing(input_per_million_usd=2.5, output_per_million_usd=10.0)}
    assert estimate_cost_usd("gpt-4o", 1_000_000, 500_000, pricing) == 7.5


def test_secret_sanitization_and_api_error_classification(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "sk-ant-very-secret-sentinel-token"
    monkeypatch.setenv("ANTHROPIC_API_KEY", secret)
    import anthropic

    class _FakeTimeoutClient:
        def __init__(self, **kwargs: object) -> None:
            self.messages = SimpleNamespace(create=self._raise_timeout)

        def _raise_timeout(self, **kwargs: object) -> None:
            raise anthropic.APITimeoutError(request=MagicMock())

    monkeypatch.setattr(anthropic, "Anthropic", _FakeTimeoutClient)
    req = build_model_payload(
        _sample_model_task(tmp_path),
        dataset_dir=tmp_path,
        evaluation_mode=EvaluationMode.QUESTION_ONLY,
        max_output_tokens=100,
        timeout_seconds=5.0,
    )
    res = AnthropicProvider().invoke(req, model="claude-sonnet-4-20250514")
    assert res.success is False
    assert res.error_category == ResponseStatus.TIMEOUT
    assert res.retryable is True
    assert secret not in (res.error_message or "")

    # Also verify create_provider('mock') enforces MOCK execution kind
    mock_p = create_provider("mock")
    assert isinstance(mock_p, MockProvider)
    assert mock_p.execution_kind == ExecutionKind.MOCK


def test_strict_response_parser_and_scoring() -> None:
    # Valid types
    assert parse_model_response('{"answer": true}', AnswerType.BOOLEAN).parsed_answer is True
    assert (
        parse_model_response('```json\n{"answer": 4}\n```', AnswerType.INTEGER).parsed_answer
        == 4
    )
    assert (
        parse_model_response('{"answer": "open"}', AnswerType.CATEGORICAL).parsed_answer
        == "open"
    )
    assert (
        parse_model_response('{"answer": "unreachable"}', AnswerType.HOP_COUNT).parsed_answer
        == "UNREACHABLE"
    )
    assert parse_model_response('{"answer": "V01"}', AnswerType.COMPONENT_ID).parsed_answer == "V01"
    r_set = parse_model_response('{"answer": ["T03", "T01"]}', AnswerType.COMPONENT_SET)
    assert r_set.valid is True and r_set.parsed_answer == ["T01", "T03"]
    assert score_parsed_answer(AnswerType.COMPONENT_SET, r_set.parsed_answer, ["T01", "T03"])

    r_path = parse_model_response('{"answer": ["T01", "P01", "T02"]}', AnswerType.COMPONENT_PATH)
    assert r_path.valid is True
    assert not score_parsed_answer(
        AnswerType.COMPONENT_PATH, r_path.parsed_answer, ["T02", "P01", "T01"]
    )

    # Strict rejections: prose substring extraction, wrong bool/int coercion, invalid component ID
    assert parse_model_response('The answer is {"answer": true}', AnswerType.BOOLEAN).valid is False
    assert parse_model_response('{"answer": 1}', AnswerType.BOOLEAN).valid is False
    assert parse_model_response('{"answer": true}', AnswerType.INTEGER).valid is False
    assert parse_model_response('{"answer": "pump 1"}', AnswerType.COMPONENT_ID).valid is False
    assert (
        parse_model_response('{"answer": ["T01", "T01"]}', AnswerType.COMPONENT_SET).valid
        is False
    )
    assert parse_model_response('{"result": 3}', AnswerType.INTEGER).valid is False
    assert parse_model_response(json.dumps([1, 2]), AnswerType.INTEGER).valid is False
