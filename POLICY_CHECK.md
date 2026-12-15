# Policy check

Read date for every page below: 2026-12-14. Quotes are under 15 words each.
This isn't legal advice. I won't call the use allowed or not allowed. The
pages don't name this exact use, so here's what they say and what's unclear.

Use checked: a finite batch notebook starts a llama.cpp server on localhost
inside the notebook, runs your own agent against it for a few hours on six
coding tasks, then shuts down. Nothing below assumes a public tunnel, other
users, or a second account. If any of those change, the reading changes.

## Short version

- Kaggle: the hard words are "server farming", personal non-commercial use,
  and ML data science. A localhost-only, finite, own-use run doesn't look
  like serving other people, but Kaggle doesn't define "server farming" on
  the page I opened, so that part stays ambiguous.
- Colab: the hard words are web service offerings, bypassing the notebook
  UI, and free-tier termination without warning. Localhost-only helps, but
  an agent driving a local server for hours isn't clearly "actively
  programming" in the UI, and Colab says it doesn't publish its limits.
- Oracle Always Free: it's a VM, not a notebook. The pages I opened don't
  state an ML-only, non-commercial, or server-farming limit. They do state
  small shapes, one account per person, and idle reclamation. Oracle's
  Cloud Services Agreement is NOT OPENED, so I can't rule out limits there.

## Kaggle

Terms: https://www.kaggle.com/terms (read 2026-12-14)
Acceptable Use Policy: https://www.kaggle.com/aup (read 2026-12-14)
Community Guidelines: https://www.kaggle.com/community-guidelines-2025-02-24
(read 2026-12-14)
GPU page: https://www.kaggle.com/page/GPU-tips-and-tricks (read 2026-12-14)

- Personal, non-commercial, no third party. Terms say "own internal,
  personal, non-commercial use" and "not on behalf of or for the benefit of
  any third party" (https://www.kaggle.com/terms, read 2026-12-14). How it
  reads: your own evaluation fits the words better than client work, a paid
  product, or serving others. If the six tasks are for an employer, a
  customer, or a commercial launch, that clause is the risk. UNVERIFIED:
  the page doesn't define where publishing results becomes commercial.
- One account, no sharing. Terms say you may not have "more than one active
  Kaggle account" and "You will not share your account or password"
  (https://www.kaggle.com/terms, read 2026-12-14). How it reads: don't use
  extra accounts to get more GPU hours, and don't hand the notebook or the
  server to someone else.
- Acceptable use is incorporated. Terms list use that "Violates the
  Acceptable Use Policy" as a restriction
  (https://www.kaggle.com/terms, read 2026-12-14).
- Resource abuse. The AUP bars use "to abuse resources offered as part of
  the Services", including "server farming", cryptomining, DDOS attacks,
  and "activity unrelated to ML data science"
  (https://www.kaggle.com/aup, read 2026-12-14). How it reads: this is the
  central ambiguity. A finite localhost server that only your agent calls,
  then shuts down, isn't offered to the public. But it is literally a
  server process, and the AUP doesn't define "server farming", doesn't say
  localhost is exempt, and doesn't say how long is too long.
- ML relevance. The AUP phrase is "activity unrelated to ML data science"
  (https://www.kaggle.com/aup, read 2026-12-14). How it reads: evaluating a
  local model with a coding agent is plausibly ML work. Six coding tasks
  could also be read as general software work that happens to use a model.
  The page doesn't settle that line.
- Circumvention and security. The AUP bars use "to disable, interfere with
  or circumvent any aspect of the Services" and letting someone else log in
  as you (https://www.kaggle.com/aup, read 2026-12-14). How it reads: a
  tunnel that exposes the server, or tricks to dodge idle or quota limits,
  would sit badly with this. Plain localhost use doesn't, on these words.
- Other abuse items don't obviously apply. The AUP also lists illegal
  activity, malware, spam, harmful content, and "excessive crawling of the
  content on the Services" (https://www.kaggle.com/aup, read 2026-12-14).
  Nothing in the described use matches those, unless the agent's tasks do.
- Public notebook rules. Guidelines say publicly shared notebooks should be
  useful for competitions, a portfolio, sharing work, a publication, or
  education, and shouldn't "Misrepresent or violate the license" of their
  source (https://www.kaggle.com/community-guidelines-2025-02-24, read
  2026-12-14). They also say "Attaching unused and/or unrelated datasets or
  models" isn't allowed (same URL, read 2026-12-14). How it reads: if you
  publish the notebook, keep it on-topic, attach only what it uses, and
  don't misstate model or code licenses. A private run is less exposed to
  the public-sharing wording, but the guidelines say they apply "whether
  private or public" (same URL, read 2026-12-14).
- Enforcement. Guidelines give bans for users who "abuse kernel resources
  such as free storage" (https://www.kaggle.com/community-guidelines-2025-02-24,
  read 2026-12-14). Terms say a violation is "grounds for termination of
  your right to use" the Services (https://www.kaggle.com/terms, read
  2026-12-14).
- GPU quota as stated on the opened page. It says "up to 30 hours per week
  of GPU" and "individual sessions can run up to 9 hours"
  (https://www.kaggle.com/page/GPU-tips-and-tricks, read 2026-12-14). It
  also says interactive sessions hit the "60 minute idle timeout limit"
  (same URL, read 2026-12-14). It suggests batch use: "Only use a GPU in a
  batch" session, via Save & Run All (same URL, read 2026-12-14). How it
  reads: a few hours fits inside the stated weekly and session numbers,
  if those numbers are still current. UNVERIFIED: that page names a P100,
  so I can't confirm it's current on hardware or session length. Don't
  plan around 9 hours or 30 hours without checking your own account page.
  That account page is NOT OPENED here.

## Colab

FAQ: https://research.google.com/colaboratory/faq.html?hl=en
(read 2026-12-14)
Additional Terms opened: https://research.google.com/colaboratory/tos_v5.html
(read 2026-12-14; the page says last modified May 14, 2024)

- Terms point at the FAQ. The terms say "You agree to those policies and
  usage limitations" for the FAQ's restricted activities and resource
  limits (https://research.google.com/colaboratory/tos_v5.html, read
  2026-12-14). UNVERIFIED: I couldn't open a newer official Colab terms
  page, so I can't confirm this version is current. A newer official
  version is NOT OPENED.
- No sharing or selling access. Terms bar users to "provide direct or
  indirect access to Colab to any third party"
  (https://research.google.com/colaboratory/tos_v5.html, read 2026-12-14).
  How it reads: localhost-only, own-agent use doesn't give access to a
  third party. A public tunnel or shared endpoint would.
- Web service ban on all managed runtimes. The FAQ disallows "other web
  service offerings not related to interactive compute"
  (https://research.google.com/colaboratory/faq.html?hl=en, read
  2026-12-14). How it reads: the qualifier matters. A localhost server
  that's only plumbing for your notebook's own compute is arguably related
  to interactive compute and isn't an offering to anyone. But the FAQ
  doesn't define "offerings", doesn't exempt localhost, and doesn't name
  local model servers. Ambiguous.
- Other all-runtime bans. The FAQ also disallows torrents, "connecting to
  remote proxies", cryptomining, denial-of-service attacks, password
  cracking, deepfakes, "using multiple accounts to work around" limits,
  and containerization to circumvent anti-abuse policies
  (https://research.google.com/colaboratory/faq.html?hl=en, read
  2026-12-14). How it reads: don't use extra accounts for more GPU time,
  and don't wrap the run to dodge detection.
- Extra free-tier bans. Without a positive compute unit balance, the FAQ
  disallows "remote control such as SSH shells", "bypassing the notebook
  UI to interact primarily via a web UI", chess training, and "running
  distributed computing workers"
  (https://research.google.com/colaboratory/faq.html?hl=en, read
  2026-12-14). It says these "may be terminated at any time without
  warning" (same URL, read 2026-12-14). How it reads: this is the biggest
  Colab risk. If the agent mostly talks to a local web server while you
  don't interact with the notebook UI, Colab could read that as bypassing
  the UI, even though the server is on localhost. The FAQ doesn't say how
  it detects this, and says it can't give more specificity.
- Active use priority. The FAQ says Colab "prioritizes users who are
  actively programming in a notebook"
  (https://research.google.com/colaboratory/faq.html?hl=en, read
  2026-12-14). It also says free users get terminations when "using a web
  UI on a Colab managed runtime for content generation" (same URL, read
  2026-12-14). How it reads: a coding-agent evaluation is programming
  adjacent, but it isn't you typing in cells for a few hours.
- Limits aren't promised. The FAQ says "resources are not guaranteed and
  not unlimited" and "Colab does not publish these limits"
  (https://research.google.com/colaboratory/faq.html?hl=en, read
  2026-12-14). It says free "notebooks can run for at most 12 hours",
  depending on availability and usage patterns (same URL, read 2026-12-14).
  It also says runtimes "will time out if you are idle" (same URL, read
  2026-12-14). How it reads: a few hours fits the stated ceiling, but
  there's no promise you'll get a GPU, keep it, or finish.
- Paid balance changes only part of it. The FAQ says you can remove the
  free-tier type restrictions with a paid plan and a positive balance
  (https://research.google.com/colaboratory/faq.html?hl=en, read
  2026-12-14). It doesn't say paid plans remove the all-runtime web
  service ban. Don't read paid as a blanket pass.

## Oracle Cloud Always Free

Free Tier page: https://www.oracle.com/cloud/free/ (read 2026-12-14)
Always Free Resources:
https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm?Highlight=alwa
(read 2026-12-14)

- It's VM compute, not a notebook. The docs say Always Free resources are
  for "creating compute virtual machine (VM) instances" and must be in
  your home region
  (https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm?Highlight=alwa,
  read 2026-12-14). How it reads: running your own server on your own VM
  is the normal shape of this service, unlike a notebook runtime.
- Small shapes. Docs say Ampere A1 gives "1,500 OCPU hours and 9,000 GB
  hours per month", "equivalent to 2 OCPUs and 12 GB of memory" for Always
  Free tenancies (same docs URL, read 2026-12-14). They also say "up to
  two Always Free VM instances" using the AMD Micro shape (same docs URL,
  read 2026-12-14). How it reads: check model size against 12 GB total
  before assuming it fits. The pages I opened don't list a GPU shape.
  UNVERIFIED: whether any Always Free GPU exists elsewhere. I didn't open
  a page that settles it.
- Storage. Docs say the account comes with "200 GB of Always Free block
  volume storage" (same docs URL, read 2026-12-14).
- Idle reclamation. Docs say "Idle Always Free compute instances may be
  reclaimed by Oracle" if, over 7 days, CPU, network, and A1 memory use
  are each under 20 percent (same docs URL, read 2026-12-14). How it
  reads: a busy few-hour run isn't idle, but a VM left sitting after the
  run could be reclaimed. Don't store the only copy of results there.
- One account. The Free Tier page says "One Oracle Cloud Free Trial or
  Always Free account is permitted per person" and creating multiple free
  accounts is prohibited (https://www.oracle.com/cloud/free/, read
  2026-12-14). It also says accounts idle 30 days or more may be treated
  as abandoned (same URL, read 2026-12-14).
- Trial versus Always Free. The page says the trial is "US$300 cloud
  credit" for 30 days, and Always Free services are "available for an
  unlimited period of time" (https://www.oracle.com/cloud/free/, read
  2026-12-14). How it reads: don't confuse trial capacity with what
  stays free after day 30.
- Capacity isn't assured. Docs note an "out of host capacity" error means
  a temporary lack of Always Free shapes in your home region (same docs
  URL, read 2026-12-14).
- NOT OPENED: Oracle's Cloud Services Agreement, acceptable use terms, and
  any egress or abuse terms. The Free Tier page links the agreement and
  says failure to comply may bring suspension or termination
  (https://www.oracle.com/cloud/free/, read 2026-12-14). So I can't say
  Oracle has no server, commercial, or ML limits. I can only say the two
  pages I opened don't state them.

## What would change the reading

- Exposing the server beyond localhost, by tunnel, proxy, or public port.
- Letting anyone else call it, or running it for a client or employer.
- Keeping it up as a standing endpoint instead of a finite batch run.
- Using extra accounts, or tricks to dodge idle, quota, or abuse checks.
- Publishing a Kaggle notebook that isn't on-topic, or attaching models
  and datasets the notebook doesn't use.
- On Colab free tier, letting the agent run for hours with no notebook UI
  interaction. That's the fact pattern the FAQ warns about most directly.

## Not opened or unverified

- Kaggle account quota page: NOT OPENED. Current GPU type and session cap:
  UNVERIFIED, because the opened GPU page names a P100.
- Colab terms newer than the May 14, 2024 version: NOT OPENED. Whether
  that version is current: UNVERIFIED.
- Oracle Cloud Services Agreement and acceptable use terms: NOT OPENED.
- Any provider's private abuse-detection rules: NOT OPENED, and Colab's
  FAQ says it won't specify them
  (https://research.google.com/colaboratory/faq.html?hl=en, read
  2026-12-14).
