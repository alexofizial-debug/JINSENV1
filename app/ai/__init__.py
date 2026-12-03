from ..config import get_api_key
from .providers import AIError, AnthropicProvider, Cancelled, OpenAICompatProvider, Provider  # noqa: F401  (reexport)


def make_provider(settings) -> Provider:
    """Crea el proveedor según la configuración."""
    if settings.provider == "openai_compat":
        return OpenAICompatProvider(settings.local_base_url, settings.local_model,
                                    get_api_key("local"), settings.max_tokens)
    return AnthropicProvider(get_api_key("anthropic"), settings.model, settings.max_tokens, settings.web_search)
