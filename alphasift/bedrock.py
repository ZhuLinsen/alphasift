"""Amazon Bedrock Chat Completions channels for AlphaSift's HTTP client."""

import re
from dataclasses import dataclass
from importlib.util import find_spec

import requests

PROTOCOLS = {"bedrock-runtime", "bedrock-mantle"}


class BedrockAuthError(Exception):
    """Safe for inclusion in the ranking or brief fallback reason."""


def is_channel_model(model: str, channels: list[dict[str, object]]) -> bool:
    """Only reserve a prefix when the operator explicitly enables that protocol."""
    prefix = model.partition("/")[0]
    return prefix in PROTOCOLS and any(
        isinstance(ch, dict) and ch.get("protocol") == prefix for ch in channels or []
    )


def configuration_error(channel: dict[str, object]) -> str:
    """Validate locally. Resolving profiles can access the network."""
    if channel.get("base_url"):
        return "Remove the Bedrock channel BASE_URL. The endpoint is derived from AWS_REGION."
    if not re.fullmatch(r"[a-z]{2}(?:-[a-z]+)+-[1-9]\d*", str(channel.get("region", ""))):
        return "Set AWS_REGION or AWS_DEFAULT_REGION for Bedrock (e.g. us-east-1)."
    if not channel.get("models"):
        return "Set LLM_<NAME>_MODELS to a Bedrock Chat Completions model ID."
    if channel.get("auth") == "sigv4":
        if channel.get("api_keys"):
            return "Remove Bedrock channel API keys when selecting SigV4."
        if find_spec("botocore") is None:
            return "Install alphasift[bedrock] for AWS SigV4 authentication."
    elif channel.get("auth") != "bearer":
        return "Set LLM_<NAME>_AUTH to bearer or sigv4 for Bedrock."
    elif not channel.get("api_keys"):
        return "Set AWS_BEARER_TOKEN_BEDROCK, a channel API key or LLM_<NAME>_AUTH=sigv4."
    return ""


def is_gpt(model: str) -> bool:
    """Hosted GPT models use different parameters from GPT-OSS."""
    return bool(re.search(r"(?:^|[./])openai\.gpt-(?:[56]|daybreak-)", model))


def is_gpt_oss(model: str) -> bool:
    return bool(re.search(r"(?:^|[./])openai\.gpt-oss-", model))


def answer_text(content: str) -> str:
    """Prevent examples in leading GPT-OSS reasoning from being parsed as the answer."""
    text = content.lstrip()
    while text.startswith("<reasoning>"):
        _, _, text = text.partition("</reasoning>")
        text = text.lstrip()
    return text


@dataclass(frozen=True)
class BedrockRoute:
    protocol: str
    region: str
    auth: str

    def base_url(self, model: str) -> str:
        if self.protocol == "bedrock-runtime":
            return f"https://bedrock-runtime.{self.region}.amazonaws.com/openai/v1"
        # Mantle's prefix is model-specific, even within a single channel.
        use_openai = is_gpt(model) or model.startswith(("google.gemma-4-", "xai.grok-4."))
        path = "openai/v1" if use_openai else "v1"
        return f"https://bedrock-mantle.{self.region}.api.aws/{path}"

    def authorize(self, request: requests.PreparedRequest, *, model: str, key: str) -> requests.PreparedRequest:
        """Authenticate the final serialized request, after requests has prepared it."""
        if request.url != f"{self.base_url(model)}/chat/completions":
            raise BedrockAuthError("Unexpected Bedrock endpoint")
        if self.auth == "bearer":
            if not key or not key.isascii() or not key.isprintable():
                raise BedrockAuthError("Invalid Bedrock API key")
            request.headers["Authorization"] = f"Bearer {key}"
            return request

        try:
            from botocore.auth import SigV4Auth
            from botocore.awsrequest import AWSRequest
            from botocore.session import get_session
        except ImportError:
            raise BedrockAuthError("Install alphasift[bedrock] for AWS SigV4 authentication.") from None

        try:
            credentials = get_session().get_credentials()
            if credentials is None:
                raise ValueError
            service = "bedrock" if self.protocol == "bedrock-runtime" else "bedrock-mantle"
            aws_request = AWSRequest(
                method="POST", url=request.url, data=request.body,
                headers={"Content-Type": request.headers["Content-Type"]},
            )
            SigV4Auth(credentials.get_frozen_credentials(), service, self.region).add_auth(aws_request)
            request.headers.update(aws_request.headers)
        except Exception:
            # Credential helpers can include secrets and filesystem paths in errors.
            raise BedrockAuthError("Bedrock signing failed. Check AWS credentials, profile or SSO login.") from None
        return request
