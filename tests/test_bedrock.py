"""Exercise the real config, consumers and prepared requests without calling AWS."""

import json
import os

import pytest
import requests
from requests.adapters import HTTPAdapter

from alphasift.config import Config
from alphasift.daily_brief import generate_ai_daily_brief
from alphasift.llm_client import LLMClientError, configuration_error
from alphasift.models import Pick
from alphasift.ranker import _call_llm, rank_candidates_with_metadata


@pytest.fixture
def sent(monkeypatch):
    for name in list(os.environ):
        if name.startswith(("LLM_", "AWS_", "OPENAI_", "AIHUBMIX_")):
            monkeypatch.delenv(name)
    monkeypatch.setattr("alphasift.config._load_env_file", lambda: None)
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.setenv("AWS_BEARER_TOKEN_BEDROCK", "aws-only")
    monkeypatch.setenv("LLM_CHANNELS", "primary")
    monkeypatch.setenv("LLM_PRIMARY_PROTOCOL", "bedrock-runtime")
    monkeypatch.setenv("LLM_PRIMARY_MODELS", "us.openai.gpt-5.4")
    monkeypatch.setenv("OPENAI_API_KEY", "foreign")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://gateway.test/v1")
    calls = []

    def send(_self, request, **_kwargs):
        calls.append((request.url, request.headers, json.loads(request.body)))
        response = requests.Response()
        response.status_code = 200
        answer = '{"headline":"Test","regime_interpretation":"Quiet","ranked":[{"code":"000001","score":90}]}'
        response._content = json.dumps({"choices": [{"message": {"content": answer}}]}).encode()
        return response

    monkeypatch.setattr(HTTPAdapter, "send", send)
    return calls


def call(config):
    return _call_llm(
        "test", config.llm_api_key, config.llm_model, config.llm_base_url,
        channels=config.llm_channels, max_tokens=300,
    )


def test_runtime_ranking_and_daily_brief(monkeypatch, sent):
    monkeypatch.setenv("LLM_API_KEY", "unrelated")
    monkeypatch.setenv("LLM_BASE_URL", "https://gateway.test/v1")
    monkeypatch.setenv("LLM_MAX_TOKENS", "1234")
    config = Config.from_env()
    assert config.has_llm_config() and config.has_usable_llm_config()
    assert "aws-only" not in repr(config)
    result = rank_candidates_with_metadata(
        [Pick(1, "000001", "Test", 70, 70)], "", config.llm_api_key, config.llm_model,
        config.llm_base_url, channels=config.llm_channels, max_tokens=config.llm_max_tokens,
    )
    assert result.ranked and result.coverage == 1
    brief = generate_ai_daily_brief({}, config=config)
    assert brief["mode"] == "llm" and brief["headline"] == "Test"
    assert len(sent) == 2
    for url, headers, body in sent:
        assert url == "https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1/chat/completions"
        assert headers["Authorization"] == "Bearer aws-only"
        assert body["model"] == "us.openai.gpt-5.4"
        assert body["max_completion_tokens"] == 1234
        assert "max_tokens" not in body and "temperature" not in body
        assert body["response_format"] == {"type": "json_object"}
    assert sent[1][2]["reasoning_effort"] == "low"


def test_mantle_key_rotation_and_model_fallback(monkeypatch, sent):
    monkeypatch.setenv("LLM_PRIMARY_PROTOCOL", "bedrock-mantle")
    monkeypatch.setenv("LLM_PRIMARY_MODELS", "openai.gpt-oss-20b,openai.gpt-5.4")
    monkeypatch.setenv("LLM_PRIMARY_API_KEYS", "key1,key2")
    send = HTTPAdapter.send

    def fail_first_model(*args, **kwargs):
        response = send(*args, **kwargs)
        if len(sent) <= 2:
            response.status_code = 429
        return response

    monkeypatch.setattr(HTTPAdapter, "send", fail_first_model)
    assert "Quiet" in call(Config.from_env())
    origin = "https://bedrock-mantle.us-east-1.api.aws"
    assert [(url, headers["Authorization"], body["model"]) for url, headers, body in sent] == [
        (origin + "/v1/chat/completions", "Bearer key1", "openai.gpt-oss-20b"),
        (origin + "/v1/chat/completions", "Bearer key2", "openai.gpt-oss-20b"),
        (origin + "/openai/v1/chat/completions", "Bearer key1", "openai.gpt-5.4"),
    ]
    assert sent[0][2]["max_tokens"] == sent[2][2]["max_completion_tokens"] == 300
    assert sent[0][2]["temperature"] == 0.2
    assert "response_format" not in sent[0][2]
    assert sent[2][2]["response_format"] == {"type": "json_object"}


def test_gpt_oss_brief_ignores_reasoning_examples(monkeypatch, sent):
    monkeypatch.setenv("LLM_PRIMARY_MODELS", "openai.gpt-oss-20b-1:0")
    send = HTTPAdapter.send

    def with_reasoning(*args, **kwargs):
        response = send(*args, **kwargs)
        body = response.json()
        message = body["choices"][0]["message"]
        message["content"] = '<reasoning>{"headline":"example"}</reasoning>' + message["content"]
        response._content = json.dumps(body).encode()
        return response

    monkeypatch.setattr(HTTPAdapter, "send", with_reasoning)
    assert generate_ai_daily_brief({}, config=Config.from_env())["headline"] == "Test"
    assert "response_format" not in sent[0][2]


@pytest.mark.parametrize("protocol,service", [("bedrock-runtime", "bedrock"), ("bedrock-mantle", "bedrock-mantle")])
def test_sigv4_uses_session_credentials_even_with_ambient_bearer(monkeypatch, sent, protocol, service):
    pytest.importorskip("botocore")
    monkeypatch.setenv("LLM_PRIMARY_PROTOCOL", protocol)
    monkeypatch.setenv("LLM_PRIMARY_AUTH", "sigv4")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "synthetic")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "secret")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "session")
    monkeypatch.setenv("AWS_CONFIG_FILE", os.devnull)
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", os.devnull)
    monkeypatch.delenv("AWS_REGION")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-west-2")
    config = Config.from_env()
    assert config.has_usable_llm_config()
    assert "Quiet" in call(config)
    url, headers, _ = sent[0]
    assert url.startswith(f"https://{protocol}.us-west-2.")
    assert headers["Authorization"].startswith("AWS4-HMAC-SHA256 Credential=synthetic/")
    assert f"/us-west-2/{service}/aws4_request" in headers["Authorization"]
    assert headers["X-Amz-Security-Token"] == "session"


@pytest.mark.parametrize("variable,value", [
    ("AWS_REGION", "us-east-1.example.org/"),
    ("AWS_REGION", ""),
    ("LLM_PRIMARY_BASE_URL", "https://gateway.test"),
    ("LLM_PRIMARY_AUTH", "typo"),
    ("AWS_BEARER_TOKEN_BEDROCK", ""),
])
def test_invalid_bedrock_channel_does_not_dispatch(monkeypatch, sent, variable, value):
    monkeypatch.setenv(variable, value)
    config = Config.from_env()
    assert not config.has_usable_llm_config()
    with pytest.raises(LLMClientError) as exc:
        call(config)
    assert str(exc.value) == configuration_error(config.llm_channels) != ""
    assert not sent


def test_sigv4_missing_extra_is_actionable(monkeypatch, sent):
    monkeypatch.setattr("alphasift.bedrock.find_spec", lambda _name: None)
    monkeypatch.setenv("LLM_PRIMARY_AUTH", "sigv4")
    config = Config.from_env()
    assert not config.has_usable_llm_config()
    with pytest.raises(LLMClientError, match=r"alphasift\[bedrock\]"):
        call(config)
    assert not sent


def test_legacy_gateway_model_and_credentials_are_unchanged(monkeypatch, sent):
    monkeypatch.delenv("LLM_CHANNELS")
    monkeypatch.setenv("LLM_MODEL", "bedrock-runtime/vendor/model")
    assert "Quiet" in call(Config.from_env())
    url, headers, body = sent[0]
    assert url == "https://gateway.test/v1/chat/completions"
    assert headers["Authorization"] == "Bearer foreign"
    assert body["model"] == "bedrock-runtime/vendor/model"


def test_bedrock_failure_never_replays_against_ambient_openai(monkeypatch, sent):
    send = HTTPAdapter.send

    def denied(*args, **kwargs):
        response = send(*args, **kwargs)
        response.status_code = 403
        response._content = b'{"message":"access denied for aws-only"}'
        return response

    monkeypatch.setattr(HTTPAdapter, "send", denied)
    with pytest.raises(LLMClientError, match="403") as exc:
        call(Config.from_env())
    assert "aws-only" not in str(exc.value)
    assert len(sent) == 1


def test_missing_profile_does_not_fall_back_to_bearer(monkeypatch, sent):
    pytest.importorskip("botocore")
    monkeypatch.setenv("LLM_PRIMARY_AUTH", "sigv4")
    monkeypatch.setenv("AWS_PROFILE", "private-profile-name")
    monkeypatch.setenv("AWS_CONFIG_FILE", os.devnull)
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", os.devnull)
    with pytest.raises(LLMClientError, match="signing failed") as exc:
        call(Config.from_env())
    assert "private-profile-name" not in str(exc.value)
    assert not sent
