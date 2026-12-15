# Freehand paper extract

Date accessed for every opened page below: Dec 14, 2026. I opened the arXiv abstract page, the arXiv HTML full text for version 1, the project page, the GitHub repository page, and three repo docs files. I didn't open the PDF, and I didn't open an HTML full text for version 2, so anything that only changed in version 2's body is NOT OPENED here. Where version 1 and the current pages disagree, I say so instead of smoothing it over.

## What I opened, and what I didn't

Opened:

- arXiv abstract page for 2612.02442, which says version 1 was submitted Dec 1, 2026 and version 2 was last revised Dec 9, 2026 [1].
- arXiv HTML full text, version 1 [2]. This is the source for most numbers below, and it's the version that says 49 percent.
- Project page at microsoft.github.io/FreeHand [3]. This says 45 percent.
- GitHub repo page for microsoft/FreeHand, including its README text [4]. This also says 45 percent, and its results table has different per task costs from version 1's table.
- Repo docs: `docs/usage.md`, `docs/benchmarks.md`, and `src/freehand/prompt.md` [5][6][7].

NOT OPENED: the version 2 PDF, any version 2 HTML full text, the repo source code beyond `prompt.md`, and the appendices beyond what the version 1 HTML rendered. One specific gap matters: in the version 1 HTML I opened, Appendix B has a heading for the verbatim system prompt and then jumps straight to the tool schema, so the prompt text itself didn't render in that extraction [2]. I got the prompt wording from the repo's `src/freehand/prompt.md` instead [7], and I label it that way below. I can't confirm from opened pages that the repo file is character for character what version 1 or version 2 printed, so that equivalence is UNVERIFIED.

## The model facing runtime description

The paper describes it as a prompt of about 200 words that describes how the runtime works and prescribes no workflow [2]. The project page says the same thing in shorter form: it describes only how the runtime works, with no workflows, behavioral rules, or runtime reminders [3]. The repo usage doc says the system prompt is `src/freehand/prompt.md` and that it's seven lines [5]. I opened that file [7]. Here's what it says, paraphrased, with short exact fragments.

- Opening identity and loop. It tells the model it's a coding agent inside a minimal framework, and that the loop sends the conversation, executes the tools it calls, and appends the results [7]. Exact fragment: "Nothing else is decided for you" [7].
- Ownership sentence. It says how the model approaches the task and uses its context are its own to manage, that completion isn't restricted, and that the goal is to finish as efficiently and accurately as it can with its best effort [7]. The paper quotes a version of that ownership idea in its design section [2], but the repo file is the wording I actually read in full.
- Tool line. It names one tool, bash, on its own line [7]. Exact fragment: "Tool: bash" [7].
- Editable context paragraph. It says the editable context lives at a `{transcript_path}` placeholder, that the framework writes it after every turn, and that the model can edit it to remove, shorten, or reorganize anything, with the edited version being what gets sent next [7]. It adds a nudge that good context management should cut overhead and remove irrelevant information, and it explains viewing an image by adding an `{image_part}` block to the transcript so the model sees it on the next turn [7].
- Meter and ending paragraph. It says the framework appends one line after each turn with the turn number, current context size, tokens and cost so far, and elapsed time, and that replying without a tool call ends the task, so the final reply should say what was produced and where [7].

Two placeholders, `{transcript_path}` and `{image_part}`, are literal in the repo file [7]. The paper's Appendix B says `{transcript_path}` resolves to the session transcript, defaulting to `/freehand/transcript.json`, and `{image_part}` names the provider's native image block [2]. It also says interactive web and desktop sessions append a short Markdown display note that's omitted in headless runs [2]. I didn't open that note's text, so its wording is NOT OPENED.

What isn't in the prompt is the point the authors keep making. There's no workflow checklist, no file editing rules, no reminder schedule, and no instruction about when to prune [2][3][7]. The usage doc adds a caveat for the shipped product, though: a real session's first message also carries environment details, any `AGENTS.md` files, and one line per skill [5]. So the seven line prompt isn't the whole first message in normal product use. The paper says the benchmark runs used the identical prompt and interface across models and benchmarks [2], but I didn't open anything that proves benchmark sessions excluded those product extras, so don't assume the product first message equals the benchmark first message.

## The resource meter after each turn

The paper's Appendix B gives the footer format with placeholders. Paraphrased field by field, it reads: a harness tag, then turn index, then context size in tokens, then total input tokens with the cached share in parentheses, then output tokens, then cost in dollars, then elapsed minutes [2]. The design section describes the same fields in prose: turn index, active context size, cumulative tokens and cost, and elapsed time [2]. The README says the meter shows context size, tokens with the cached share, cost, and elapsed time after every turn [4].

Details worth copying if you're building your own:

- It's one line, appended with the current turn's tool output, and the updated context goes out on the following turn [2]. The appendix describes a specific sequence: serialize after turn t, check for edits after turn t plus 1's bash calls, then dispatch on turn t plus 2 [2]. I haven't run it, so I'm reporting the paper's protocol, not observed behavior.
- Cost in the benchmark adapter uses flat prices. The repo benchmarks doc says the Harbor adapter fixes flat prices for the status line cost at 10, 1, and 50 dollars per million input, cached input, and output tokens, whatever the built in price table says [6]. The paper's accounting appendix gives list prices per model family for the evaluation cost figures [2]. Those are two different things: the meter the model sees during a benchmark run, and the accounting used in the tables. Don't mix them up.
- The benchmarks doc also says a benchmark session has no context window recorded, so the status line shows context size without a window denominator [6]. That implies the product version can show a denominator, but I didn't open code or docs that show that format, so the product meter format is NOT OPENED beyond the paper's version.

## How the model sets timeouts and detaches jobs

Timeouts are explicit. The single tool is `bash(command, timeout_s?)`, where the timeout argument is optional [2]. Appendix B says commands run through `bash -lc` in the task working directory, combined stdout and stderr come back with the exit code, the default timeout is 120 seconds from `config.json` when the model omits it, and the model may specify anything from 1 to 86,400 seconds [2]. Replying without invoking bash ends the loop and hands control to the verifier [2].

Detached jobs are thinner in what I opened. The README's comparison table says the model sets each command's timeout and can run jobs detached, where a typical harness has fixed timeouts and poll intervals [4]. The paper's case study says a fixed 30 second limit in mini-swe-agent forced backgrounding and repetitive log polling on one Terminal-Bench 4 task, while Freehand waited up to 24 minutes in a single call [2]. But neither opened page gives a detach mechanism, a job handle format, or a rule for how a detached job's output comes back. So the honest extract is: detachment is claimed as a capability, presumably through ordinary shell backgrounding since bash is the only tool, but the mechanism is NOT OPENED in the pages I read. Don't design against a detach API from this file, because I didn't see one.

The contrast case is useful for your own harness. The paper says mini-swe-agent's hardcoded 30 second timeout interrupted 60 percent of Terminal-Bench 4 tasks, 38 of 63, in their setup [2]. That's their characterization of their mini-swe-agent configuration, pinned at version 2.4.6 in their table [2]. It isn't a claim that every mini-swe-agent config has a 30 second timeout, and the companion howto file shows example configs with different values.

## How context pruning works

There's no threshold compactor in the core design. The active conversation history is a mutable JSON file, `transcript.json`, inside the environment, and the model inspects, prunes, condenses, or reorganizes it directly through bash [2]. The project page says the history is a file the model can edit, so it prunes stale output when it chooses, with no fixed threshold compaction [3].

The protocol from Appendix B [2]:

1. After a turn, Freehand serializes the active message array in the provider's native API schema to `transcript.json` in the session directory, named by `$FREEHAND_SESSION` and defaulting to `/freehand`.
2. After the next turn's bash calls execute, it checks whether the file changed.
3. If it changed, it adopts the edited array, automatically reverting with error feedback if the edit is malformed or rejected by the API.
4. It appends the current turn's tool output and the status footer, then dispatches the updated context on the turn after that.

Because the file uses the provider's native message format, the model can also base64 encode a screenshot and insert it as a native image block to view it next turn, then prune it later [2]. Unedited prefixes keep provider prompt cache hits, while editing trades a partial cache rebuild against lower context volume on later turns [2].

The shipped product adds two things the paper's core design doesn't emphasize. The README says automatic compaction is available as an option and off by default, configurable in settings or `config.json`, and that while it's off a last resort fallback summarizes only when the context would no longer fit the model's window [4]. I didn't open `docs/config.md`, so the exact config keys for that are NOT OPENED. If you're copying the design, decide explicitly whether you want that fallback, because it changes the purity of the claim.

Behavior the paper reports, which you shouldn't treat as guaranteed: on short AutomationBench workflows the model left history untouched on 99.8 percent of tasks, while on long Terminal-Bench Science runs context editing cut cumulative input a lot [2]. Context editing share rose with task horizon in their logs [2]. Those are the authors' measurements on frontier models. They don't tell you what a mid tier local model will do with an editable transcript, and the paper's own lower tier results suggest you shouldn't assume it'll manage it well.

## Benchmark settings and run counts behind the Terminal-Bench numbers

From the version 1 full text [2], unless I say otherwise:

- Terminal-Bench 4: 63 systems and security tasks, 5 rounds. Terminal-Bench Science: 70 scientific computing tasks, 3 rounds. The other suites were Agents' Last Exam with 105 tasks and 3 rounds, OSWorld 2.1 with 108 tasks and 3 rounds, and AutomationBench with 600 tasks and 2 rounds.
- Models: GPT-6-astra and Claude Opus 5.5 across all five benchmarks, plus Gemini 4 Carbon on Terminal-Bench 4 only, for 11 model and benchmark settings. All ran at high reasoning effort.
- Comparisons: each model's first party harness, plus OpenCode, Pi, and DeepSeek Harness across the 10 GPT-6-astra and Claude Opus 5.5 settings, and mini-swe-agent version 2.4.6 on Terminal-Bench 4. The paper says harnesses were pinned to their latest default versions at evaluation time, run in identical containers with official verifiers, and that Freehand used the identical prompt and interface everywhere.
- Total rounds: 191 evaluation rounds, described as 2 to 5 independent rounds per benchmark depending on task count. Appendix D splits that into 175 main table rounds plus 16 controlled ablation rounds. Lower tier Terminal-Bench 4 rounds are reported separately in Appendix E as 30 rounds outside the 191.
- Appendix C pins versions per benchmark. For Terminal-Bench 4 it lists Codex 0.156.1, Claude Code 2.1.299, Gemini CLI 0.66.0, OpenCode 1.19.0, Pi 0.87.1, DeepSeek Harness 0.2.2rc2, and mini-swe-agent 2.4.6. Versions differ on other benchmarks, so don't quote the Terminal-Bench 4 pins as global.
- Cost is per task at unified list prices, and time is normalized net runtime, not raw wall clock. The paper says net time excludes upstream 429 and 5xx backoff and is normalized across host hardware, concurrency, and API speed drift. So the time column isn't comparable to a stopwatch on your machine.
- Terminal-Bench 4 headline rows in version 1: Freehand scored 57.1 percent at 3.12 dollars per task with GPT-6-astra against Codex at 54.6 percent and 5.88 dollars, 61.9 percent at 3.38 dollars with Claude Opus 5.5 against Claude Code at 54.9 percent and 4.91 dollars, and 57.1 percent at 8.76 dollars with Gemini 4 Carbon against Gemini CLI at 49.5 percent and 13.72 dollars. Mini-swe-agent on Terminal-Bench 4 with GPT-6-astra scored 53.7 percent at 4.21 dollars.
- Per round spread matters. Appendix D gives Freehand on Terminal-Bench 4 as 57.1 plus or minus 3.0 with GPT-6-astra and 61.9 plus or minus 1.6 with Claude Opus 5.5, and mini-swe-agent as 53.7 plus or minus 5.5. With 63 tasks, one task is about 1.6 points in a single round. That last conversion is my arithmetic, not a paper claim.

Flag: the current README table doesn't match version 1's table. For Terminal-Bench 4 it lists Freehand at 3.34 dollars with GPT-6-astra against Codex at 6.13 dollars, and several other rows differ too [4]. Scores in the README rows I compared match version 1, but costs moved. Since I didn't open version 2's body, I can't tell you which table version 2 prints. Quote costs with a version label or don't quote them.

## Why mid tier models do worse, in the authors' account

The stated reason is the crutch to cage flip. Presets encode lessons for models that couldn't yet plan over long horizons, build their own tools, or keep context in order, so for weaker models the presets prevent more errors than they cause. As models get better at using in task evidence, the same fixed workflow, tool set, or compaction rule starts overriding better decisions while still charging token and turn overhead [2]. The abstract compresses it to presets being a crutch for weaker models and a cage for frontier models [1][2].

The evidence they offer is one benchmark. On Terminal-Bench 4, 5 rounds each, first party harnesses led Freehand by 5.7 points on GPT-6 Sol, 6.7 points on Claude Sonnet 5.5, and 5.1 points on DeepSeek V4.1 Flash, while Freehand led on the three frontier models [2]. The project page reports the same pattern as ranges [3]. The usage doc turns it into product advice: use a frontier model, because with those lower tier models the paper found each model's first party harness scoring higher [5].

What the authors don't give you, in what I opened, is a mechanism level breakdown for the lower tier failure. There's no table in the opened text showing whether weaker models failed at timeout choices, transcript editing, tool building, or plain task ability. So if you're deciding what scaffolding a mid tier model still needs, this paper tells you the sign of the effect on one benchmark. It doesn't tell you which preset to keep. Anyone who claims otherwise is going past the opened evidence.

## Reconciling 49 percent versus 45 percent

Both numbers are mean per task cost reductions against first party harnesses across the same 11 settings. They come from different versions with different cost tables. It isn't two denominators.

Evidence:

- Version 1, submitted Dec 1, 2026, says 49 percent lower cost in its abstract [2], and its results section gives the means behind it: 3.73 dollars versus 7.34 dollars per task, with per setting reductions from 30 to 74 percent [2]. My arithmetic on those means gives a 49.2 percent reduction, which rounds to their 49. The 11 setting reading also fits their other mean: averaged over only the 10 GPT-6-astra and Claude Opus 5.5 settings, they report 3.23 versus 6.70 dollars [2], and folding in the Gemini Terminal-Bench 4 row from their table brings the means to the 3.73 and 7.34 they print. That fold in is my calculation from their opened numbers, not a sentence in the paper.
- Version 2, revised Dec 9, 2026, says 45 percent lower cost in the abstract on the arXiv page [1]. The project page says 45 percent and frames it as versus first party, on average [3]. The README says Freehand scored 5.1 points higher at 45 percent lower cost against the first party harnesses across the 11 settings [4].
- The README's current results table has higher Freehand costs on several rows than version 1's table, for example Terminal-Bench 4 with GPT-6-astra at 3.34 dollars instead of 3.12, and Terminal-Bench Science with GPT-6-astra at 8.54 instead of 7.71 [2][4]. My arithmetic on the README's 11 Freehand rows and 11 first party rows gives means of about 3.89 and 7.14 dollars, a 45.4 percent reduction, which rounds to their 45. So the current table and the current headline agree with each other.

So the reconciliation is versioning, not denominator shopping. Version 1's table supports 49 percent. The current table supports 45 percent. What I can't tell you is why the costs changed between versions, because I didn't open version 2's body or any changelog explaining the revision. That reason is NOT OPENED. If you cite the claim, cite it as 45 percent from the current pages, or 49 percent from version 1, and don't mix a version 1 cost table with the 45 percent headline.

One more denominator trap to avoid. The 5.1 point average lead is also across the 11 settings against first party harnesses [1][2][3][4]. It isn't a Terminal-Bench only number, and it isn't against the best baseline in each setting. On Terminal-Bench 4 alone, the leads over first party harnesses in version 1 are 2.5, 7.0, and 7.6 points for the three frontier models [2].

## Flags

- Version skew is the biggest risk in this extract. Abstract, project page, and README reflect the revised numbers. The full text I opened is version 1. Body details such as the meter format, timeout range, and pruning protocol come from version 1 and the current repo docs, and I didn't verify each one against version 2.
- The verbatim prompt didn't render in the version 1 HTML extraction, so prompt wording here comes from the repo file [7], with equivalence to the paper's printed prompt UNVERIFIED.
- Detached job mechanics are NOT OPENED. Only the capability claim is in the opened README table [4].
- Lower tier evidence is Terminal-Bench 4 only, three models, 5 rounds each [2]. It doesn't support claims about other benchmarks or about which specific preset weaker models need.
- All benchmark numbers are author reported. I didn't open any independent replication, and the paper itself notes harnesses were pinned to latest defaults at evaluation time [2], so baseline versions will drift.
- The product isn't identical to the benchmark harness as far as opened docs show. Product sessions add environment and instruction file content to the first message [5], and optional auto compaction exists in the product [4]. Benchmark sessions fix flat meter prices and omit the context window denominator [6].

## Sources opened

All accessed Dec 14, 2026.

1. arXiv abstract page, version 2. https://arxiv.org/abs/2612.02442
2. arXiv HTML full text, version 1. https://arxiv.org/html/2612.02442v1
3. Project page. https://microsoft.github.io/FreeHand/
4. GitHub repo page and README. https://github.com/microsoft/FreeHand
5. Repo usage doc. https://github.com/microsoft/FreeHand/blob/main/docs/usage.md
6. Repo benchmarks doc. https://github.com/microsoft/FreeHand/blob/main/docs/benchmarks.md
7. Repo system prompt file. https://github.com/microsoft/FreeHand/blob/main/src/freehand/prompt.md

NOT OPENED: version 2 PDF, version 2 HTML full text, `docs/config.md`, repo runtime source code, and any independent replication.
