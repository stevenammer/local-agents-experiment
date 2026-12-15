# License check (queue 8, job 14)

This isn't legal advice. It only reports what the official texts I opened say, and marks what I didn't open. I didn't open the public experiment repo, so I can't say what it actually contains. The split that matters in these texts is running something yourself versus giving copies to other people: most conditions below bite on redistribution, not on private use.

## llama.cpp

OPENED: the LICENSE file in the official ggml-org/llama.cpp repo, at https://github.com/ggml-org/llama.cpp/blob/master/LICENSE (accessed Dec 14, 2026). The opened text is headed "MIT License" and grants permission, free of charge, to use, copy, modify, merge, publish, distribute, sublicense and sell copies, subject to conditions. The condition visible in the opened text is that the copyright notice and permission notice be included in all copies or substantial portions. It also says the software is provided "AS IS", without warranty, and limits liability. The copyright line itself didn't come through in the page text I opened, so I'm not naming a copyright holder from it.

NOT OPENED: the repo's licenses directory and any third party component licenses bundled with a prebuilt tarball. If a prebuilt binary is ever redistributed, those texts would need opening first. UNVERIFIED.

## mini-swe-agent

OPENED: LICENSE.md in the official SWE-agent/mini-swe-agent repo, raw text at https://raw.githubusercontent.com/SWE-agent/mini-swe-agent/main/LICENSE.md (accessed Dec 14, 2026). It's the MIT License, copyright 2025 Kilian A. Lieret and Carlos E. Jimenez. Same shape as above: permission to use, copy, modify, merge, publish, distribute, sublicense and sell, provided the copyright notice and permission notice are included in all copies or substantial portions. Provided "AS IS", without warranty, with liability limited.

NOT OPENED: licenses of its Python dependencies, and whether the version actually run matches the main branch text I opened. UNVERIFIED.

## Qwen3.6-35B-A3B

OPENED: the LICENSE file in the official Qwen/Qwen3.6-35B-A3B repo on Hugging Face, at https://huggingface.co/Qwen/Qwen3.6-35B-A3B/blob/main/LICENSE (accessed Dec 14, 2026). It's the Apache License, Version 2.0, with "Copyright 2026 Alibaba Cloud" in the appendix. What the text says, in short:

- Section 2 grants a perpetual, worldwide, non-exclusive, no-charge, royalty-free, irrevocable copyright license to reproduce, prepare derivative works, publicly display, publicly perform, sublicense and distribute the work and derivative works in source or object form.
- Section 3 grants a patent license on the same terms for patent claims necessarily infringed by a contribution, and says that patent license terminates if you start patent litigation alleging the work or a contribution infringes.
- Section 4 covers redistribution: you may reproduce and distribute copies or derivative works in any medium, with or without modifications, provided you give recipients a copy of the license, mark modified files with prominent notices saying you changed them, retain copyright, patent, trademark and attribution notices in the source form of derivative works you distribute, and include readable attribution notices from any NOTICE file the work includes.
- Section 6 says the license doesn't grant permission to use the licensor's trade names, trademarks, service marks or product names, except as required for reasonable and customary use in describing origin and reproducing NOTICE content.
- Sections 7 and 8: provided "AS IS" without warranties, with liability limited, and you are solely responsible for determining whether using or redistributing is appropriate.

NOT OPENED: whether that repo contains a NOTICE file, and the model card's own wording about the license. The appendix copyright line is the only holder named in the text I opened. UNVERIFIED beyond that.

## Unsloth quants

OPENED: the README of unsloth/Qwen3.6-35B-A3B-GGUF at a pinned revision, https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/raw/a483e9e6cbd595906af30beda3187c2663a1118c/README.md (accessed Dec 14, 2026). Its front matter declares "license: apache-2.0", gives a license_link pointing at the Qwen LICENSE file opened above, and names Qwen/Qwen3.6-35B-A3B as the base model. I didn't find a separate Unsloth license text in the part of the README I opened, and I didn't open the rest of that repo's file list.

NOT OPENED: any separate Unsloth terms for the quantization itself, any NOTICE file in that repo, and the current unpinned README. So the only license text I can point to for the quants is the Apache 2.0 text the card links to. Whether quantization counts as a modified file needing a prominent change notice under section 4(b) is a reading of the text I won't make here. UNVERIFIED.

## What this means for the repo and the runs, as text only

- Running llama.cpp, mini-swe-agent and the model privately: none of the opened texts state a fee, a user limit or a use restriction for that. The conditions quoted above are about copies given to others.
- Putting copies of their code, configs copied from their templates, or model files in a public repo: the MIT texts say include the copyright and permission notices; the Apache text says include a copy of the license, mark modified files, and retain notices. Whether a config file counts as a substantial portion or a derivative work isn't something these texts answer on their own.
- Naming: the Apache text doesn't grant trademark rights in the licensor's product names beyond describing origin. The MIT texts I opened don't mention trademarks at all.
- Warranty: all three texts say "AS IS" and limit liability. None promises the software or model works.

Flags: public repo contents NOT OPENED; llama.cpp third party licenses NOT OPENED; Qwen and Unsloth NOTICE files NOT OPENED; dependency licenses NOT OPENED; version match between texts opened and versions run UNVERIFIED.
