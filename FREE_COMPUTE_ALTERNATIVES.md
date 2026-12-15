# Free compute alternatives

Checked Dec 14, 2026. Official pages only. I didn't sign up for anything, and I didn't create any accounts.

How to read this: a fact is only stated as a fact if it's on an opened official page below. If a number isn't on an opened official page, I write "not verified" instead of guessing. Anything about llama.cpp is labeled as inference unless the page states it, and none of the opened pages state llama.cpp support by name.

## Sources

OPENED:

- Hugging Face Jobs pricing and billing, https://huggingface.co/docs/hub/jobs-pricing - OPENED
- Hugging Face Jobs configuration, https://huggingface.co/docs/hub/jobs-configuration - OPENED
- Hugging Face Spaces overview, https://huggingface.co/docs/hub/spaces-overview - OPENED
- Hugging Face Spaces ZeroGPU, https://huggingface.co/docs/hub/spaces-zerogpu - OPENED
- Hugging Face Spaces as API endpoints, https://huggingface.co/docs/hub/spaces-api-endpoints - OPENED
- Lightning AI pricing, https://lightning.ai/pricing - OPENED
- Modal pricing, https://modal.com/pricing - OPENED
- Modal Functions docs, https://modal.com/docs/guide/functions - OPENED

NOT OPENED (search-result-only, so I didn't use them for any number or claim below):

- Third-party write-ups of Hugging Face, Lightning AI, and Modal pricing and quotas that turned up in search results - NOT OPENED
- Hugging Face blog posts about ZeroGPU that turned up in search results - NOT OPENED

I didn't add any lane beyond Hugging Face, Lightning AI, and Modal, because I didn't open an official page for any other lane.

## Comparison table

| Lane | Free tier as stated on the opened page | Batch or remote access as stated | Session length as stated | Prebuilt llama.cpp |
| --- | --- | --- | --- | --- |
| Modal Starter | $0 plus compute per month, with $30 per month in free credits for compute | Python Functions called remotely, with spawn and map patterns for batch fan-out | Timeout is 5 minutes by default and can be extended up to 24 hours | Inference: plausible, not stated |
| Lightning AI Free | $0, 1 free CPU Studio, no credit card; free credit amount not verified | Studio with terminal, SSH, sudo, local IDE connection, and background execution listed | Free CPU Studio requires restart every 4 hours; A100, H100, and H200 sessions are limited to 4 hours on Free | Inference: plausible, not stated |
| Hugging Face Jobs | No free tier stated; Jobs need a positive credit balance, and monthly PRO, Team, or Enterprise credits count toward it | Docker image plus command, CLI or Python, optional SSH and exposed ports | Default timeout is 30 minutes; you can set a custom timeout; maximum not verified | Inference: plausible, not stated |
| Hugging Face ZeroGPU | Free accounts can host up to 2 ZeroGPU Spaces if in good standing; free account daily GPU quota is 5 minutes | Gradio Space only, GPU borrowed inside a decorated function, callable as an API endpoint | Default GPU runtime is 60 seconds per call; custom duration can be set; maximum duration not verified | Inference: awkward and unproven, not stated |
| Hugging Face Spaces on CPU Basic | CPU Basic hardware is listed as FREE, but creating a Gradio or Docker Space requires a paid plan; Static Spaces are free for everyone | Hosted demo app, Gradio Spaces are callable as API endpoints; it isn't presented as a batch job lane | Free hardware Spaces go to sleep after a period unused; exact sleep period not verified on the opened overview page | Inference: possible in a Docker Space, not stated, and it still needs a paid plan to create |

## Per-lane notes

### Modal

What's stated: Starter is "$0 + compute / month" with "$30 / month free credits", 3 workspace seats, "250 containers + 10 GPU concurrency", and 1 TiB per month of free network egress. Included usage applies to compute, meaning Functions and Sandboxes billed by the second for CPU, memory, and GPU time, and Volumes include up to 1 TiB free. It doesn't apply to Model APIs, which are billed per token from the first request. The opened pricing page doesn't give me a clean per-GPU hourly table in the text I could read, so Modal GPU prices are not verified here and I won't quote them.

Batch and remote access: Functions execute Python code on serverless compute, can be called from a local script or deployed and invoked on demand, and the docs point batch workloads at the durable spawn method and at map and spawn_map for fan-out. You can define arbitrary container environments with an Image, including binary dependencies, and if a Function has a GPU, CUDA drivers are automatically included. Larger datasets such as model weights can be mounted with a Volume or CloudBucketMount. I didn't see SSH into a running Function stated on the opened pages, so SSH access is not verified.

Session length: timeouts are short by default at 5 minutes, but they can be extended up to 24 hours for long-running processes like model training. Containers can also be preempted, and Modal automatically retries inputs a failed container was running, so your code should be idempotent.

llama.cpp: inference, not stated. A prebuilt llama.cpp binary looks plausible because you control the container image, you can include binary dependencies, and GPU Functions get CUDA drivers. You'd still need a Python Function wrapper that shells out to the binary, and you'd need the binary build to match the container architecture and CUDA setup. None of that is promised on the opened pages.

### Lightning AI

What's stated: Free is $0, built for students and hobbyists, with up to 2 seats, up to 2 concurrent GPUs, 50GB of persistent storage, pay as you go, 32 core CPUs, single GPUs, "1 free Studio with 4 hour restarts", and up to 80% off on interruptible machines. The page also says "Run 1 Studio free 24/7" with no credit card, and the footnote says free Studios run 24/7 but require restart every 4 hours. Free storage is listed as 10 GB in the comparison table. GPU prices listed on the opened page include T4 16 GB at $0.55 per hour, L4 24 GB at $0.79 per hour, A100 40 GB at $2.19 per hour, and H100 80 GB at $5.45 per hour, billed by the second. The comparison table's free credits row isn't readable enough in the extracted text to assign an amount to the Free plan with confidence, so any free credit amount on Free is not verified here. Don't plan around a credit grant until you've seen it in your own account.

Batch and remote access: the comparison table lists code from the browser, connecting a local IDE, notebooks in the browser, sudo access, terminal access, connecting via SSH, and a background execution limit of Unlimited. That's the closest thing here to a normal remote Linux box. It isn't a fire-and-forget batch API in the way Modal Functions or Hugging Face Jobs are, so you'd be driving a Studio, even if you drive it over SSH.

Session length: the free active CPU Studio session limit is 4 hours on Free. The A100, H100, and H200 session limit is 4 hours on Free, while the T4, L4, and L40S session limit row says Unlimited. The exact CPU and RAM of the free Studio itself are not verified on the opened page, beyond the plan-level ceilings above.

llama.cpp: inference, not stated. A prebuilt llama.cpp binary looks plausible in a Studio because you've got a terminal, SSH, sudo, and persistent storage, so you can drop in a binary and a model file and run it. On the free CPU Studio you'd be CPU-only and you'd hit the 4 hour restart. On a paid GPU Studio you'd need the binary build to match the GPU and CUDA setup. The opened page doesn't promise any of that.

### Hugging Face Jobs

What's stated: Jobs let you define a command, a Docker image, and a hardware flavor. "Jobs are available to any user or organization with a positive credit balance", and the monthly compute credits included with a PRO, Team, or Enterprise subscription count toward that balance. The amount of those monthly credits isn't on the opened pricing page, so it's not verified here. Billing is by the minute while the Job is Starting or Running. CPU Basic is $0.01 per hour, CPU Upgrade is $0.03 per hour, Nvidia T4 small is $0.40 per hour, 1x Nvidia L4 is $0.80 per hour, and Nvidia A10G small is $1.00 per hour. Exposing ports costs $0.01 per hour per Job on top of hardware.

Batch and remote access: this is a real batch lane. You run a Docker image and command with the hf jobs CLI or the Python run_job call, you can mount model repos, dataset repos, storage buckets, or local directories as volumes, and storage buckets are read-write by default for outputs and checkpoints. You can expose container ports through a proxy, with an HF token required unless you explicitly make a port public. You can also enable SSH at job creation with --ssh and connect with hf jobs ssh, using SSH public keys registered on your account, and only users with write access to the Job's namespace are allowed in.

Session length: the default timeout is 30 minutes, after which the Job automatically stops. You can set a custom timeout in seconds or with units such as 30m, 2h, or 1d in the examples. The maximum allowed timeout isn't stated on the opened pages, so it's not verified. Retries are available with an attempts setting, and a retry runs the command again from the start under the same Job ID.

llama.cpp: inference, not stated. This is the cleanest fit of the five if you're paying, because you choose the Docker image and the command, so a prebuilt llama.cpp binary in your own image is just a command to run, and SSH plus exposed ports make debugging and serving straightforward. The opened pages don't state llama.cpp support, binary compatibility, or driver details for a specific prebuilt build, so you'd still need to test your exact binary on the flavor you pick.

### Hugging Face ZeroGPU

What's stated: ZeroGPU dynamically allocates and releases NVIDIA RTX Pro 6000 Blackwell GPUs for Spaces. The large size is half a card with 48GB of VRAM at 1x quota cost, and xlarge is a full card with 96GB at 2x quota cost. Free personal accounts in good standing, meaning a verified email and an account older than 30 days, can host up to 2 ZeroGPU Spaces for free. PRO accounts can host up to 10. Daily GPU quota is 2 minutes for unauthenticated use, 5 minutes for a free account, 40 minutes for PRO and Team members, and 60 minutes for Enterprise members. Quota resets exactly 24 hours after your first GPU usage. PRO, Team, and Enterprise users can go beyond quota with prepaid credits at $1 per 10 minutes of GPU time. Free accounts can't buy their way past the 5 minutes on anything stated on the opened pages.

Batch and remote access: ZeroGPU Spaces are exclusively compatible with the Gradio SDK, with Gradio 4+ and PyTorch versions from 2.8.0 to latest listed as supported. You import the spaces module and decorate GPU functions with @spaces.GPU, and the Space requests a GPU when the function is called and releases it on completion. Gradio Spaces are callable as API endpoints from Python, JavaScript, or HTTP, and when you authenticate, your account's quota is consumed. That makes it a request and response demo lane, not a batch job lane.

Session length: the default GPU runtime is 60 seconds per call. You can specify a custom duration, for example duration=120 sets a maximum function runtime of 120 seconds, and shorter durations improve queue priority. A maximum duration isn't stated on the opened page, so it's not verified. The binding limit for a free account is the 5 minute daily quota either way.

llama.cpp: inference, not stated, and I'd treat it as unproven. The opened docs describe a PyTorch and Gradio model where models are placed on cuda at module level under a CUDA emulation mode, and real CUDA is only inside the decorated function. A prebuilt llama.cpp subprocess doesn't fit that model cleanly, and the docs warn that ZeroGPU Spaces may have limited compatibility compared to standard GPU Spaces. It might be possible to shell out inside a decorated function, but nothing opened here says so, and the 5 minute daily free quota makes it a poor batch lane regardless.

### Hugging Face Spaces on CPU Basic and paid hardware

What's stated: each Spaces environment is limited to 16GB RAM, 2 CPU cores, and 50GB of non-persistent disk by default. CPU Basic is 2 vCPU and 16 GB and is listed as FREE, CPU Upgrade is $0.03 per hour, and Nvidia T4 small is $0.40 per hour. The catch is creation: "Static Spaces are free for everyone. Gradio and Docker Spaces run on compute and require a paid plan to create: PRO for personal accounts, Team or Enterprise for organizations." The stated exception is that free personal accounts in good standing can still host up to 2 Gradio Spaces running on ZeroGPU, which is the lane above. The PRO plan price itself isn't on the opened Spaces pages, so it's not verified here.

Batch and remote access: a Space is a hosted app in a git repo that rebuilds and restarts on each push. Gradio Spaces expose API endpoints. Outbound networking is limited to standard HTTP and HTTPS ports 80 and 443 along with port 8080, and requests to other ports are blocked. I didn't see SSH into a Space stated on the opened pages, so SSH access is not verified. Nothing opened presents a Space as a batch job runner with a timeout, a queue, and an output artifact, so I'd not use it as one.

Session length: on free hardware, your Space will go to sleep and stop executing after a period of time if unused, and the docs suggest paid hardware if you want it to run indefinitely. The exact sleep period isn't stated on the opened overview page, so it's not verified here.

llama.cpp: inference, not stated. A Docker Space could in principle run a prebuilt llama.cpp server binary, since Docker Spaces run your own container, but you'd need a paid plan to create it, you'd be running an always-on app rather than a batch job, and CPU Basic gives you 2 vCPU and 16 GB. For batch work, Jobs is the same vendor's lane that's actually shaped like a job.

## Bottom line ranking

This ranking is my judgment, based only on the opened pages above. It's ranked for batch jobs where you want to submit work, walk away, and collect output, with free or cheap as the priority.

1. Modal Starter. It's the only lane here with a stated recurring free compute credit, $30 per month, plus a real batch shape: remote Functions, spawn and map fan-out, custom images, volumes for weights, and timeouts up to 24 hours. The main unknowns are per-GPU prices, which are not verified here, and whether your exact llama.cpp binary runs in your image.
2. Lightning AI Free. The free CPU Studio with SSH, terminal, sudo, persistent storage, and background execution is genuinely useful, and paid GPUs are listed from $0.55 per hour for a T4. It ranks second because the free part is CPU-only with a 4 hour restart, and any free GPU credit amount is not verified on the opened page.
3. Hugging Face Jobs. The best-shaped batch lane of the five, with Docker images, volumes, SSH, exposed ports, and a T4 at $0.40 per hour, but there's no free tier stated and you need a positive credit balance before you can run anything. If you've already got PRO credits, this could reasonably jump to first in your own ranking.
4. Hugging Face ZeroGPU. Truly free GPU access with a big card, but 5 minutes of daily quota on a free account and a Gradio-only, per-call model make it a demo lane, not a batch lane.
5. Hugging Face Spaces on CPU Basic. The hardware is listed as FREE, but a free account can't create a Gradio or Docker Space on it, and a Space is an app that sleeps when unused rather than a job that runs to completion.

If the goal is specifically "run prebuilt llama.cpp on a GPU for free", none of the opened pages promise that. Modal gives you free compute credit and a container you control, so it's the most plausible place to try it first, and that sentence is inference, not a vendor claim.
