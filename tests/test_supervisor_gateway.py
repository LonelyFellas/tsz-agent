from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from tsz_agent.supervisor import gateway


@pytest.mark.parametrize(
    ("choices", "expected_code", "expected_output"),
    [
        ([], "model_incomplete", None),
        (
            [
                SimpleNamespace(
                    finish_reason="length", message=SimpleNamespace(content="private output")
                )
            ],
            "model_incomplete",
            None,
        ),
        (
            [
                SimpleNamespace(
                    finish_reason="stop", message=SimpleNamespace(content="private output")
                )
            ],
            "model_json_invalid",
            None,
        ),
        (
            [
                SimpleNamespace(
                    finish_reason="stop", message=SimpleNamespace(content='{"items":[]}')
                )
            ],
            None,
            {"items": []},
        ),
    ],
)
async def test_model_failure_receipt_is_sanitized(
    settings, monkeypatch, choices, expected_code, expected_output
):
    settings.deepseek_api_key = SecretStr("test-only")

    class Client:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=self)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def create(self, **kwargs):
            return SimpleNamespace(model="test", usage=None, choices=choices)

    monkeypatch.setattr(gateway, "AsyncOpenAI", Client)
    result, receipt = await gateway.complete(settings, "instruction", {}, classify_failure=True)
    assert result == expected_output
    assert receipt.get("failure_code") == expected_code
    assert "private output" not in str(receipt)
