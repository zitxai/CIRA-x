"""One neutral way to reach a model, configured from the environment and nothing else.

With no router and no model configured, from_env() returns None and the deterministic planner
answers. That is the path every test and the offline replay take: no network, no key, nothing to
install.

What a model returns is a proposal. The planner's tool allowlist, the plan gate and the abstention
guard decide what may be shown and what may be acted on, and they are unchanged by this adapter.
This module executes nothing and holds no key of its own: the operator's router keeps its own
configuration, and the key is read from the environment at call time, never stored here.
"""
from __future__ import annotations

import os
import re
from typing import Any

ENV_ROUTER = "CIRAXAI_MODEL_ROUTER"
ENV_MODEL = "CIRAXAI_MODEL"
ENV_KEY = "CIRAXAI_MODEL_KEY"

# Anything that names who ran the model is scrubbed before it reaches a log line, an error string
# or a response. The console may say which planner ran and how long it took, never what ran it.
_PROVIDER = re.compile(r"(?i)\b(openai|anthropic|groq|gemini|google|mistral|deepseek|qwen|llama|"
                       r"ollama|cohere|azure|bedrock|vertex|replicate|huggingface|gpt[\w.\-]*)\b")
_MASK = "the model provider"


def redact(text: Any) -> str:
    """Replace a provider name with a neutral phrase. Never raises."""
    return _PROVIDER.sub(_MASK, str(text or ""))


class ModelAdapter:
    """A callable the planner can use, or nothing at all."""

    def __init__(self, router_path: str, model: str, has_key: bool) -> None:
        self._router_path = router_path
        self._model = model
        self._has_key = has_key
        self._router: Any = None

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "ModelAdapter | None":
        """Return an adapter only when both the router and the model are configured."""
        env = os.environ if env is None else env
        router = str(env.get(ENV_ROUTER) or "").strip()
        model = str(env.get(ENV_MODEL) or "").strip()
        if not router or not model:
            return None
        return cls(router, model, bool(str(env.get(ENV_KEY) or "").strip()))

    @property
    def configured(self) -> bool:
        return bool(self._router_path and self._model)

    def _load(self) -> Any:
        if self._router is None:
            import sys

            if self._router_path not in sys.path:
                sys.path.insert(0, self._router_path)
            import arsenal  # noqa: PLC0415 - the operator's own router; its config holds the key

            self._router = arsenal
        return self._router

    def call(self, prompt: str, system: str) -> dict[str, Any]:
        """One bounded call. Any failure is returned as data, scrubbed, and the planner falls back."""
        provider, _, model_id = self._model.partition(":")
        try:
            router = self._load()
            cfg = router.load_config()[provider]
            res = router.call_model(provider, cfg, model_id, prompt, system, 600)
        except Exception as exc:  # a missing router, a missing key and a dead provider all land here
            return {"ok": False, "text": None, "latency_ms": None,
                    "error": redact(f"{type(exc).__name__}: {exc}")[:300]}
        return {"ok": bool(res.get("ok")), "text": res.get("text"),
                "latency_ms": res.get("latency_ms"), "error": redact(res.get("error"))[:300] or None}

    def __repr__(self) -> str:  # never the model id, never the key
        return ("ModelAdapter(router=%s, model=%s, key=%s)"
                % ("set" if self._router_path else "unset",
                   "set" if self._model else "unset",
                   "set" if self._has_key else "unset"))
