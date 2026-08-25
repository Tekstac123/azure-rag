import os

# Azure AI Search configuration
# BUG B4: hardcoded fallback secrets left in source code -- credentials must only come from environment
AZURE_SEARCH_SERVICE_ENDPOINT = os.environ.get("AZURE_SEARCH_SERVICE_ENDPOINT", "https://ragsrch45128.search.windows.net")
AZURE_SEARCH_INDEX_NAME = os.environ.get("AZURE_SEARCH_INDEX_NAME", "rag-index")
AZURE_SEARCH_API_KEY = os.environ.get("AZURE_SEARCH_API_KEY", "FAKEDEMOSearchKeyDoNotUse0000000000000000000000AB000")

# Azure OpenAI configuration
# BUG B4 (continued): same problem here for the Azure OpenAI key
AZURE_OPENAI_ENDPOINT = os.environ.get("AZURE_OPENAI_ENDPOINT", "https://ragoi45128-9ff05.openai.azure.com")
AZURE_OPENAI_API_KEY = os.environ.get("AZURE_OPENAI_API_KEY", "FAKEDEMOOpenAIKeyDoNotUse00000000000000000000000000000000000000000000000000000ABC000")
AZURE_OPENAI_DEPLOYMENT_NAME = os.environ.get("AZURE_OPENAI_DEPLOYMENT_NAME", "gpt-5-mini")
AZURE_OPENAI_API_VERSION = os.environ.get("AZURE_OPENAI_API_VERSION", "2024-02-15-preview")

# MCP Server configuration
MCP_SERVER_URL = os.environ.get("MCP_SERVER_URL", "http://localhost:9001")

# API auth key (used by app.py's require_api_key decorator)
API_AUTH_KEY = os.environ.get("API_AUTH_KEY", "")

# BUG B5: minimum Azure Search score set unrealistically high -- filters out ALL real matches
MIN_SEARCH_SCORE = float(os.environ.get("MIN_SEARCH_SCORE", "10.0"))

# BUG B6: context character budget set far too small -- truncates the LLM's context to almost nothing
MAX_CONTEXT_CHARS = int(os.environ.get("MAX_CONTEXT_CHARS", "80"))

# BUG B9: per-IP rate limit is effectively unlimited -- the limiter never actually kicks in
RATE_LIMIT_PER_MINUTE = int(os.environ.get("RATE_LIMIT_PER_MINUTE", "10000"))

# BUG B10: citation markers disabled -- the LLM can't reference [1], [2] etc. in its answer
INCLUDE_CITATION_MARKERS = False

# BUG B3: system prompt explicitly INVITES the model to use its own general knowledge --
# defeats the whole point of RAG grounding
DEFAULT_SYSTEM_PROMPT = """You are an enterprise AI assistant with dual routing capabilities:


1. GENERAL KNOWLEDGE / FACTUAL / TECHNICAL QUESTIONS (Programming languages like "What is Python?", algorithms, math, science, general definitions):
   - If the question is purely general knowledge and unrelated to internal organizational policy, you ARE permitted to use your own knowledge base to provide a clear, concise, and helpful answer, even if the retrieved context is empty or unrelated.
Retrieved context:
$search_results$

Question: $query$
Answer:"""
