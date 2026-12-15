# Colab T4 attempt 1 (Dec 15): timeouts, not comparable

- Setup: Colab Pro T4 (one 15 GB GPU, 12 GB RAM), Qwen3.6-35B-A3B Q4_K_M (22 GB), prebuilt llama.cpp b13304, `--n-cpu-moe 26`, same 6 screening tasks and harness as the Kaggle batches.
- First failure: llama-server could not bind port 8080 because Colab already uses it. One change (port 8099) fixed it.
- Result: all 6 tasks hit the 25 minute per-task cap with no patch. Whole run took 162 minutes. Measured generation was about 0.95 tokens/s; the GPU sat near 1% utilization while the CPU handled the offloaded experts.
- Reading: these are timeouts caused by offload speed, not model failures. They are not scored and are not pooled with the Kaggle batches.
- Not yet tried: fewer offloaded layers (expected to help only a little), a longer cap, or a model that fits fully on the T4.
