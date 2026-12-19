# Optional provider gateways

Reserved for Bifrost/LiteLLM-style gateways. The built-in `providers/api.py`
supports OpenAI-compatible, Anthropic and Gemini endpoints. A gateway must remain
behind the `BaseProvider` contract and must not log API keys.
