# patch_cleaner

Strips junk files from a model's patch before it's scored: lockfiles (package-lock.json, yarn.lock, pnpm-lock.yaml, poetry.lock) and backup copies (*.backup, *.bak, *.orig, *~), plus new node_modules, __pycache__ and .pyc files. A file on the task's edit list is never removed. Other off-list files are kept and named in a warning, so the allowed-files gate still decides them.

Written by Muse (free worker) from a Drive queue, Dec 17. Checked by Claude: 37/37 tests pass, and on the two saved free-model patches that carried junk, it removed only the backup file and the lockfile and kept the real code change. Python 3 standard library only.

    python3 patch_cleaner.py patch.diff --edit-files path/to/file.js > clean.diff
