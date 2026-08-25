# RAG Assessment 1 — Skeleton (Learner Baseline)

This repository is the **learner-facing starting point** for the Azure RAG hands-on lab. It contains an intentionally broken Flask + Azure AI Search + Azure OpenAI application. Your job is to configure the Azure resources it needs, then find and fix the code-level defects it ships with, so it behaves correctly against the supplied test prompts.

## What's in this repo

```text
app/
  app.py                  Flask app: retrieval + generation + MCP routing (contains 10 seeded code bugs)
  config.py               Azure endpoints, keys, thresholds, feature flags (contains configuration bugs)
  requirements.txt        Python dependencies
  templates/
    index.html            "RAG Test Console" web UI

mcp_server/
  server.py               Local MCP tool server (/tools/get_latest_policy)
  policy_data.json        Live policy record returned by the MCP tool

knowledge_base_docs/
  01_system_access_request_process_v2_CURRENT.md
  02_system_access_request_process_v1_DEPRECATED.md
  03_system_access_request_process_DUPLICATE.md
  04_privileged_access_approval_v2_CURRENT.md
  05_privileged_access_approval_v1_DEPRECATED.md
  06_office_wifi_setup_IRRELEVANT.md
  07_system_access_audit_log_CONTAINS_PII.md

ASSESSMENT.md             The 18 test cases you need to make pass
README.md                 This file
```

## The 18 test cases

- **Part A (A1–A8): Azure infrastructure** — configure AI Search, Blob Storage, OpenAI model deployments, indexer, VM env vars, and verify routing behaviour end-to-end.
- **Part B (B1–B10): Code fixes** — each bug is a small, targeted change (1–5 lines) in either `app/app.py` or `app/config.py`.

Read `ASSESSMENT.md` for the full task list, sample prompts, expected before/after responses, and exact fix instructions.

## Getting started

The Azure VM is pre-provisioned. `git clone` this repo into `/opt/rag-lab/`, then follow the numbered steps in the accompanying step-by-step deployment guide.

## Important

- Do not restructure the app or remove modules — every seeded bug is designed to be a small in-place fix.
- Do not commit any real API keys back to this repo. Keys live only in `/etc/environment.d/rag-lab.conf` on the VM.
- Capture before/after evidence (query + response) for each fix — that is the deliverable.
