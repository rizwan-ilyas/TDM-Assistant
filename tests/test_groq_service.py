"""User-facing messages from the AI interpretation service."""

from types import SimpleNamespace

import pytest

import services.groq_service as groq_service
from services.groq_service import GroqServiceError, generate_ai_interpretation


@pytest.mark.parametrize("secrets", [{}, {"GROQ_API_KEY": ""}])
def test_missing_or_empty_key_is_reported_as_not_configured(monkeypatch, secrets):
    monkeypatch.setattr(groq_service, "st", SimpleNamespace(secrets=secrets))

    with pytest.raises(GroqServiceError) as caught:
        generate_ai_interpretation({"patient_id": "DEMO-001"}, {})

    error = caught.value
    assert error.not_configured
    assert str(error) == "AI interpretation is not available in this setup."
    assert "GROQ_API_KEY" in error.developer_detail


def test_service_failure_hides_raw_error(monkeypatch):
    class FailingGroq:
        def __init__(self, api_key):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def create(self, **kwargs):
            raise RuntimeError("rate_limit_exceeded for org xyz")

    monkeypatch.setattr(groq_service, "st", SimpleNamespace(secrets={"GROQ_API_KEY": "test"}))
    monkeypatch.setattr(groq_service, "Groq", FailingGroq)

    with pytest.raises(GroqServiceError) as caught:
        generate_ai_interpretation({"patient_id": "DEMO-001"}, {})

    assert "rate_limit" not in str(caught.value)
    assert not caught.value.not_configured
    assert "rate_limit_exceeded" in caught.value.developer_detail
