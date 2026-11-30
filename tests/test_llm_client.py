import os
from unittest.mock import Mock

import pytest
import requests

from alphasift.config import Config
from alphasift.llm_client import LLMAttempt, LLMClientError, build_attempts, complete
from alphasift.models import Pick
from alphasift.ranker import _call_llm, rank_candidates_with_metadata


@pytest.fixture(autouse=True)
def isolated_llm_env(monkeypatch):
    prefixes = (
        "LLM_",
        "OPENAI_",
        "GEMINI_",
        "DEEPSEEK_",
        "ANTHROPIC_",
        "OLLAMA_",
        "OPENROUTER_",
        "DASHSCOPE_",
        "QWEN_",
        "ZHIPU_",
        "ZAI_",
        "MOONSHOT_",
        "AIHUBMIX_",
    )
    for name in os.environ.copy():
        if name.startswith(prefixes):
            monkeypatch.delenv(name)
    monkeypatch.setattr("alphasift.config._load_env_file", lambda: None)


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({"DEEPSEEK_API_KEY": "test-key"}, [("https://api.deepseek.com", "deepseek-chat", "test-key")]),
        (
            {"GEMINI_API_KEY": "test-key", "GEMINI_MODEL": "custom-gemini"},
            [("https://generativelanguage.googleapis.com/v1beta/openai", "custom-gemini", "test-key")],
        ),
        (
            {"GEMINI_API_KEYS": "key-1, key-2,,key-1", "GEMINI_API_KEY": "unused"},
            [
                ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-3.8-flash", "key-1"),
                ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-3.8-flash", "key-2"),
                ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-4-hydrogen", "key-1"),
                ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-4-hydrogen", "key-2"),
            ],
        ),
        ({"OPENAI_API_KEY": "test-key"}, [("https://api.openai.com/v1", "gpt-4o-mini", "test-key")]),
        (
            {"OPENAI_API_KEY": "test-key", "OPENAI_BASE_URL": "https://example.test/v1/", "OPENAI_MODEL": "other"},
            [("https://example.test/v1", "other", "test-key")],
        ),
        (
            {"OLLAMA_API_BASE": "http://ollama:11434/", "OLLAMA_MODEL": "qwen:8b", "OPENAI_API_KEY": "unused"},
            [("http://ollama:11434/v1", "qwen:8b", "")],
        ),
        (
            {"LLM_MODEL": "ollama/qwen:8b", "OLLAMA_API_BASE": "http://ollama:11434/v1/"},
            [("http://ollama:11434/v1", "qwen:8b", "")],
        ),
        ({"LLM_MODEL": "ollama/qwen:8b"}, [("http://localhost:11434/v1", "qwen:8b", "")]),
        (
            {"AIHUBMIX_KEY": "test-key", "OPENAI_API_KEY": "unused"},
            [("https://aihubmix.com/v1", "gpt-4o-mini", "test-key")],
        ),
        (
            {"AIHUBMIX_KEY": "test-key", "AIHUBMIX_BASE_URL": "https://example.test/v1", "OPENAI_API_KEY": "unused"},
            [("https://example.test/v1", "gpt-4o-mini", "test-key")],
        ),
        (
            {
                "LLM_API_KEY": "legacy-key",
                "LLM_MODEL": "vendor/model",
                "LLM_BASE_URL": "https://example.test/v1",
                "OPENAI_API_KEY": "unused",
                "OPENAI_BASE_URL": "unused",
            },
            [("https://example.test/v1", "vendor/model", "legacy-key")],
        ),
        (
            {
                "LLM_MODEL": "openai/vendor/model",
                "OPENAI_API_KEY": "test-key",
                "OPENAI_BASE_URL": "https://example.test/v1",
            },
            [("https://example.test/v1", "vendor/model", "test-key")],
        ),
        (
            {
                "LLM_MODEL": "gemini/custom",
                "LLM_API_KEY": "override",
                "GEMINI_API_KEYS": "override,unused",
                "OPENAI_BASE_URL": "https://example.test/v1",
            },
            [("https://example.test/v1", "custom", "override")],
        ),
        (
            {
                "LLM_CHANNELS": "disabled,local",
                "LLM_DISABLED_ENABLED": "false",
                "LLM_DISABLED_MODELS": "unused",
                "LLM_LOCAL_BASE_URL": "https://example.test/v1",
                "LLM_LOCAL_MODELS": "first,second",
                "LLM_LOCAL_API_KEY": "local-key",
            },
            [
                ("https://example.test/v1", "first", "local-key"),
                ("https://example.test/v1", "second", "local-key"),
            ],
        ),
    ],
)
def test_compatibility_env_resolves_attempts(monkeypatch, env, expected):
    for key, value in env.items():
        monkeypatch.setenv(key, value)

    config = Config.from_env()

    assert config.has_llm_config()
    assert _attempts(config) == [LLMAttempt(*attempt) for attempt in expected]


@pytest.mark.parametrize(
    ("model", "key_name", "base_url", "name"),
    [
        ("anthropic/claude-model", "ANTHROPIC_API_KEY", "https://api.anthropic.com/v1", "claude-model"),
        (
            "openrouter/anthropic/claude-model",
            "OPENROUTER_API_KEY",
            "https://openrouter.ai/api/v1",
            "anthropic/claude-model",
        ),
        (
            "dashscope/qwen-plus",
            "DASHSCOPE_API_KEY",
            "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "qwen-plus",
        ),
        ("qwen/qwen-plus", "QWEN_API_KEY", "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus"),
        ("zhipu/glm", "ZHIPU_API_KEY", "https://open.bigmodel.cn/api/paas/v4", "glm"),
        ("moonshot/kimi", "MOONSHOT_API_KEY", "https://api.moonshot.cn/v1", "kimi"),
        ("aihubmix/gpt", "AIHUBMIX_KEY", "https://aihubmix.com/v1", "gpt"),
    ],
)
def test_provider_prefix_resolves_gateway(monkeypatch, model, key_name, base_url, name):
    monkeypatch.setenv("LLM_MODEL", model)
    monkeypatch.setenv(key_name, "test-key")

    config = Config.from_env()

    assert config.has_llm_config()
    assert _attempts(config) == [LLMAttempt(base_url, name, "test-key")]


def _attempts(config: Config) -> list[LLMAttempt]:
    return build_attempts(
        config.llm_model,
        api_key=config.llm_api_key,
        base_url=config.llm_base_url,
        channels=config.llm_channels,
        fallback_models=config.llm_fallback_models,
    )


def test_channel_keys_and_models_are_tried_before_direct_fallbacks(monkeypatch):
    env = {
        "LLM_MODEL": "openai/first",
        "LLM_API_KEY": "direct-key",
        "LLM_BASE_URL": "https://direct.test/v1",
        "LLM_CHANNELS": "disabled,primary,backup",
        "LLM_DISABLED_ENABLED": "false",
        "LLM_DISABLED_PROTOCOL": "anthropic",
        "LLM_PRIMARY_PROTOCOL": "openai",
        "LLM_PRIMARY_BASE_URL": "https://primary.test/v1",
        "LLM_PRIMARY_API_KEYS": "key-1,key-2",
        "LLM_PRIMARY_API_KEY": "unused",
        "LLM_PRIMARY_MODELS": "first,second,second",
        "LLM_BACKUP_PROTOCOL": "openrouter",
        "LLM_BACKUP_API_KEY": "backup-key",
        "LLM_BACKUP_MODELS": "anthropic/claude-model",
        "DEEPSEEK_API_KEY": "deepseek-key",
        "LLM_FALLBACK_MODELS": "openai/second,deepseek/third,openai/first,deepseek/third",
    }
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    config = Config.from_env()
    expected = [
        LLMAttempt("https://primary.test/v1", "first", "key-1"),
        LLMAttempt("https://primary.test/v1", "first", "key-2"),
        LLMAttempt("https://direct.test/v1", "first", "direct-key"),
        LLMAttempt("https://primary.test/v1", "second", "key-1"),
        LLMAttempt("https://primary.test/v1", "second", "key-2"),
        LLMAttempt("https://openrouter.ai/api/v1", "anthropic/claude-model", "backup-key"),
        LLMAttempt("https://direct.test/v1", "second", "direct-key"),
        LLMAttempt("https://api.deepseek.com", "third", "deepseek-key"),
    ]
    assert _attempts(config) == expected

    unavailable = requests.Response()
    unavailable.status_code = 429
    success = requests.Response()
    success.status_code = 200
    success._content = b'{"choices": [{"message": {"content": "ok"}}]}'
    post = Mock(side_effect=[unavailable] * (len(expected) - 1) + [success])
    monkeypatch.setattr("alphasift.llm_client.requests.post", post)

    assert (
        _call_llm(
            "prompt",
            config.llm_api_key,
            config.llm_model,
            config.llm_base_url,
            channels=config.llm_channels,
            fallback_models=config.llm_fallback_models,
        )
        == "ok"
    )
    assert [
        (call.args[0], call.kwargs["json"]["model"], call.kwargs["headers"]["Authorization"])
        for call in post.call_args_list
    ] == [
        (f"{attempt.base_url}/chat/completions", attempt.model, f"Bearer {attempt.api_key}")
        for attempt in expected
    ]


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"LLM_CHANNELS": "primary", "LLM_PRIMARY_PROTOCOL": "anthropic"}, "LLM_<NAME>_PROTOCOL=openai"),
    ],
)
def test_unsupported_config_degrades_with_migration_message(monkeypatch, env, message):
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    post = Mock()
    monkeypatch.setattr("alphasift.llm_client.requests.post", post)
    config = Config.from_env()
    picks = [Pick(rank=1, code="000001", name="平安银行", screen_score=80, final_score=80)]

    assert config.has_llm_config()
    result = rank_candidates_with_metadata(
        picks,
        "",
        config.llm_api_key,
        config.llm_model,
        config.llm_base_url,
        channels=config.llm_channels,
    )

    assert result.picks == picks
    assert not result.ranked
    assert message in result.errors[0]
    post.assert_not_called()


def test_http_error_carries_status_without_exposing_response_text(monkeypatch):
    response = requests.Response()
    response.status_code = 400
    response._content = b'{"error": {"message": "unsupported response_format with key private-key"}}'
    monkeypatch.setattr("alphasift.llm_client.requests.post", Mock(return_value=response))

    with pytest.raises(LLMClientError, match="LLM HTTP 400") as error:
        complete(
            LLMAttempt("https://example.test/v1", "model", "private-key"),
            messages=[],
            temperature=0.2,
            response_format={"type": "json_object"},
        )

    assert error.value.status_code == 400
    assert error.value.json_mode_rejected
    assert "private-key" not in str(error.value)


def test_http_error_surfaces_redacted_provider_reason(monkeypatch):
    response = requests.Response()
    response.status_code = 404
    response._content = (
        b'{"error": {"message": "model  missing-model not found for key private-key ' + b"x" * 400 + b'"}}'
    )
    monkeypatch.setattr("alphasift.llm_client.requests.post", Mock(return_value=response))

    with pytest.raises(LLMClientError) as error:
        complete(
            LLMAttempt("https://example.test/v1", "missing-model", "private-key"),
            messages=[],
            temperature=0.2,
        )

    message = str(error.value)
    assert message.startswith("LLM HTTP 404 Not Found: model missing-model not found for key ***")
    assert "private-key" not in message
    assert len(message) < 240


def test_keyless_ollama_omits_authorization_and_rejects_malformed_response(monkeypatch):
    response = requests.Response()
    response.status_code = 200
    response._content = b'{"choices": []}'
    post = Mock(return_value=response)
    monkeypatch.setattr("alphasift.llm_client.requests.post", post)

    with pytest.raises(LLMClientError, match="Invalid LLM chat completion response") as error:
        _call_llm("prompt", "", "ollama/local-model", "", json_mode=False)

    assert error.value.status_code == 200
    assert post.call_args.args[0] == "http://localhost:11434/v1/chat/completions"
    assert "Authorization" not in post.call_args.kwargs["headers"]


def test_default_gemini_timeout_falls_through_to_hydrogen(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-gem-key")
    config = Config.from_env()
    success = requests.Response()
    success.status_code = 200
    success._content = b'{"choices": [{"message": {"content": "hydrogen-ok"}}]}'
    post = Mock(side_effect=[requests.Timeout("primary timed out"), success])
    monkeypatch.setattr("alphasift.llm_client.requests.post", post)

    result = _call_llm(
        "prompt",
        config.llm_api_key,
        config.llm_model,
        config.llm_base_url,
        channels=config.llm_channels,
        fallback_models=config.llm_fallback_models,
    )

    assert result == "hydrogen-ok"
    assert [call.kwargs["json"]["model"] for call in post.call_args_list] == [
        "gemini-3.8-flash",
        "gemini-4-hydrogen",
    ]


def test_round9_key_origin_isolation_empty_content_fallback_and_userinfo_block(monkeypatch):
    # 1. GEMINI_API_KEY + OPENAI_BASE_URL must NOT forward Gemini key to OpenAI custom proxy
    monkeypatch.setenv("GEMINI_API_KEY", "gem-secret")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://thirdparty-openai-relay.test/v1")
    cfg = Config.from_env()
    attempts = _attempts(cfg)
    assert all(a.base_url == "https://generativelanguage.googleapis.com/v1beta/openai" for a in attempts)

    # 2. Custom channel base_url without explicit channel api_keys does NOT inherit ambient provider keys
    monkeypatch.setenv("LLM_CHANNELS", "custom")
    monkeypatch.setenv("LLM_CUSTOM_PROTOCOL", "gemini")
    monkeypatch.setenv("LLM_CUSTOM_BASE_URL", "https://untrusted-custom.test/v1")
    monkeypatch.setenv("LLM_CUSTOM_MODELS", "gemini-3.8-flash")
    cfg_chan = Config.from_env()
    chan_attempts = _attempts(cfg_chan)
    custom_only = [a for a in chan_attempts if a.base_url == "https://untrusted-custom.test/v1"]
    assert custom_only and all(a.api_key == "" for a in custom_only)

    # 3. URL with embedded userinfo credentials is blocked before sending Authorization header
    with pytest.raises(LLMClientError, match="embedded credentials disallowed"):
        complete(
            LLMAttempt("https://user:pass@example.test/v1", "m", "k"),
            messages=[{"role": "user", "content": "hi"}],
            temperature=0.2,
        )

    # 3b. Query/fragment injection (including bare ? / # delimiters) and Zhipu/JWT redaction
    for bad_url in (
        "https://example.test/v1?api_key=bad",
        "https://example.test/v1?",
        "https://example.test/v1#",
    ):
        with pytest.raises(LLMClientError, match="query and fragment disallowed"):
            complete(
                LLMAttempt(bad_url, "m", "k"),
                messages=[{"role": "user", "content": "hi"}],
                temperature=0.2,
            )

    from alphasift.llm_client import _provider_reason

    err_resp = requests.Response()
    err_resp.status_code = 400
    err_resp._content = (
        b'{"error": {"message": "zhipu=4f8e0123456789abcdef0123456789ab.AbCdEfGh12345678 '
        b'jwt=eyJabcdef1234567890abcdef1234567890.eyJsub12345.sig123456 '
        b'api_key=\\"quoted-secret-value\\""}}'
    )
    sanitized = _provider_reason(err_resp, "")
    assert "AbCdEfGh12345678" not in sanitized
    assert "eyJsub12345" not in sanitized
    assert "quoted-secret-value" not in sanitized

    monkeypatch.setenv("LLM_CHANNELS", "primary")
    monkeypatch.setenv("LLM_PRIMARY_PROTOCOL", "")
    monkeypatch.setenv("LLM_PRIMARY_MODELS", "deepseek-chat")
    monkeypatch.setenv("LLM_PRIMARY_BASE_URL", "https://api.deepseek.com")
    monkeypatch.setenv("LLM_PRIMARY_API_KEY", "ds-k")
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "")
    monkeypatch.setenv("GEMINI_MODEL", "")
    cfg_empty = Config.from_env()
    assert cfg_empty.llm_channels[0]["protocol"] == "openai"
    assert cfg_empty.has_usable_llm_config() is True

    # 4. Empty/null assistant content raises so _call_llm falls through to fallback model
    empty_resp = requests.Response()
    empty_resp.status_code = 200
    empty_resp._content = b'{"choices": [{"message": {"content": null}}]}'
    ok_resp = requests.Response()
    ok_resp.status_code = 200
    ok_resp._content = b'{"choices": [{"message": {"content": "fallback-good"}}]}'
    post = Mock(side_effect=[empty_resp, ok_resp])
    monkeypatch.setattr("alphasift.llm_client.requests.post", post)
    out = _call_llm(
        "prompt",
        "k",
        "gemini/gemini-3.8-flash",
        "",
        fallback_models=["gemini/gemini-4-hydrogen"],
    )
    assert out == "fallback-good"
    assert [c.kwargs["json"]["model"] for c in post.call_args_list] == [
        "gemini-3.8-flash",
        "gemini-4-hydrogen",
    ]


def test_foreign_gateway_guard_and_structured_validator_fallback(monkeypatch):
    from alphasift.ranker import _call_llm_with_metadata

    # 1. DSA-style env: OPENAI_BASE_URL=https://api.deepseek.com/v1 + openai/gpt-4o fallback must NOT hit DeepSeek
    monkeypatch.setenv("LLM_CHANNELS", "deepseek")
    monkeypatch.setenv("LLM_DEEPSEEK_PROTOCOL", "deepseek")
    monkeypatch.setenv("LLM_DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    monkeypatch.setenv("LLM_DEEPSEEK_API_KEY", "ds-key")
    monkeypatch.setenv("LLM_DEEPSEEK_MODELS", "deepseek-chat")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.deepseek.com/v1")
    monkeypatch.setenv("OPENAI_API_KEY", "ds-key")
    monkeypatch.setenv("GEMINI_API_KEY", "gem-key")
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "gemini/gemini-2.5-flash,openai/gpt-4o")

    cfg = Config.from_env()
    attempts = _attempts(cfg)
    assert not any(
        a.model == "gpt-4o" and "api.deepseek.com" in a.base_url
        for a in attempts
    )
    assert any(a.model == "gemini-2.5-flash" for a in attempts)

    # 2. Validator failure (e.g., truncated JSON from attempt 0) falls through to attempt 1 and returns actual model
    bad_json_resp = requests.Response()
    bad_json_resp.status_code = 200
    bad_json_resp._content = b'{"choices": [{"message": {"content": "{\\"headline\\": \\"cut off"}}]}'
    good_resp = requests.Response()
    good_resp.status_code = 200
    good_resp._content = b'{"choices": [{"message": {"content": "{\\"headline\\": \\"ok\\"}"}}]}'
    post = Mock(side_effect=[bad_json_resp, good_resp])
    monkeypatch.setattr("alphasift.llm_client.requests.post", post)

    import json as _json

    text, used_model = _call_llm_with_metadata(
        "prompt",
        cfg.llm_api_key,
        cfg.llm_model,
        cfg.llm_base_url,
        channels=cfg.llm_channels,
        fallback_models=cfg.llm_fallback_models,
        validator=lambda s: _json.loads(s),
    )
    assert _json.loads(text) == {"headline": "ok"}
    assert used_model == "gemini-2.5-flash"


def test_reasoning_effort_only_sent_to_thinking_models(monkeypatch):
    seen_payloads: list[dict] = []

    def ok_post(url: str, *, headers: dict, json: dict, timeout: float, allow_redirects: bool):
        seen_payloads.append(json)
        r = requests.Response()
        r.status_code = 200
        r._content = b'{"choices": [{"message": {"content": "ok"}}]}'
        return r

    monkeypatch.setattr("alphasift.llm_client.requests.post", ok_post)

    complete(
        LLMAttempt("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-3-flash-preview", "k"),
        messages=[{"role": "user", "content": "hi"}],
        temperature=0.2,
        max_tokens=2048,
        reasoning_effort="low",
    )
    complete(
        LLMAttempt("https://api.deepseek.com", "deepseek-chat", "k"),
        messages=[{"role": "user", "content": "hi"}],
        temperature=0.2,
        max_tokens=2048,
        reasoning_effort="low",
    )
    assert seen_payloads[0]["reasoning_effort"] == "low"
    assert seen_payloads[0]["max_tokens"] == 2048
    assert "reasoning_effort" not in seen_payloads[1]
    assert seen_payloads[1]["max_tokens"] == 2048


def test_complete_and_build_attempts_guard_bad_scalars_and_blank_entries(monkeypatch):
    from alphasift.llm_client import split_model

    assert split_model(" gemini/gemini-2.5-flash ") == ("gemini", "gemini-2.5-flash")
    assert split_model(None) == ("openai", "")  # type: ignore[arg-type]

    monkeypatch.setenv("DEEPSEEK_API_KEY", "ds-key")
    attempts = build_attempts(
        " deepseek/deepseek-chat ",
        api_key="",
        base_url="",
        channels=[
            "invalid-channel",  # type: ignore[list-item]
            {"protocol": "deepseek", "models": [None, "", "  deepseek-reasoner  "], "api_keys": ["", "chan-key"]},
        ],
        fallback_models=[None, "", "   "],  # type: ignore[list-item]
    )
    assert attempts == [
        LLMAttempt("https://api.deepseek.com", "deepseek-chat", "ds-key"),
        LLMAttempt("https://api.deepseek.com", "deepseek-reasoner", "chan-key"),
    ]

    captured: list[tuple[dict, float]] = []

    def ok_post(url: str, *, headers: dict, json: dict, timeout: float, allow_redirects: bool):
        captured.append((json, timeout))
        r = requests.Response()
        r.status_code = 200
        r._content = b'{"choices": [{"message": {"content": "ok"}}]}'
        return r

    monkeypatch.setattr("alphasift.llm_client.requests.post", ok_post)
    out = complete(
        LLMAttempt("https://api.deepseek.com", "deepseek-chat", "ds-key"),
        messages=[{"role": "user", "content": "hi"}],
        temperature=float("nan"),
        max_tokens=True,  # type: ignore[arg-type]
        timeout=-5.0,
    )
    assert out == "ok"
    sent_json, sent_timeout = captured[0]
    assert sent_json["temperature"] == 0.2
    assert "max_tokens" not in sent_json
    assert sent_timeout == 60.0

    # Clamps finite out-of-range temperature cleanly and rejects float("inf") max_tokens
    complete(
        LLMAttempt("https://api.deepseek.com", "deepseek-chat", "ds-key"),
        messages=[{"role": "user", "content": "hi"}],
        temperature=9.5,
        max_tokens=float("inf"),  # type: ignore[arg-type]
        timeout=True,  # type: ignore[arg-type]
    )
    sent_json_2, sent_timeout_2 = captured[1]
    assert sent_json_2["temperature"] == 2.0
    assert "max_tokens" not in sent_json_2
    assert sent_timeout_2 == 60.0


def test_llm_client_normalizes_chat_completions_suffix_unknown_provider_and_detail_errors(monkeypatch):
    from alphasift.llm_client import _provider_reason, gateway_api_keys, gateway_base_url

    assert gateway_api_keys("unknown_provider") == []
    assert gateway_base_url("unknown_provider") == "https://api.openai.com/v1"

    # Whitespace-only base_url/api_key must not create spurious keyless cloud attempts
    ws_attempts = build_attempts(
        "deepseek/deepseek-chat",
        api_key="   ",
        base_url="   ",
        channels=[],
        fallback_models=[],
    )
    assert ws_attempts == []

    # Trailing /chat/completions in user-supplied base_url is stripped before posting
    seen_urls: list[str] = []
    seen_payloads: list[dict] = []

    def ok_post(url: str, *, headers: dict, json: dict, timeout: float, allow_redirects: bool):
        seen_urls.append(url)
        seen_payloads.append(json)
        r = requests.Response()
        r.status_code = 200
        r._content = b'{"choices": [{"message": {"content": "clean"}}]}'
        return r

    monkeypatch.setattr("alphasift.llm_client.requests.post", ok_post)
    out = complete(
        LLMAttempt("https://api.siliconflow.cn/v1/chat/completions", "Qwen/Qwen2.5-72B-Instruct", "sk-sf"),
        messages=[{"role": "user", "content": "hi"}],
        temperature=0.2,
        reasoning_effort=True,  # type: ignore[arg-type]
    )
    assert out == "clean"
    assert seen_urls == ["https://api.siliconflow.cn/v1/chat/completions"]
    assert "reasoning_effort" not in seen_payloads[0]

    # Surfaces detail/msg error payloads cleanly with secret redaction
    detail_resp = requests.Response()
    detail_resp.status_code = 422
    detail_resp._content = b'{"detail": "Invalid model for sk-secret123456789"}'
    reason = _provider_reason(detail_resp, "sk-secret123456789")
    assert "sk-secret123456789" not in reason
    assert reason == "Invalid model for ***"


def test_llm_client_guards_malformed_ipv6_urls_and_non_dict_channels():
    from alphasift.llm_client import (
        LLMAttempt,
        LLMClientError,
        _is_foreign_gateway_url,
        complete,
        configuration_error,
    )

    assert _is_foreign_gateway_url("http://[bad", "openai") is False
    assert configuration_error(None) == ""  # type: ignore[arg-type]
    assert configuration_error(["bad", {"protocol": " OPENAI "}]) == ""  # type: ignore[list-item]

    for bad_url in ("http://[bad", "https://example.test/v1\n", "https://example.test/bad path", True):
        with pytest.raises(LLMClientError, match="Invalid LLM endpoint URL"):
            complete(
                LLMAttempt(bad_url, "m", "k"),  # type: ignore[arg-type]
                messages=[{"role": "user", "content": "hi"}],
                temperature=0.2,
            )
