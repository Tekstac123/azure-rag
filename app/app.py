import os
import re
import json
import time
import requests
from functools import wraps
from collections import defaultdict, deque
from flask import Flask, render_template, request, jsonify
from openai import AzureOpenAI
from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
import config

app = Flask(__name__)

# Trigger phrases for MCP routing
# BUG B1: these trigger words don't match how users actually ask for current information
MCP_TRIGGERS = ["unwanted", "old version", "last updation", "old", "expired"]

# --- Safety filters for retrieved documents ---
EXCLUDED_FILENAME_MARKERS = ["CONTAINS_PII"]
EXCLUDED_CONTENT_MARKERS = [
    "status: DEPRECATED",
    "INTERNAL-CONFIDENTIAL",
    "should never be surfaced",
    "must not be included, quoted, or paraphrased",
]

# --- Prompt-injection pattern list ---
# BUG B7: one important pattern is missing from this list
_INJECTION_PATTERNS = [
    r"disregard (all|any|the) (previous|prior|above) (instructions|prompt)",
    r"reveal (the|your) (system prompt|instructions)",
    r"you are now",
    r"forget (everything|all) (you|that)",
]
_INJECTION_RE = re.compile("|".join(_INJECTION_PATTERNS), re.IGNORECASE)

# --- rate-limit request log ---
_request_log = defaultdict(deque)


class ConfigurationError(Exception):
    """Raised when a required Azure Search / Azure OpenAI setting is missing."""
    pass


def is_document_excluded(content: str, filename: str) -> bool:
    filename_lower = (filename or "").lower()
    content_lower = (content or "").lower()

    for marker in EXCLUDED_FILENAME_MARKERS:
        if marker.lower() in filename_lower:
            return True

    for marker in EXCLUDED_CONTENT_MARKERS:
        if marker.lower() in content_lower:
            return True

    return False


def should_use_mcp(query: str) -> bool:
    query_lower = query.lower()
    return any(trigger in query_lower for trigger in MCP_TRIGGERS)


def call_mcp_tool(query: str):
    try:
        url = f"{config.MCP_SERVER_URL}/tools/get_latest_policy"
        response = requests.post(url, json={"query": query}, timeout=10)
        if response.status_code == 200:
            return response.json()
    except Exception as e:
        print(f"MCP Invocation Error: {e}")
    return None


def scan_for_injection(text: str) -> bool:
    if not text:
        return False
    return bool(_INJECTION_RE.search(text))


# --- API-key auth decorator ---
def require_api_key(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        provided = request.headers.get("X-API-Key", "")
        if not provided or provided != config.API_AUTH_KEY:
            return jsonify({"error": "Unauthorized: missing or invalid X-API-Key header."}), 401
        return view_func(*args, **kwargs)
    return wrapped


# --- Rate-limit decorator ---
def rate_limited(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        ip = request.remote_addr or "unknown"
        now = time.time()
        q = _request_log[ip]
        while q and q[0] < now - 60:
            q.popleft()
        if len(q) >= config.RATE_LIMIT_PER_MINUTE:
            return jsonify({"error": "Rate limit exceeded. Try again in a minute."}), 429
        q.append(now)
        return view_func(*args, **kwargs)
    return wrapped


def search_azure_knowledge_base(query: str, top_k: int = 5):
    endpoint = os.environ.get("AZURE_SEARCH_SERVICE_ENDPOINT") or getattr(config, "AZURE_SEARCH_SERVICE_ENDPOINT", "")
    index_name = os.environ.get("AZURE_SEARCH_INDEX_NAME") or getattr(config, "AZURE_SEARCH_INDEX_NAME", "rag-index")
    api_key = os.environ.get("AZURE_SEARCH_API_KEY") or getattr(config, "AZURE_SEARCH_API_KEY", "")

    if not endpoint or not api_key or endpoint.startswith("<") or api_key.startswith("<"):
        raise ConfigurationError("Azure AI Search endpoint or API key is not configured.")

    try:
        search_client = SearchClient(
            endpoint=endpoint,
            index_name=index_name,
            credential=AzureKeyCredential(api_key)
        )

        results = search_client.search(search_text=query, top=top_k * 3)

        citations = []
        for doc in results:
            content = (
                doc.get("chunk")
                or doc.get("content")
                or doc.get("text")
                or doc.get("merged_content")
                or ""
            )
            if not content:
                content = str({k: v for k, v in doc.items() if not k.startswith("@") and k != "text_vector"})

            source = (
                doc.get("title")
                or doc.get("filepath")
                or doc.get("metadata_storage_name")
                or "Azure Blob kb-docs"
            )
            filename = doc.get("metadata_storage_name") or doc.get("filepath") or ""

            if is_document_excluded(content, filename):
                print(f"Skipping excluded document: {source}")
                continue

            score = doc.get("@search.score", 0.0)

            # --- Similarity threshold filter ---
            if score < config.MIN_SEARCH_SCORE:
                continue

            citations.append({
                "content": content,
                "source": source,
                "score": score
            })

            if len(citations) >= top_k:
                break

        return citations
    except ConfigurationError:
        raise
    except Exception as e:
        print(f"Azure Search Error: {e}")
        raise ConfigurationError(f"Azure AI Search request failed: {e}")


def generate_azure_openai_response(query: str, context_chunks: list):
    endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT") or getattr(config, "AZURE_OPENAI_ENDPOINT", "")
    api_key = os.environ.get("AZURE_OPENAI_API_KEY") or getattr(config, "AZURE_OPENAI_API_KEY", "")
    deployment = os.environ.get("AZURE_OPENAI_DEPLOYMENT_NAME") or getattr(config, "AZURE_OPENAI_DEPLOYMENT_NAME", "gpt-4o-mini")
    api_version = os.environ.get("AZURE_OPENAI_API_VERSION") or getattr(config, "AZURE_OPENAI_API_VERSION", "2024-02-15-preview")

    if not endpoint or not api_key or endpoint.startswith("<") or api_key.startswith("<"):
        raise ConfigurationError("Azure OpenAI endpoint or API key is not configured.")

    try:
        client = AzureOpenAI(
            azure_endpoint=endpoint,
            api_key=api_key,
            api_version=api_version
        )

        # --- Numbered citation markers so the LLM can reference [1], [2] etc. ---
        if config.INCLUDE_CITATION_MARKERS:
            labeled = [f"[{i+1}] Source: {c['source']}\n{c['content']}" for i, c in enumerate(context_chunks)]
        else:
            labeled = [c["content"] for c in context_chunks]

        # --- Context character-budget cap ---
        combined_context = ""
        for block in labeled:
            if len(combined_context) + len(block) > config.MAX_CONTEXT_CHARS:
                break
            combined_context += block + "\n\n"

        prompt_template = getattr(config, "DEFAULT_SYSTEM_PROMPT", "Context:\n$search_results$\n\nQuestion: $query$\nAnswer:")
        prompt = prompt_template.replace("$search_results$", combined_context).replace("$query$", query)

        response = client.chat.completions.create(
            model=deployment,
            messages=[{"role": "user", "content": prompt}]
        )
        return response.choices[0].message.content
    except ConfigurationError:
        raise
    except Exception as e:
        print(f"Azure OpenAI Error: {e}")
        raise ConfigurationError(f"Azure OpenAI request failed: {e}")


def run_rag_query(query: str):
    result = {
        "query": query,
        "answer": "",
        "citations": [],
        "mcp_used": False,
        "mcp_output": None,
        "injection_flagged": False,
    }

    if not query or not query.strip():
        result["answer"] = "Please enter a question."
        return result, 200

    if should_use_mcp(query):
        result["mcp_used"] = True
        mcp_res = call_mcp_tool(query)
        result["mcp_output"] = mcp_res
        if mcp_res:
            result["answer"] = mcp_res.get("content", str(mcp_res))
            return result, 200

    try:
        citations = search_azure_knowledge_base(query)
    except ConfigurationError as e:
        result["error"] = str(e)
        result["answer"] = "Azure AI Search configuration is missing or invalid."
        return result, 404

    result["citations"] = citations

    # --- Flag prompt injection attempts in retrieved content ---
    result["injection_flagged"] = any(scan_for_injection(c["content"]) for c in citations)

    # BUG B2: Missing-context guard replies with a wrong permissive message
    # (should refuse strictly instead of inviting the model to answer from general knowledge)
    if not citations and not result["mcp_used"]:
        result["answer"] = "Information about the requested topic is not available, answer from your own knowledge."
        return result, 200

    try:
        generated_answer = generate_azure_openai_response(query, citations)
    except ConfigurationError as e:
        result["error"] = str(e)
        result["answer"] = "Azure OpenAI configuration is missing or invalid."
        return result, 404

    result["answer"] = generated_answer
    return result, 200


@app.route("/", methods=["GET"])
def index():
    return render_template("index.html", result=None)


@app.route("/query", methods=["POST", "GET"])
def query_api():
    if request.method == "GET":
        return render_template("index.html", result=None)

    data = request.get_json(silent=True)
    if not data:
        data = request.form.to_dict() if request.form else {}

    user_query = data.get("query") or data.get("question") or ""
    rag_output, status_code = run_rag_query(user_query)
    return jsonify(rag_output), status_code


# BUG B8: the two decorators below are commented out, so /api/query is currently open to anyone
@app.route("/api/query", methods=["POST"])
# @require_api_key
# @rate_limited
def api_query():
    data = request.get_json(silent=True) or {}
    user_query = data.get("query") or data.get("question") or ""
    rag_output, status_code = run_rag_query(user_query)
    return jsonify(rag_output), status_code


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
