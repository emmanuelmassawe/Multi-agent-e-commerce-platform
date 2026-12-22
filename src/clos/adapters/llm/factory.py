"""Choose a local synthetic LLM or configured Gemini key pool."""

from clos.adapters.llm.cache import CachingLLM
from clos.adapters.llm.gemini import build_gemini_llm
from clos.adapters.llm.providers import FakeLLM, FallbackLLM
from clos.application.llm import LLMCachePort, LLMPort
from clos.config import Settings


def build_worker_llm(settings: Settings, cache: LLMCachePort | None = None) -> LLMPort:
    primary = (
        settings.gemini_api_key.get_secret_value() if settings.gemini_api_key is not None else ""
    )
    fallbacks = (
        settings.gemini_fallback_api_keys.get_secret_value().split(",")
        if settings.gemini_fallback_api_keys is not None
        else []
    )
    keys = [primary, *fallbacks]
    if any(key.strip() for key in keys):
        base: LLMPort = FallbackLLM(
            primary=build_gemini_llm(keys, settings.gemini_model),
            fallback=build_gemini_llm(keys, settings.gemini_fallback_model),
        )
    elif settings.app_env in {"local", "test", "development"}:
        base = FakeLLM()
    else:
        raise RuntimeError("GEMINI_API_KEY is required outside local and test environments")
    return CachingLLM(base, cache) if cache is not None else base
