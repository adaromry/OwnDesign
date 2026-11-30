"""Settings errors end up in deployment logs, so they must never carry a configured value."""

import pytest
from pydantic import ValidationError

from app.db import Settings


def test_a_missing_setting_is_named_without_printing_the_others(monkeypatch):
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "marker-publishable")
    monkeypatch.setenv("OPENAI_API_KEY", "marker-openai")

    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None)

    text = str(error.value)
    assert "supabase_secret_key" in text
    assert "marker-" not in text and "input_value" not in text
