from unittest.mock import Mock

import pytest
from pydantic import BaseModel

import llm_service as service


@pytest.fixture
def providers(monkeypatch):
    gemini = Mock()
    groq = Mock()

    monkeypatch.setattr(service, "generate_with_gemini", gemini)
    monkeypatch.setattr(service, "generate_with_groq", groq)
    monkeypatch.setattr(service, "PRIMARY_PROVIDER", "gemini")

    return gemini, groq


def test_primary_provider_success(providers):
    gemini, groq = providers

    gemini.return_value = "Gemini response"

    assert service.generate_text("Test") == "Gemini response"

    gemini.assert_called_once_with("Test", None)
    groq.assert_not_called()


def test_provider_fallback(providers):
    gemini, groq = providers

    gemini.side_effect = RuntimeError("Provider unavailable")
    groq.return_value = "Groq fallback response"

    assert service.generate_text("Test") == "Groq fallback response"

    gemini.assert_called_once()
    groq.assert_called_once()


def test_reverse_provider_order(providers, monkeypatch):
    gemini, groq = providers

    monkeypatch.setattr(service, "PRIMARY_PROVIDER", "groq")

    groq.return_value = "Groq response"

    assert service.generate_text("Test") == "Groq response"

    gemini.assert_not_called()


@pytest.mark.parametrize("empty_response", ["", "   ", None])
def test_empty_response_fallback(providers, empty_response):
    gemini, groq = providers

    gemini.return_value = empty_response
    groq.return_value = "Valid response"

    assert service.generate_text("Test") == "Valid response"


def test_all_providers_fail(providers):
    gemini, groq = providers

    gemini.side_effect = RuntimeError("Gemini unavailable")
    groq.side_effect = RuntimeError("Groq unavailable")

    with pytest.raises(service.LLMGenerationError):
        service.generate_text("Test")


def test_invalid_primary_provider(providers, monkeypatch):
    monkeypatch.setattr(service, "PRIMARY_PROVIDER", "invalid")

    with pytest.raises(
        service.LLMGenerationError,
        match="Invalid primary LLM provider",
    ):
        service.generate_text("Test")


class ResearchResponse(BaseModel):
    answer: str
    confidence: float


def test_structured_response(providers):
    gemini, groq = providers

    gemini.return_value = (
        '{"answer": "Redis", "confidence": 0.95}'
    )

    result = service.generate_text(
        "Test", ResearchResponse
    )

    parsed = ResearchResponse.model_validate_json(result)

    assert parsed.answer == "Redis"
    assert parsed.confidence == 0.95

    groq.assert_not_called()


def test_invalid_structured_response_fallback(providers):
    gemini, groq = providers

    gemini.return_value = "Invalid JSON"

    groq.return_value = (
        '{"answer": "Kafka", "confidence": 0.90}'
    )

    result = service.generate_text(
        "Test", ResearchResponse
    )

    parsed = ResearchResponse.model_validate_json(result)

    assert parsed.answer == "Kafka"

    groq.assert_called_once_with(
        "Test", ResearchResponse
    )


def test_missing_gemini_key(monkeypatch):
    monkeypatch.setattr(service, "GEMINI_API_KEY", None)

    with pytest.raises(
        service.LLMGenerationError,
        match="Gemini API key is missing",
    ):
        service.generate_with_gemini("Test")


def test_missing_groq_key(monkeypatch):
    monkeypatch.setattr(service, "GROQ_API_KEY", None)

    with pytest.raises(
        service.LLMGenerationError,
        match="Groq API key is missing",
    ):
        service.generate_with_groq("Test")
