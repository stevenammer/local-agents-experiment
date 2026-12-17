# Colab run guards (Muse Q71, reviewed Dec 17)

Run both before every Colab run. Both are standard library only.

- `python3 nb_regress.py OLD.ipynb NEW.ipynb colab_must_keep.json` flags any must-keep fix that went missing between notebook versions. Exit 1 on LOST or MISSING-IN-BOTH; exit 2 on an empty checks list. `--strict-pins` also fails on a changed pin.
  - Real check: v3 -> v5 prints LOST for the compat filter and the pkill, the exact regression that cost the Dec 17 v5 run. v6 -> v7 passes.
  - Regex checks match one cell as a whole string: use `(?m)` for `^`/`$` per line.
- `python3 receipt_guard.py RECEIPT.json DECLARED.json` refuses a run whose recorded setup differs from the declared one. Not yet tried on a real receipt.

Tests: 18 + 19 pass (unittest, run with python3 -I). Updated in Muse Q72.
