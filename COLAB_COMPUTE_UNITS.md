# Colab compute units: what's documented on official Colab pages

Access date: Dec 14, 2026. Verified claims below come only from official Colab pages I opened. Anything from third party pages is marked NOT OPENED and UNVERIFIED, and I don't repeat its numbers as fact.

## Sources

- OPENED: official Colab FAQ, https://research.google.com/colaboratory/faq.html?hl=en (accessed Dec 14, 2026).
- OPENED: official Colab paid services pricing page, http://colab.research.google.com/signup?utm_source=faq&utm_medium=link&utm_campaign=what_are_usage_limits (accessed Dec 14, 2026). The fetched text showed only a sign in link, so it gave me no price, no units per month, and no expiry. Those are UNVERIFIED here.
- NOT OPENED: third party Colab compute unit guide, https://fastero.com/blog/colab-compute-units (not opened Dec 14, 2026). I saw it in search results only, so I don't use its burn rates.

## T4 compute unit burn rate

- UNVERIFIED: the official FAQ I opened doesn't document a T4 units per hour rate, or any per GPU rate. It says overall usage limits, idle timeout periods, maximum VM lifetime, and GPU types vary over time, and that Colab doesn't publish these limits in part because they can vary. So a fixed documented T4 burn rate doesn't exist in the official text I read, and I won't give one.
- Don't plan a batch from a remembered or third party rate. Measure your own balance before and after a timed run, and record the runtime type, the date, and the balance change. That's your rate for that day, not a promise.

## How to see the balance

- UNVERIFIED from the official FAQ text I opened: it talks about a positive compute unit balance and an exhausted balance, but it doesn't give the click path to view the balance in the text I read. I won't invent a menu path here.
- What is verified is that the balance matters. The FAQ says you can remove the free tier restrictions by purchasing a paid plan and maintaining a positive compute unit balance, and that high memory machines are subject to availability and your compute unit balance.

## What happens at zero

- Verified in the FAQ: paid users whose compute unit balance is exhausted revert to the free of charge tier policies and restrictions until the balance is increased.
- Verified in the FAQ: you can expect backend termination if you exhaust your available compute units on a Pro, Pro+, or Pay As You Go plan. So a running paid session isn't safe just because it started with units.
- Verified in the FAQ: some activities are disallowed on runtimes running free of charge without a positive balance and may be terminated at any time without warning, including remote control such as SSH shells and bypassing the notebook UI to interact primarily via a web UI. That means dropping to zero can change what the runtime is allowed to do, not just how long it runs.

## Session length limits

- Verified in the FAQ: Colab prioritizes interactive compute and runtimes time out if you're idle. The FAQ doesn't state the idle period in the text I read, so any specific idle number is UNVERIFIED here.
- Verified in the FAQ: in the free of charge version, notebooks can run for at most 12 hours depending on availability and usage patterns. In general, notebooks can run for at most 12 hours depending on availability and usage patterns.
- Verified in the FAQ: Colab Pro, Pro+, and Pay As You Go offer increased compute availability based on your compute unit balance, and Pro+ supports continuous code execution for up to 24 hours if you have sufficient compute units, with idle timeouts only if code execution terminates.
- UNVERIFIED: a guaranteed session length for Pro on a T4. The FAQ says resources aren't guaranteed and not unlimited, and it doesn't promise a Pro session length.

## Practical read

- Don't assume a long batch will finish just because the plan is paid. Save receipts and patches as you go, keep each task resumable, and check the balance before you start a run you can't afford to lose.
- The two numbers people most want, the T4 burn rate and the balance click path, aren't in the official text I opened. Measure the first on your own account and find the second in the product, then write both into the run receipt with the date.
