"""Oracle OCI Generative AI, asked directly: the chat action of the inference API (``apiFormat: GENERIC``) with
OCI's own request signing, so a model imported into OCI and served on a dedicated endpoint is reached with no
proxy in between.

Signing is HTTP Signature v1 with rsa-sha256, the scheme the OCI SDKs use: the key id is
``tenancy/user/fingerprint`` and a POST signs ``date (request-target) host content-length content-type
x-content-sha256``. The user's API signing key (a PEM private key) is kept in the secret store; the tenancy,
user, fingerprint and compartment OCIDs are the provider's options.

OCI's Generative AI API keys (a bearer token) were tried first against a dedicated endpoint in me-riyadh-1 and
answered 404 on 29 Nov 2026 even with an IAM policy naming the key; a request signed this way was answered. So
signing is the only scheme here.

The answer is asked for whole (``isStream: false``): Desk receives it as one text event and a done event."""

from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import AsyncIterator
from email.utils import formatdate
from typing import Any
from urllib.parse import urlparse

import httpx2 as httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from ..errors import Invalid, UpstreamError
from .base import ChatMessage, LLMResult, StreamEvent, ToolCall, ToolSpec, Usage
from .openai_compat import safe_tool_name, transport_error, upstream_error

API_VERSION = "20231130"
DEFAULT_BASE_URL = "https://inference.generativeai.me-riyadh-1.oci.oraclecloud.com"
SIGNED_HEADERS = ("date", "(request-target)", "host", "content-length", "content-type", "x-content-sha256")
REASONING_EFFORTS = ("NONE", "MINIMAL", "LOW", "MEDIUM", "HIGH")
# Endpoints that refused reasoningEffort with a 400 and then answered without it: not asked again while the
# engine runs, so the refusal costs one request, once.
_REFUSES_REASONING: set[str] = set()


def load_private_key(pem: str, passphrase: str | None = None) -> rsa.RSAPrivateKey:
    try:
        key = serialization.load_pem_private_key(pem.strip().encode(), password=passphrase.encode() if passphrase else None)
    except (ValueError, TypeError) as exc:
        raise Invalid("The OCI private key could not be read. Paste the whole PEM file, from -----BEGIN to "
                      "-----END, and its passphrase if it has one.", code="bad_oci_key") from exc
    if not isinstance(key, rsa.RSAPrivateKey):
        raise Invalid("OCI API signing keys are RSA keys; this one is not.", code="bad_oci_key")
    return key


def sign_headers(key: rsa.RSAPrivateKey, key_id: str, method: str, url: str, body: bytes,
                 date: str | None = None) -> dict[str, str]:
    """The headers of a signed OCI request (the body is sent exactly as given)."""
    parsed = urlparse(url)
    target = parsed.path + (f"?{parsed.query}" if parsed.query else "")
    headers = {
        "date": date or formatdate(usegmt=True),
        "host": parsed.netloc,
        "content-length": str(len(body)),
        "content-type": "application/json",
        "x-content-sha256": base64.b64encode(hashlib.sha256(body).digest()).decode(),
    }
    lines = [f"(request-target): {method.lower()} {target}" if h == "(request-target)" else f"{h}: {headers[h]}"
             for h in SIGNED_HEADERS]
    signature = base64.b64encode(key.sign("\n".join(lines).encode(), padding.PKCS1v15(), hashes.SHA256())).decode()
    headers["authorization"] = (f'Signature version="1",keyId="{key_id}",algorithm="rsa-sha256",'
                                f'headers="{" ".join(SIGNED_HEADERS)}",signature="{signature}"')
    return headers


def _text(t: str) -> list[dict[str, str]]:
    return [{"type": "TEXT", "text": t}]


def to_generic(messages: list[ChatMessage]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in messages:
        if m.role == "system":
            if out and out[-1]["role"] == "SYSTEM":   # one system message, as for every other server
                out[-1]["content"][0]["text"] += "\n\n" + m.content
            else:
                out.append({"role": "SYSTEM", "content": _text(m.content)})
        elif m.role == "assistant" and m.tool_calls:
            # OCI's SDK: an assistant message that carries tool calls has content null, not an empty string.
            out.append({"role": "ASSISTANT", "content": _text(m.content) if m.content else None,
                        "toolCalls": [{"id": t.id, "type": "FUNCTION", "name": safe_tool_name(t.name),
                                       "arguments": json.dumps(t.arguments)} for t in m.tool_calls]})
        elif m.role == "tool":
            out.append({"role": "TOOL", "toolCallId": m.tool_call_id, "content": _text(m.content or " ")})
        else:
            out.append({"role": m.role.upper(), "content": _text(m.content or " ")})
    return out


_FINISH = {"stop": "stop", "complete": "stop", "end_turn": "stop", "eos": "stop",
           "length": "length", "max_tokens": "length",
           "tool_calls": "tool_calls", "tool_call": "tool_calls", "function_call": "tool_calls",
           "content_filter": "content_filter"}


class OCIModel:
    def __init__(self, *, label: str, base_url: str, model: str, private_key: str, tenancy: str, user: str,
                 fingerprint: str, compartment_id: str, passphrase: str | None = None,
                 reasoning_effort: str | None = "NONE", timeout: float = 300.0,
                 transport: httpx.AsyncBaseTransport | None = None, default_max_tokens: int = 4096):
        self.label = label
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self.model = model.strip()
        self.key = load_private_key(private_key, passphrase)
        self.key_id = f"{tenancy}/{user}/{fingerprint}"
        self.compartment_id = compartment_id
        effort = (reasoning_effort or "").upper() or None
        self.reasoning_effort = effort if effort in REASONING_EFFORTS else None
        self.timeout = timeout
        self.transport = transport
        self.default_max_tokens = default_max_tokens

    def _serving_mode(self) -> dict[str, str]:
        # A dedicated endpoint (an imported model) is named by its OCID; anything else is an on-demand model id.
        if self.model.startswith("ocid1.generativeaiendpoint."):
            return {"servingType": "DEDICATED", "endpointId": self.model}
        return {"servingType": "ON_DEMAND", "modelId": self.model}

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=httpx.Timeout(self.timeout, connect=15.0), transport=self.transport)

    async def list_models(self) -> list[str]:
        return []    # an endpoint is typed in: OCI lists models per compartment through another API

    def _body(self, messages: list[ChatMessage], tools: list[ToolSpec], temperature: float | None,
              max_tokens: int | None, reasoning: bool) -> dict[str, Any]:
        req: dict[str, Any] = {"apiFormat": "GENERIC", "messages": to_generic(messages), "isStream": False,
                               "maxTokens": max_tokens or self.default_max_tokens}
        if tools:
            req["tools"] = [{"type": "FUNCTION", "name": safe_tool_name(t.name), "description": t.description[:1024],
                             "parameters": t.parameters} for t in tools]
            req["toolChoice"] = {"type": "AUTO"}
        if temperature is not None:
            req["temperature"] = temperature
        if reasoning and self.reasoning_effort:
            req["reasoningEffort"] = self.reasoning_effort
        return {"compartmentId": self.compartment_id, "servingMode": self._serving_mode(), "chatRequest": req}

    async def _post(self, body: dict[str, Any]) -> httpx.Response:
        url = f"{self.base_url}/{API_VERSION}/actions/chat"
        raw = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode()
        headers = sign_headers(self.key, self.key_id, "POST", url, raw)
        try:
            async with self._client() as client:
                return await client.post(url, headers=headers, content=raw)
        except httpx.TransportError as exc:
            raise transport_error(self.label, exc) from exc

    async def stream(self, messages: list[ChatMessage], tools: list[ToolSpec], *,
                     temperature: float | None = None, max_tokens: int | None = None) -> AsyncIterator[StreamEvent]:
        name_map = {safe_tool_name(t.name): t.name for t in tools}
        reasoning = self.model not in _REFUSES_REASONING
        resp = await self._post(self._body(messages, tools, temperature, max_tokens, reasoning))
        if resp.status_code == 400 and reasoning and self.reasoning_effort and "reasoning" in resp.text.lower():
            # A model that does not think refuses the field; asked once more without it, and remembered.
            resp = await self._post(self._body(messages, tools, temperature, max_tokens, False))
            if resp.status_code < 400:
                _REFUSES_REASONING.add(self.model)
        if resp.status_code >= 400:
            raise upstream_error(self.label, resp.status_code, resp.text, resp.headers.get("retry-after"))
        try:
            data = resp.json()
            chat = data["chatResponse"]
            choice = (chat.get("choices") or [None])[0]
        except (ValueError, KeyError, TypeError) as exc:
            raise UpstreamError(f"{self.label} sent a response that could not be read; the answer was not used.",
                                code="llm_malformed") from exc
        if not isinstance(choice, dict):
            raise UpstreamError(f"{self.label} ended the response before it was complete; the answer was not used.",
                                code="llm_incomplete")
        message = choice.get("message") or {}
        text = "".join(p.get("text") or "" for p in message.get("content") or [] if isinstance(p, dict)
                       and (p.get("type") or "TEXT").upper() == "TEXT")
        calls = []
        for i, tc in enumerate(message.get("toolCalls") or []):
            raw_args = tc.get("arguments")
            if isinstance(raw_args, dict):
                args: Any = raw_args
            else:
                try:
                    args = json.loads(raw_args or "{}")
                except (json.JSONDecodeError, TypeError):
                    args = {"_invalid_json": str(raw_args)[:2000]}
            name = tc.get("name") or ""
            calls.append(ToolCall(tc.get("id") or f"call_{i}", name_map.get(name, name),
                                  args if isinstance(args, dict) else {}))
        reason = str(choice.get("finishReason") or "stop").lower()
        if reason == "error":
            raise UpstreamError(f"{self.label} reported an error in place of an answer; the answer was not used.",
                                code="llm_error")
        finish = _FINISH.get(reason, reason)
        if calls and finish == "stop":
            finish = "tool_calls"
        u = chat.get("usage") or {}
        usage = Usage(int(u.get("promptTokens") or 0), int(u.get("completionTokens") or 0),
                      int((u.get("promptTokensDetails") or {}).get("cachedTokens") or 0))
        if text:
            yield StreamEvent("text", delta=text)
        yield StreamEvent("done", result=LLMResult(text, calls, usage, finish))
