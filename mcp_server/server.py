"""
Custom MCP-style tool server for the Context Engineering RAG lab.

NOTE ON SCOPE: for lab simplicity this exposes the tool over a plain HTTP/JSON
endpoint rather than the full MCP stdio/SSE transport, so it's easy to run
and restart on the EC2 instance alongside the Flask app. Conceptually it plays
the same role as an MCP tool: the AI application calls it, gets a tool result,
and folds that result into the model's context.

Tool: get_latest_policy
Purpose: fetch the current system access policy from an external "live" policy
         system (policy_data.json) that is NOT part of the Bedrock Knowledge Base -
         simulating a case where the freshest information lives outside the KB.
Input:   { "query": "<user's question>" }
Output (BASELINE / FLAWED): a noisy, inconsistently-structured JSON blob that is
         hard for the model to use cleanly as context. This is what Task 12
         asks learners to fix.
"""

import json
from datetime import datetime, timezone
from flask import Flask, request, jsonify

app = Flask(__name__)

with open("policy_data.json") as f:
    POLICY_DATA = json.load(f)


@app.route("/tools/get_latest_policy", methods=["POST"])
def get_latest_policy():
    _ = request.get_json(silent=True) or {}

    # FLAW: dumps the entire raw record plus debug/internal fields, with no
    # clear "here is the answer" framing. A model given this has to guess
    # which parts matter.
    response = {
        "data": POLICY_DATA,
        "status_code": 200,
        "_debug": {
            "server_time": datetime.now(timezone.utc).isoformat(),
            "cache_hit": False,
            "internal_note": "policy_data.json read from local disk, no auth applied",
        },
    }
    return jsonify(response)


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=9001)
