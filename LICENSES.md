# Licenses

Read date for every page below: 2026-12-14. Quotes are under 15 words each.
This isn't legal advice. It's what the official pages I opened say.

Short version: everything below is MIT or Apache 2.0 on the page I opened.
I didn't see a clause in the MIT or Apache text I opened that bars
evaluating the item or publishing your own evaluation results. The duties
that do bite are notice duties when you copy or redistribute the software
or weights themselves. Publishing numbers, writeups, and your own code is
a different act from redistributing their code or weights, and neither
license text I opened puts a results embargo on it.

## Table

| Item | License | URL read | Date | Restriction that matters |
| --- | --- | --- | --- | --- |
| llama.cpp | MIT | https://github.com/ggml-org/llama.cpp | 2026-12-14 | Keep copyright and permission notices in copies. Model licenses are separate. |
| mini-swe-agent | MIT | https://github.com/SWE-agent/mini-swe-agent | 2026-12-14 | Keep notices in copies. Citation is requested in the README. |
| Qwen3.6-35B-A3B | Apache 2.0 | https://huggingface.co/Qwen/Qwen3.6-35B-A3B/blob/main/LICENSE | 2026-12-14 | Redistribution duties, no trademark grant, patent clause. |
| Unsloth GGUF quant of Qwen3.6-35B-A3B | apache-2.0, linking to Qwen's LICENSE | https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/raw/a483e9e6cbd595906af30beda3187c2663a1118c/README.md | 2026-12-14 | Same Apache duties. README revision is pinned, see flag below. |
| Qwen3.5-9B | Apache 2.0 | https://huggingface.co/Qwen/Qwen3.5-9B/blob/main/LICENSE | 2026-12-14 | Redistribution duties, no trademark grant, patent clause. |
| Freehand (Microsoft) | MIT | https://github.com/microsoft/FreeHand | 2026-12-14 | Keep notices in copies. Trademark limits and no-sandbox warning. |

## What MIT allows, on the text I opened

MIT text: https://opensource.org/license/MIT (read 2026-12-14)

- It grants rights to "use, copy, modify, merge, publish, distribute"
  and sell copies (https://opensource.org/license/MIT, read 2026-12-14).
- The condition is that the copyright notice and permission notice are
  "included in all copies or substantial portions" of the software
  (https://opensource.org/license/MIT, read 2026-12-14).
- It gives no warranty. The text says the software is provided "AS IS",
  without warranty of any kind (https://opensource.org/license/MIT, read
  2026-12-14).
- How it reads for evaluation: running llama.cpp, mini-swe-agent, or
  Freehand to evaluate them is use, which the grant covers. Publishing
  your results isn't restricted by this text. If you publish a copy or a
  modified version of their code, include their notices.

## What Apache 2.0 allows, on the text I opened

Apache text: https://www.apache.org/licenses/LICENSE-2.0 (read 2026-12-14)
Qwen3.6 LICENSE: https://huggingface.co/Qwen/Qwen3.6-35B-A3B/blob/main/LICENSE
(read 2026-12-14)
Qwen3.5-9B LICENSE: https://huggingface.co/Qwen/Qwen3.5-9B/blob/main/LICENSE
(read 2026-12-14)

- Both Qwen LICENSE files are headed "Apache License" and "Version 2.0,
  January 2004", with copyright held by Alibaba Cloud in the appendix
  (https://huggingface.co/Qwen/Qwen3.6-35B-A3B/blob/main/LICENSE, read
  2026-12-14; https://huggingface.co/Qwen/Qwen3.5-9B/blob/main/LICENSE,
  read 2026-12-14).
- The grant covers rights to "reproduce, prepare Derivative Works of,
  publicly display" and distribute the work
  (https://www.apache.org/licenses/LICENSE-2.0, read 2026-12-14). It also
  grants a patent license to "use, offer to sell, sell, import" the work
  (same URL, read 2026-12-14).
- Redistribution duties: give recipients "a copy of this License", mark
  modified files, and retain copyright, patent, trademark, and
  attribution notices (https://www.apache.org/licenses/LICENSE-2.0, read
  2026-12-14). If there's a NOTICE file, derivative works you distribute
  must include its attribution notices (same URL, read 2026-12-14).
- Trademarks aren't granted. The license "does not grant permission to use
  the trade names" or trademarks of the licensor, beyond describing origin
  (https://www.apache.org/licenses/LICENSE-2.0, read 2026-12-14). How it
  reads: you can say you evaluated Qwen3.6-35B-A3B. Don't brand your own
  product as Qwen or imply Alibaba endorses it.
- Patent risk clause: if you bring patent litigation alleging the work
  infringes, your patent licenses for that work terminate
  (https://www.apache.org/licenses/LICENSE-2.0, read 2026-12-14).
- No warranty. The work is provided "AS IS" without warranties
  (https://www.apache.org/licenses/LICENSE-2.0, read 2026-12-14).
- How it reads for evaluation: downloading, running, and benchmarking the
  weights is use and reproduction the grant covers. Publishing your
  results isn't restricted by this text. If you redistribute weights or a
  quant, the notice and license-copy duties apply.

## Item notes

- llama.cpp: the repo page lists "License: MIT License (MIT)"
  (https://github.com/ggml-org/llama.cpp, read 2026-12-14). The README
  acknowledgements list bundled components under their own licenses, for
  example an HTTP server and a JSON library under MIT, and a hash library
  as public domain (same URL, read 2026-12-14). How it reads: llama.cpp's
  MIT license doesn't license the model you load into it. Check each
  model's license separately, as done below for Qwen.
- mini-swe-agent: the repo page lists "License: MIT License (MIT)"
  (https://github.com/SWE-agent/mini-swe-agent, read 2026-12-14). The
  README asks users to cite the SWE-agent paper if they found the work
  helpful (same URL, read 2026-12-14). That's a citation request on the
  page I opened, not a condition in the MIT text I opened. Cite it anyway
  if you publish results. It costs nothing and it's what they asked for.
- Qwen3.6-35B-A3B: the model card calls it the "first open-weight variant
  of Qwen3.6" (https://huggingface.co/Qwen/Qwen3.6-35B-A3B, read
  2026-12-14). The card's extracted text didn't show a license field, so
  I relied on the repo's LICENSE file above, not the card. The card asks
  for a citation if you find the work helpful (same URL, read 2026-12-14).
- Unsloth GGUF quant: the raw README frontmatter I opened says
  "license: apache-2.0" and links to Qwen's LICENSE file, with
  Qwen/Qwen3.6-35B-A3B as base model
  (https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/raw/a483e9e6cbd595906af30beda3187c2663a1118c/README.md,
  read 2026-12-14). The rendered card is at
  https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF (read 2026-12-14),
  but its extracted text didn't show the license field either.
  UNVERIFIED: that pinned README revision may not be the current main
  revision. I didn't open the current main raw README, so I can't confirm
  today's frontmatter hasn't changed. Recheck before redistributing.
- Qwen3.5-9B: the model card is at https://huggingface.co/Qwen/Qwen3.5-9B
  (read 2026-12-14). Its extracted text also didn't show a license field,
  so I relied on the repo's LICENSE file above. The card asks for a
  citation if you find the work helpful (same URL, read 2026-12-14).
- Freehand: the repo page lists "License: MIT License (MIT)" and the
  README license section says "MIT. See LICENSE"
  (https://github.com/microsoft/FreeHand, read 2026-12-14). The README
  also has a trademarks section saying use of Microsoft trademarks must
  not imply Microsoft sponsorship (same URL, read 2026-12-14). It asks
  users to cite the Freehand paper in research (same URL, read
  2026-12-14). Safety flag, not a license term: the README warns
  "Freehand has no sandbox" and commands run with your permissions
  (same URL, read 2026-12-14). Don't run it unsandboxed on a machine you
  care about.

## Publishing results, plainly

- None of the license texts I opened requires permission, pre-approval,
  or a waiting period to publish evaluation results, and none bars
  publishing unfavorable results. That's a statement about the MIT and
  Apache texts I opened on 2026-12-14, not about benchmark rules, task
  licenses, or dataset terms. Those are NOT OPENED here.
- If you publish code that includes their code, keep their notices. If
  you publish weights or quants, include the Apache license copy and mark
  what you changed. If you only publish your own harness code, prompts,
  and numbers, these licenses don't claim them.
- Citation requests aren't license conditions on the pages I opened, but
  mini-swe-agent, both Qwen cards, and Freehand all ask for citation.
  UNVERIFIED: whether any separate benchmark or leaderboard rule requires
  more. I didn't open those rules.

## Not opened or unverified

- Current main raw README for unsloth/Qwen3.6-35B-A3B-GGUF: NOT OPENED.
  I opened a pinned revision instead, flagged above.
- License fields in the rendered Hugging Face card extracts: not shown in
  the text I got back. I used LICENSE files and raw frontmatter instead.
- Benchmark, dataset, and task licenses for whatever the six coding tasks
  come from: NOT OPENED. They could restrict publishing task text or
  solutions even though these six items don't.
- Whether any item has a separate commercial, hosted-service, or
  acceptable-use policy beyond its license: NOT OPENED. I checked the
  license on each official page, as asked, and nothing else.
