#!/usr/bin/env bash
# Recopie prompts, schémas, briefs et personas depuis specs/.
# Attention : écrase les copies, donc les réglages de prompts faits dans backend/app/.
set -euo pipefail
cd "$(dirname "$0")/.."

mkdir -p backend/app/prompts backend/app/resources evals/briefs
cp specs/prompts/*.md backend/app/prompts/
cp specs/schemas/*.json specs/examples/brief-poc.json backend/app/resources/
cp specs/evals/personas.jsonl evals/
cp specs/examples/brief-*.json evals/briefs/
