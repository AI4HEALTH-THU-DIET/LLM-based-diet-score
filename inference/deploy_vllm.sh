#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
source "${1:-deployment.env}"
for key in MODEL_PATH SERVED_MODEL_NAME HOST PORT TENSOR_PARALLEL_SIZE DTYPE MAX_MODEL_LEN MAX_NUM_SEQS GPU_MEMORY_UTILIZATION; do
  [[ -n "${!key:-}" ]] || { echo "Fill deployment parameter: $key" >&2; exit 2; }
done
exec vllm serve "$MODEL_PATH" \
  --served-model-name "$SERVED_MODEL_NAME" --host "$HOST" --port "$PORT" \
  --tensor-parallel-size "$TENSOR_PARALLEL_SIZE" --dtype "$DTYPE" \
  --max-model-len "$MAX_MODEL_LEN" --max-num-seqs "$MAX_NUM_SEQS" \
  --gpu-memory-utilization "$GPU_MEMORY_UTILIZATION" --generation-config vllm
