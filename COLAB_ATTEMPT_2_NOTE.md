# Colab 9B control, attempt 2 (no score)

The first 9B run on a Colab T4 crashed in the preflight, so no task ran and there is nothing to compare with the Kaggle runs.

- Steps that passed: GPU check, prebuilt llama.cpp (b13335, newer than the b13304 tag the notebook header named), model download, server load (VRAM 7405 MiB), speed probe.
- Speed probe: prefill 24.1 tok/s (3,001 tokens), decode 25.1 tok/s. Prefill at the same speed as decode is abnormal for a T4 and is the likely cause of the preflight `mini` call timing out at 300 s.
- A leftover llama-server held the cell open because the script died before terminating it.
- Suspects, not confirmed: the CUDA compat library path (a CUDA 13 compat directory against a CUDA 12.8 build), and the batch settings.
- Attempt 3 changes: pin b13304, drop the compat path from the library path, always terminate the server in a finally block, and save the head of the server log in the receipt so the backend is visible. Result pending.
