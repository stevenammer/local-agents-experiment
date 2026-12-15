# Kaggle quota plan: documented limits and how to spend them

Access date for every source below: Dec 14, 2026. I only treat a number as documented if it's in a source marked OPENED. Anything else is UNVERIFIED and the plan doesn't depend on it.

## Sources

- OPENED: Kaggle efficient GPU usage doc, https://www.kaggle.com/docs/efficient-gpu-usage (accessed Dec 14, 2026).
- OPENED: Kaggle GPU tips page, https://www.kaggle.com/page/GPU-tips-and-tricks (accessed Dec 14, 2026).
- OPENED: Kaggle notebooks doc, https://www.kaggle.com/docs/notebooks (accessed Dec 14, 2026).
- NOT OPENED: third party Kaggle GPU guide, https://fastero.com/blog/kaggle-gpu (not opened Dec 14, 2026). I saw it in search results only, so I don't use its numbers.

## What's documented

Weekly GPU hours:

- The efficient GPU usage doc says the quota "resets weekly and is 30 hours or sometimes higher depending on demand and resources." So plan against 30 hours a week and treat anything above that as windfall, not as budget.
- The GPU tips page says "up to 30 hours per week of GPU." It doesn't mention the sometimes higher part.
- Neither opened Kaggle page states the reset day or time. UNVERIFIED: any specific reset day you may have heard. Check the account's own quota view instead of a calendar.
- The notebooks doc describes an experimental, limited time promotion where linking Colab Pro adds 15 GPU hours a week and Colab Pro+ adds 30, without consuming Colab compute units. That's paid, so it isn't part of a free account plan. I'm noting it only so it isn't mistaken for free quota.

Concurrent GPU sessions:

- Both the efficient GPU usage doc and the tips page say the same notebook can have multiple concurrent batch sessions if you press commit again before the first finishes, and they advise cancelling the older one. So concurrency exists in that narrow sense.
- No opened Kaggle page states a numeric cap on concurrent GPU sessions for a free account. UNVERIFIED: any specific cap, including any number from community reports I didn't open.
- No opened page states whether two concurrent sessions each draw quota at the full rate. UNVERIFIED. The safe assumption for planning is that they do, until a quota reading before and after a timed pair of runs proves otherwise.
- No opened page states how a T4 x2 session is charged, one quota hour per session hour or two. UNVERIFIED, and it's the single most important number to confirm, because it halves or doubles the real week.

Session length, with a disagreement to flag:

- The notebooks doc says 12 hours execution time for CPU and GPU notebook sessions and 9 hours for TPU, and that Save and Run All must finish inside 12 hours.
- The tips page says individual sessions can run up to 9 hours. That conflicts with the notebooks doc for GPU sessions. UNVERIFIED which governs a batch kernel today, so keep batches well inside 9 hours and the disagreement stops mattering.
- Idle timeout also disagrees. The notebooks doc says an interactive session ends after 20 idle minutes. The other two pages say interactive sessions stay active until a 60 minute idle timeout. UNVERIFIED which is current. Either way, an open interactive GPU session burns quota, so don't leave one open.

Hardware and disk, as documented:

- The notebooks doc lists a T4 x2 shape with 2 Nvidia Tesla T4 GPUs, 4 CPU cores, and 29 GB of RAM, and it still lists a P100 shape. The other two pages still talk about P100 GPUs. So the opened Kaggle pages don't settle which card a free account actually gets today. UNVERIFIED from Kaggle's own text here.
- The notebooks doc says 20 GB of auto saved disk in /kaggle/working, with scratch space outside it not saved past the session.
- Monitoring: the efficient GPU usage doc says you can monitor GPU usage in the notebook editor settings, at the top of kaggle.com/notebooks, on your profile page, and in the session management window. The account's own remaining hours beat every number in this file.
- Both usage pages suggest the Kaggle API to push a new version without opening an interactive session. That fits a batch workflow and avoids idle burn.

## Spending plan across batches

Assumptions, each UNVERIFIED until measured on the account:

- The week gives 30 quota hours. That's the documented floor for planning.
- One session hour costs one quota hour. If T4 x2 actually costs two, the week is 15 session hours and every batch count below halves. Confirm this first, from the quota view, after one timed batch.
- Per batch overhead, meaning build, download, queue, and startup, isn't in any opened source, so I won't put a number on it. Measure it on the first batch and write it into the receipt.

The plan:

1. Confirm the charge rate before planning anything else. Record the quota reading, run one timed batch, record it again. That one measurement settles the one hour or two question and the real overhead at the same time.
2. Reserve first. Hold 6 of the 30 hours as a repair reserve for diagnosed reruns, leaving 24 for planned batches. If the reserve is untouched late in the quota week, spend it then, since unspent hours don't roll over in anything I opened. The reset timing is UNVERIFIED, so judge "late" from the quota view, not the calendar.
3. Size batches by measured task time, not by hope. After the first batch you know overhead and minutes per task. A batch should be capped so it stops cleanly with partial receipts saved well before the 9 hour session figure, instead of dying at a cap with nothing saved.
4. As a starting shape only, four planned batches of up to 4 hours is 16 hours, plus the 6 hour reserve is 22, leaving 8 hours of slack inside the 30. Spend slack on one more batch if earlier batches finished cleanly, or on longer per task caps if timeouts are the actual failure. Don't spend it on more tasks per batch until per task time is measured.
5. Run one batch at a time until concurrency is tested. Then test it once, cheaply: start a short second batch while a planned batch runs, and read the quota before and after. If both run, concurrency buys wall clock speed, not more hours, so it's worth it only when queue time or a deadline binds. If the second queues or gets cancelled, you've learned the cap for the price of a short run.
6. Never leave an interactive GPU session open. Push kernels through the API, keep the GPU off while editing, and cancel superseded batch sessions, per the opened pages.
7. Log quota like a receipt. Before and after every batch, record the quota reading, session wall time, tasks attempted, and tasks that produced a patch. After three batches, rewrite this plan with measured numbers.

Flags:

- The 9 hour versus 12 hour session disagreement and the 20 versus 60 minute idle disagreement are both inside Kaggle's own opened pages. Don't quote either pair as settled.
- The reset day, the concurrency cap, and the T4 x2 charge rate aren't in the opened sources. Anyone stating them confidently is using a source this file didn't open.
