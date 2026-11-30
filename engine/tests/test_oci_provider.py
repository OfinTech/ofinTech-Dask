"""Oracle OCI Generative AI, asked directly: every request is signed the way OCI checks it (verified here with the
public half of a key made for the test), the chat is sent in OCI's GENERIC format with tool calls both ways, and
the signing key is kept in the secret store and never shown again."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
import unittest
from typing import Any

import httpx2 as httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from desk_engine.llm import oci as oci_mod
from desk_engine.llm.base import ChatMessage, ToolCall, ToolSpec
from desk_engine.llm.oci import OCIModel, sign_headers

from .helpers import Harness, Router

BASE = "https://inference.generativeai.me-riyadh-1.oci.oraclecloud.com"
CHAT = f"{BASE}/20231130/actions/chat"
ENDPOINT = "ocid1.generativeaiendpoint.oc1.me-riyadh-1.testendpoint"
TENANCY = "ocid1.tenancy.oc1..testtenancy"
USER = "ocid1.user.oc1..testuser"
COMPARTMENT = "ocid1.compartment.oc1..testcompartment"
FINGERPRINT = ":".join(["ab"] * 16)

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                        serialization.NoEncryption()).decode()


def verify(request: httpx.Request, public_key: rsa.RSAPublicKey | None = None) -> str:
    """OCI's check, done independently of the code under test: rebuild the signing string from the headers the
    request actually carries, check the body hash, then the signature. Returns the key id."""
    auth = request.headers["authorization"]
    assert auth.startswith("Signature "), auth
    fields = dict(re.findall(r'(\w+)="([^"]*)"', auth))
    assert fields["algorithm"] == "rsa-sha256" and fields["version"] == "1", fields
    names = fields["headers"].split(" ")
    assert names == ["date", "(request-target)", "host", "content-length", "content-type", "x-content-sha256"], names
    body = request.content
    assert request.headers["x-content-sha256"] == base64.b64encode(hashlib.sha256(body).digest()).decode()
    assert int(request.headers["content-length"]) == len(body)
    lines = []
    for n in names:
        if n == "(request-target)":
            lines.append(f"(request-target): {request.method.lower()} {request.url.raw_path.decode()}")
        else:
            lines.append(f"{n}: {request.headers[n]}")
    (public_key or KEY.public_key()).verify(base64.b64decode(fields["signature"]), "\n".join(lines).encode(), padding.PKCS1v15(),
                      hashes.SHA256())
    return fields["keyId"]


def answer(text: str = "", tool_calls: list[dict[str, Any]] | None = None, finish: str = "stop") -> httpx.Response:
    """A streamed answer in the shape OCI sent from a dedicated endpoint on 30 Nov 2026: text in pieces, a tool call
    opened by its id and name and its arguments in pieces, then the finish reason, the usage and [DONE]."""
    events: list[Any] = [{"index": 0, "message": {"role": "ASSISTANT", "content": [{"type": "TEXT", "text": ""}]}}]
    for i in range(0, len(text), 3):
        events.append({"index": 0, "message": {"role": "ASSISTANT", "content": [{"type": "TEXT", "text": text[i:i + 3]}]}})
    for c in tool_calls or []:
        events.append({"index": 0, "message": {"role": "ASSISTANT", "toolCalls": [
            {"type": "FUNCTION", "id": c["id"], "name": c["name"]}]}})
        for i in range(0, len(c["arguments"]), 4):
            events.append({"index": 0, "message": {"role": "ASSISTANT", "toolCalls": [
                {"type": "FUNCTION", "arguments": c["arguments"][i:i + 4]}]}})
    if finish:
        events.append({"message": {"role": "ASSISTANT"}, "finishReason": finish})
    events.append({"usage": {"completionTokens": 4, "promptTokens": 31, "totalTokens": 35,
                             "completionTokensDetails": {"reasoningTokens": 0}, "promptTokensDetails": {"cachedTokens": 0}}})
    body = "".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n"
    return httpx.Response(200, content=body.encode(), headers={"content-type": "text/event-stream"})


# The plain answer exactly as captured from CFAI_DESK in me-riyadh-1 on 30 Nov 2026 ("Say: one, two, three.").
CAPTURED = """data: {"index":0,"message":{"role":"ASSISTANT","content":[{"type":"TEXT","text":""}]},"pad":"aaaaa"}
data: {"index":0,"message":{"role":"ASSISTANT","content":[{"type":"TEXT","text":"one"}]},"pad":"aaaaaaaaaa"}
data: {"index":0,"message":{"role":"ASSISTANT","content":[{"type":"TEXT","text":","}]},"pad":"aaaaaa"}
data: {"index":0,"message":{"role":"ASSISTANT","content":[{"type":"TEXT","text":" two"}]},"pad":"aaaaaa"}
data: {"index":0,"message":{"role":"ASSISTANT","content":[{"type":"TEXT","text":","}]},"pad":"aaaaa"}
data: {"index":0,"message":{"role":"ASSISTANT","content":[{"type":"TEXT","text":" three"}]},"pad":"aaaaaaaaaaa"}
data: {"index":0,"message":{"role":"ASSISTANT","content":[{"type":"TEXT","text":"."}]},"pad":"aaaaaaaa"}
data: {"message":{"role":"ASSISTANT"},"finishReason":"stop","pad":"aaaaaaa"}
data: {"usage":{"completionTokens":7,"promptTokens":20,"totalTokens":27,"completionTokensDetails":{"reasoningTokens":0},"promptTokensDetails":{"cachedTokens":0}},"pad":"aaaaaaaaaaaa"}
data: [DONE]
"""
# The tool call captured the same day ("Profit and loss for 2026-10?").
CAPTURED_TOOL = """data: {"index":0,"message":{"role":"ASSISTANT","content":[{"type":"TEXT","text":""}]},"pad":"aaaaa"}
data: {"index":0,"message":{"role":"ASSISTANT","toolCalls":[{"type":"FUNCTION","id":"chatcmpl-tool-aea4a7755cb9b2d6","name":"financial_statements"}]},"pad":"aaaaaaaaaa"}
data: {"index":0,"message":{"role":"ASSISTANT","toolCalls":[{"type":"FUNCTION","arguments":"{\\"month\\": \\""}]},"pad":"aaaaaaaaaaa"}
data: {"index":0,"message":{"role":"ASSISTANT","toolCalls":[{"type":"FUNCTION","arguments":"2"}]},"pad":"a"}
data: {"index":0,"message":{"role":"ASSISTANT","toolCalls":[{"type":"FUNCTION","arguments":"0"}]},"pad":"aaaaaaa"}
data: {"index":0,"message":{"role":"ASSISTANT","toolCalls":[{"type":"FUNCTION","arguments":"2"}]},"pad":"aaaaaaaaaaa"}
data: {"index":0,"message":{"role":"ASSISTANT","toolCalls":[{"type":"FUNCTION","arguments":"6"}]},"pad":"aaaaa"}
data: {"index":0,"message":{"role":"ASSISTANT","toolCalls":[{"type":"FUNCTION","arguments":"-"}]},"pad":"aa"}
data: {"index":0,"message":{"role":"ASSISTANT","toolCalls":[{"type":"FUNCTION","arguments":"1"}]},"pad":"aaaa"}
data: {"index":0,"message":{"role":"ASSISTANT","toolCalls":[{"type":"FUNCTION","arguments":"0"}]},"pad":"aa"}
data: {"index":0,"message":{"role":"ASSISTANT","toolCalls":[{"type":"FUNCTION","arguments":"\\"}"}]},"pad":"aaaaaaa"}
data: {"message":{"role":"ASSISTANT"},"finishReason":"tool_calls","pad":"aaaaaaaaaaaa"}
data: {"usage":{"completionTokens":34,"promptTokens":284,"totalTokens":318,"completionTokensDetails":{"reasoningTokens":0},"promptTokensDetails":{"cachedTokens":0}},"pad":"a"}
data: [DONE]
"""


def sse(raw: str) -> httpx.Response:
    return httpx.Response(200, content=raw.encode(), headers={"content-type": "text/event-stream"})


def collect(model: OCIModel, messages: list[ChatMessage], tools: list[ToolSpec] | None = None) -> Any:
    async def run() -> Any:
        result = None
        async for ev in model.stream(messages, tools or []):
            if ev.type == "done":
                result = ev.result
        return result
    return asyncio.run(run())


def model(router: Router, **kw: Any) -> OCIModel:
    return OCIModel(label="OCI", base_url=BASE, model=kw.pop("model", ENDPOINT), private_key=PEM, tenancy=TENANCY,
                    user=USER, fingerprint=FINGERPRINT, compartment_id=COMPARTMENT, transport=router.transport(), **kw)


class Signing(unittest.TestCase):
    def test_a_signed_request_passes_ocis_check_and_a_changed_body_does_not(self) -> None:
        body = b'{"a":1}'
        headers = sign_headers(KEY, "t/u/f", "POST", CHAT, body)
        request = httpx.Request("POST", CHAT, headers=headers, content=body)
        self.assertEqual(verify(request), "t/u/f")
        tampered = httpx.Request("POST", CHAT, headers=headers, content=b'{"a":2}')
        with self.assertRaises(AssertionError):     # the body hash no longer matches
            verify(tampered)
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        with self.assertRaises(InvalidSignature):   # signed by another key
            verify(request, other.public_key())


class Chat(unittest.TestCase):
    def setUp(self) -> None:
        oci_mod._REFUSES_REASONING.clear()
        self.router = Router()
        self.bodies: list[dict[str, Any]] = []
        self.replies: list[httpx.Response] = []

        def chat(request: httpx.Request) -> httpx.Response:
            self.assertEqual(verify(request), f"{TENANCY}/{USER}/{FINGERPRINT}")
            self.bodies.append(json.loads(request.content))
            return self.replies.pop(0)

        self.router.add("POST", CHAT, chat)

    def test_a_dedicated_endpoint_is_asked_in_the_generic_format_with_thinking_off(self) -> None:
        self.replies = [answer("OK")]
        result = collect(model(self.router), [ChatMessage("system", "You are Desk."), ChatMessage("system", "Be brief."),
                                              ChatMessage("user", "Say OK")])
        self.assertEqual((result.text, result.finish_reason), ("OK", "stop"))
        self.assertEqual((result.usage.input_tokens, result.usage.output_tokens), (31, 4))
        body = self.bodies[0]
        self.assertEqual(body["compartmentId"], COMPARTMENT)
        self.assertEqual(body["servingMode"], {"servingType": "DEDICATED", "endpointId": ENDPOINT})
        req = body["chatRequest"]
        self.assertEqual((req["apiFormat"], req["isStream"], req["reasoningEffort"]), ("GENERIC", True, "NONE"))
        self.assertEqual(req["streamOptions"], {"isIncludeUsage": True})
        self.assertEqual(req["messages"], [
            {"role": "SYSTEM", "content": [{"type": "TEXT", "text": "You are Desk.\n\nBe brief."}]},
            {"role": "USER", "content": [{"type": "TEXT", "text": "Say OK"}]}])

    def test_a_model_id_is_asked_on_demand(self) -> None:
        self.replies = [answer("OK")]
        collect(model(self.router, model="cohere.command-r-plus"), [ChatMessage("user", "hi")])
        self.assertEqual(self.bodies[0]["servingMode"], {"servingType": "ON_DEMAND", "modelId": "cohere.command-r-plus"})

    def test_tool_calls_go_out_and_come_back(self) -> None:
        self.replies = [answer(tool_calls=[
            {"id": "call_1", "type": "FUNCTION", "name": "ledger_trial_balance", "arguments": '{"period": "2026-10"}'}])]
        tools = [ToolSpec("ledger.trial_balance", "Trial balance", {"type": "object", "properties": {}})]
        history = [ChatMessage("user", "TB?"),
                   ChatMessage("assistant", "", tool_calls=[ToolCall("call_0", "ledger.trial_balance", {"period": "2026-09"})]),
                   ChatMessage("tool", '{"rows": 3}', tool_call_id="call_0")]
        result = collect(model(self.router), history, tools)
        self.assertEqual(result.finish_reason, "tool_calls")
        self.assertEqual([(c.id, c.name, c.arguments) for c in result.tool_calls],
                         [("call_1", "ledger.trial_balance", {"period": "2026-10"})])
        req = self.bodies[0]["chatRequest"]
        self.assertEqual(req["tools"], [{"type": "FUNCTION", "name": "ledger_trial_balance", "description": "Trial balance",
                                         "parameters": {"type": "object", "properties": {}}}])
        self.assertEqual(req["toolChoice"], {"type": "AUTO"})
        assistant, tool = req["messages"][1], req["messages"][2]
        self.assertIsNone(assistant["content"])     # OCI: content null beside tool calls
        self.assertEqual(assistant["toolCalls"], [{"id": "call_0", "type": "FUNCTION", "name": "ledger_trial_balance",
                                                   "arguments": '{"period": "2026-09"}'}])
        self.assertEqual(tool, {"role": "TOOL", "toolCallId": "call_0", "content": [{"type": "TEXT", "text": '{"rows": 3}'}]})

    def test_a_model_that_refuses_reasoning_effort_is_asked_again_without_it_and_remembered(self) -> None:
        self.replies = [httpx.Response(400, json={"code": "400", "message": "reasoningEffort is not supported"}),
                        answer("OK"), answer("OK")]
        m = model(self.router)
        collect(m, [ChatMessage("user", "hi")])
        collect(m, [ChatMessage("user", "hi")])
        self.assertEqual(["reasoningEffort" in b["chatRequest"] for b in self.bodies], [True, False, False])

    def test_a_cut_answer_and_an_upstream_error_are_reported_as_such(self) -> None:
        self.replies = [answer("par", finish="length"),
                        httpx.Response(404, json={"code": "NotAuthorizedOrNotFound", "message": "Authorization failed"})]
        self.assertEqual(collect(model(self.router), [ChatMessage("user", "hi")]).finish_reason, "length")
        from desk_engine.errors import UpstreamError
        with self.assertRaises(UpstreamError) as ctx:
            collect(model(self.router), [ChatMessage("user", "hi")])
        self.assertEqual(ctx.exception.code, "llm_not_found")


    def test_the_captured_streams_are_read_as_oci_sent_them(self) -> None:
        events: list[Any] = []

        async def run(m: OCIModel, tools: list[ToolSpec]) -> Any:
            async for ev in m.stream([ChatMessage("user", "x")], tools):
                events.append(ev)
            return events[-1].result
        self.replies = [sse(CAPTURED)]
        result = asyncio.run(run(model(self.router), []))
        self.assertEqual([e.delta for e in events if e.type == "text"], ["one", ",", " two", ",", " three", "."])
        self.assertEqual((result.text, result.finish_reason), ("one, two, three.", "stop"))
        self.assertEqual((result.usage.input_tokens, result.usage.output_tokens), (20, 7))
        events.clear()
        self.replies = [sse(CAPTURED_TOOL)]
        tools = [ToolSpec("financial_statements", "P&L", {"type": "object", "properties": {}})]
        result = asyncio.run(run(model(self.router), tools))
        self.assertEqual(result.finish_reason, "tool_calls")
        self.assertEqual([(c.id, c.name, c.arguments) for c in result.tool_calls],
                         [("chatcmpl-tool-aea4a7755cb9b2d6", "financial_statements", {"month": "2026-10"})])
        self.assertEqual(result.usage.input_tokens, 284)

    def test_two_tool_calls_in_one_answer_stay_apart(self) -> None:
        self.replies = [answer(tool_calls=[{"id": "a", "name": "kpi", "arguments": '{"m": "2026-10"}'},
                                           {"id": "b", "name": "ageing", "arguments": '{"kind": "receivables"}'}])]
        tools = [ToolSpec("kpi", "", {}), ToolSpec("ageing", "", {})]
        result = collect(model(self.router), [ChatMessage("user", "x")], tools)
        self.assertEqual([(c.id, c.name, c.arguments) for c in result.tool_calls],
                         [("a", "kpi", {"m": "2026-10"}), ("b", "ageing", {"kind": "receivables"})])

    def test_a_stream_that_stops_without_a_finish_reason_is_not_used(self) -> None:
        from desk_engine.errors import UpstreamError
        cut = CAPTURED.split('data: {"message"')[0]          # the text, and then the connection ends
        for raw in (cut, CAPTURED.replace('"text":" two"', '"text":" two"}}')):
            self.replies = [sse(raw)]
            with self.assertRaises(UpstreamError) as ctx:
                collect(model(self.router), [ChatMessage("user", "x")])
            self.assertIn(ctx.exception.code, ("llm_incomplete", "llm_malformed"))


class Settings(unittest.TestCase):
    def setUp(self) -> None:
        oci_mod._REFUSES_REASONING.clear()
        self.h = Harness()
        self.ws = self.h.setup_workspace(with_model=False)
        self.h.router.add("POST", CHAT, lambda r: (verify(r), answer("OK"))[1])

    def tearDown(self) -> None:
        self.h.close()

    def oci(self, **over: Any) -> dict[str, Any]:
        return {"tenancy": TENANCY, "user": USER, "fingerprint": FINGERPRINT.upper(), "compartment_id": COMPARTMENT,
                "private_key": PEM} | over

    def add(self, expect: int = 200, **over: Any) -> dict[str, Any]:
        return self.h.api("POST", f"/api/w/{self.ws}/providers", expect=expect,
                          json={"kind": "oci", "models": [ENDPOINT], "oci": self.oci(**over)})

    def test_added_tested_and_the_key_never_shown(self) -> None:
        p = self.add()
        self.assertTrue(p["has_key"])
        self.assertEqual(p["options"], {"tenancy": TENANCY, "user": USER, "fingerprint": FINGERPRINT,
                                        "compartment_id": COMPARTMENT})
        listed = json.dumps(self.h.api("GET", f"/api/w/{self.ws}/providers"))
        self.assertNotIn("PRIVATE KEY", listed)
        reply = self.h.api("POST", f"/api/w/{self.ws}/providers/{p['id']}/test", json={"model": ENDPOINT})
        self.assertEqual(reply["reply"], "OK")
        self.assertEqual(reply["usage"]["input_tokens"], 31)

    def test_wrong_details_are_refused_before_anything_is_stored(self) -> None:
        for over in ({"tenancy": "my-tenancy"}, {"fingerprint": "abc"}, {"compartment_id": "shared"},
                     {"private_key": "-----BEGIN PRIVATE KEY-----\nnot a key\n-----END PRIVATE KEY-----"},
                     {"private_key": ""}, {"reasoning_effort": "MAX"}):
            self.add(expect=422, **over)
        self.assertEqual(self.h.api("GET", f"/api/w/{self.ws}/providers")["providers"], [])

    def test_an_edit_keeps_the_stored_key_and_changes_only_what_is_given(self) -> None:
        p = self.add()
        out = self.h.api("PATCH", f"/api/w/{self.ws}/providers/{p['id']}",
                         json={"oci": {"compartment_id": "ocid1.compartment.oc1..other", "reasoning_effort": "low"}})
        self.assertEqual(out["options"]["compartment_id"], "ocid1.compartment.oc1..other")
        self.assertEqual(out["options"]["reasoning_effort"], "LOW")
        self.assertEqual(out["options"]["tenancy"], TENANCY)
        self.assertEqual(self.h.api("POST", f"/api/w/{self.ws}/providers/{p['id']}/test",
                                    json={"model": ENDPOINT})["reply"], "OK")


if __name__ == "__main__":
    unittest.main()
