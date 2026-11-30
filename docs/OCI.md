# Oracle OCI Generative AI

Desk can ask a model on Oracle Cloud Infrastructure's Generative AI service directly: an on-demand model, or a
model you imported into OCI and serve on a dedicated endpoint. There is no proxy in between. Desk signs each
request with an OCI API signing key, the same way the OCI SDKs and the `oci` command line do.

Add it under **Settings → Models → Add provider → Oracle OCI Generative AI**.

## What to enter

| Field | Where to find it |
|---|---|
| Base URL | `https://inference.generativeai.<region>.oci.oraclecloud.com`. The default is me-riyadh-1; change the region to the one your endpoint is in. |
| Tenancy OCID | OCI console → your profile → **Tenancy**. Or the `tenancy=` line of the configuration shown when you add an API key. |
| User OCID | Your profile → **My profile**. Or the `user=` line. |
| Key fingerprint | Your profile → **API keys**: the fingerprint next to the key (`aa:bb:…`, 16 pairs). |
| Compartment OCID | **Identity → Compartments**: the compartment that holds the model or endpoint. |
| Private key (PEM) | The private key you downloaded when you added the API key: the whole file, from `-----BEGIN` to `-----END`. |
| Key passphrase | Only if the key has one. |
| Endpoints or models | One per line. Use a dedicated endpoint's OCID (`ocid1.generativeaiendpoint…`) for an imported model, or an on-demand model id. |
| Reasoning | **Off** by default. See below. |

To make a key: your profile → **API keys** → **Add API key** → **Generate API key pair**. Download the private key,
then **Add**. The configuration it shows has the tenancy, user and fingerprint. Oracle's guide:
<https://docs.oracle.com/en-us/iaas/Content/API/Concepts/apisigningkey.htm>.

The user needs permission to use the service in that compartment, for example this IAM policy for one of the
user's groups:

```
allow group <group> to use generative-ai-family in compartment <compartment>
```

The private key and its passphrase are kept encrypted in the secret store, like every other provider's key. They
are not shown again: to change the key, paste a new one. The OCIDs and the fingerprint are not secrets and are
shown in the form.

## How a request is sent

- Desk posts to `/20231130/actions/chat` with `apiFormat: GENERIC`.
- A model whose name starts with `ocid1.generativeaiendpoint.` is asked as `DEDICATED` with that endpoint. Any
  other name is asked as `ON_DEMAND` with that model id.
- System messages are joined into one. Tools go out as `FUNCTION` tools, and tool calls come back as Desk tool
  calls. An assistant message that carries tool calls is sent with `content: null`, as OCI's SDK requires.
- The answer is streamed (`isStream: true`, with the token counts at the end), so it appears as it is written. An
  answer that ends without a finish reason, or with a piece that cannot be read, is not used.
- The answer's token counts are recorded like any other provider's.

## Reasoning

Some models think before they answer, and OCI turns that on by default. On 29 Nov 2026, a 150-token answer from a
model imported into OCI spent 125 of its tokens on reasoning. So Desk sends `reasoningEffort: NONE` unless you
choose otherwise. A model that refuses the setting is asked once more without it, and is not sent it again while
the engine runs. Choose **Leave it to the model** to never send it.

## API keys (bearer tokens)

OCI Generative AI also issues API keys that are sent as a bearer token. On 29 Nov 2026 one was tried against a
dedicated endpoint in me-riyadh-1 and was answered 404 ("Authorization failed or requested resource not found"),
even with an IAM policy naming the key. A request to the same endpoint signed with an API signing key was
answered. So Desk uses signing only.

## Limits

- No model list: OCI lists models through a different API, so you type the endpoint or model id.
- A sealed workspace accepts the provider only if its address is on the workspace's own network list, as with any
  other provider.
