# Colab prebuilt plan: llama.cpp CUDA binary on a T4 with a 35B MoE model partly on CPU (queue 9, job 16)

Date: Dec 14, 2026. This is a step plan, not a run log. Nothing here has been executed on Colab by me, so every step is UNTESTED until it's run in a notebook. No account creation and no spend are part of this plan. It uses only official docs: the llama.cpp repo and its server README and releases page, plus Google's Colab FAQ. Where a step is my inference rather than something an opened doc states, I say so and mark it UNVERIFIED.

I don't state a model file size, a quant name, or a T4 memory figure anywhere below, because no opened source states them. The 35B MoE description comes from the job sheet. Anything about how much fits is UNVERIFIED until the notebook prints it.

## Sources

- OPENED: llama.cpp repo README, https://github.com/ggml-org/llama.cpp (accessed Dec 14, 2026). It says you can download pre-built binaries from the releases page, and it links the server documentation.
- OPENED: llama.cpp server README, https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md (accessed Dec 14, 2026). I read the common-params table at the top. I didn't read the whole file.
- OPENED: llama.cpp releases page, https://github.com/ggml-org/llama.cpp/releases (accessed Dec 14, 2026). The Linux entries include Ubuntu x64 (CUDA 12) with a separate CUDA 12.8 libraries download, and Ubuntu x64 (CUDA 13) with CUDA 13.5 libraries.
- OPENED: Google Colab FAQ, https://research.google.com/colaboratory/faq.html?hl=en (accessed Dec 14, 2026). I read the basics, restricted-activities, and resource-limits sections.
- NOT OPENED: any Colab page that walks through picking a specific GPU type, and any llama.cpp issue about missing CUDA libraries. So the exact menu steps for selecting a T4, and whether a T4 is what a free runtime actually gets, are UNVERIFIED. The FAQ only says GPU types available vary over time and that free-tier access to GPUs is heavily restricted.

## Read this before starting: Colab's own restrictions

The opened FAQ is blunt, and it shapes the whole plan:

- Colab resources aren't guaranteed or unlimited, usage limits fluctuate, and the FAQ says Colab doesn't publish those limits. Free notebooks can run for at most 12 hours, depending on availability and usage patterns, and runtimes time out when idle.
- Disallowed on all managed runtimes: file hosting, media serving, or other web service offerings not related to interactive compute with Colab.
- Disallowed on free runtimes without a positive compute-unit balance, and terminable at any time without warning: bypassing the notebook UI to interact primarily via a web UI, and remote control such as SSH shells.
- The FAQ also says free-tier users commonly see terminations when they bypass the notebook UI and use a web UI on a managed runtime for content generation.

So the plan keeps everything inside the notebook, keeps llama-server bound to localhost, and doesn't expose it as a public service or drive it from outside. Whether an interactive notebook session that starts llama-server and queries it from notebook cells stays inside those rules is Google's call, not mine. That's UNVERIFIED, and the termination risk is real. Plan for the runtime to vanish and keep the notebook cells rerunnable from the top.

## Step 0: get a GPU runtime and prove what you got

1. Start a notebook and switch the runtime to a GPU accelerator. The exact menu labels are UNVERIFIED from opened sources, so follow what the UI shows.
2. In the first cell, print what the machine actually is before downloading anything: GPU name and memory, driver version, system RAM, and disk space. Don't assume it's a T4. If it isn't, the rest of the plan still applies but every fit decision changes.
3. Record those printed values in the notebook output. They're the only memory numbers this plan trusts.

## Step 1: check the CUDA driver library first

This is the check the job sheet asked for, and it comes before any download, because a prebuilt CUDA binary that can't find the driver library won't see the GPU at all.

1. Look for the driver library on the filesystem, for example by searching for files named libcuda.so and libcuda.so.1, and print the full paths you find. I'm not stating a path here because no opened source gives one for Colab. Whatever path prints is the answer for that runtime, and it can differ between runtimes.
2. Print the current LD_LIBRARY_PATH so you know what the loader is already searching.
3. If no libcuda is found at all, stop. That means the runtime doesn't have a usable NVIDIA driver exposed, and no llama.cpp flag will fix it. Whether that happens on Colab GPU runtimes is UNVERIFIED. I haven't tested it.

## Step 2: download the prebuilt binary and its CUDA libraries

1. From the official releases page, take one release and download two assets from that same release: Ubuntu x64 (CUDA 12) and the matching CUDA 12.8 libraries. The releases page lists them side by side, which is why I'm pairing them. That the second asset is required, rather than optional, is my inference from how it's listed. UNVERIFIED.
2. Why CUDA 12 rather than CUDA 13: no opened source tells me which one a Colab T4 driver supports. Picking the older CUDA line first is a guess, not a documented fact. UNVERIFIED. If Step 3 fails, trying the CUDA 13 pair from the same release is the obvious next attempt, and the driver version printed in Step 0 is the evidence to reason from.
3. Unpack both archives in the notebook's working directory and list the contents, so you can see the llama-server binary and the shared libraries with your own eyes instead of assuming the layout.
4. Add the unpacked directories to LD_LIBRARY_PATH for the session. This is standard loader practice, not a step from an opened llama.cpp doc. UNVERIFIED as the project's recommended method.
5. Run the loader check on the binary and on its CUDA backend library if one is present: print any libraries reported as not found. If libcudart or libcublas shows as not found, the CUDA libraries archive wasn't unpacked where the loader is looking, or the wrong pair was downloaded. If libcuda shows as not found, go back to Step 1 and add the directory that actually contains it to LD_LIBRARY_PATH. These are diagnostic inferences, UNVERIFIED against official docs.

## Step 3: prove the binary sees the GPU before loading any model

1. Run the version check. The server README lists --version as showing version and build info. Record it, because flag behavior can differ between builds and the README I opened is the master branch, which may not match the release you downloaded. That mismatch risk is real and UNVERIFIED either way until you compare.
2. Run llama-server --list-devices. The server README says this flag prints the list of available devices and exits. This is the gate for the whole plan.
3. If the list shows no GPU device, don't load the model and don't start tuning flags. Go back to Steps 1 and 2. A model load that quietly runs on CPU would waste the session and teach us nothing about the GPU split.
4. If the list shows the GPU, write down the exact device name it prints. The README's device flag takes device names from this list, so copy the spelling rather than guessing it.

## Step 4: load the model with experts partly on CPU

The flags, as the opened server README defines them:

- -ngl, also written --n-gpu-layers: the maximum number of layers to store in VRAM, either an exact number, auto, or all. The default is auto.
- --n-cpu-moe N: keep the MoE weights of the first N layers in the CPU.
- --cpu-moe: keep all MoE weights in the CPU. This is the conservative end of the same dial.
- -c, also written --ctx-size: the size of the prompt context. The default is 0, and 0 means it's loaded from the model. So if you don't set -c, you don't control the window, and the model's own value could be far larger than the machine can hold. That last clause is my inference. UNVERIFIED.
- --fit: whether to adjust unset arguments to fit in device memory. The default is on, and its minimum context is 4096 by default. Because it adjusts unset arguments, set every flag you care about explicitly, so the values you record are the values that ran. Whether explicit values are left completely alone by --fit is UNVERIFIED from the table alone.
- --host: the addresses to listen on, defaulting to 127.0.0.1. Leave the default. Don't bind to all interfaces, for the Colab restriction reasons above.

A starting command shape, with placeholders you fill in from Steps 0 to 3:

    ./llama-server -m MODEL.gguf --list-devices
    ./llama-server -m MODEL.gguf -ngl all --cpu-moe -c CTX --host 127.0.0.1 --port PORT

Notes on that shape, all UNTESTED:

- Starting at --cpu-moe puts every expert weight on CPU and only the rest of each layer on GPU. That's the safest first load for finding out whether the model loads at all. Whether it fits, and whether it's fast enough to be useful, is UNVERIFIED. No opened source gives a size or a speed for this model on this GPU.
- CTX is a choice, not a fact. Pick the smallest context that still runs the agent workload, record it, and treat raising it as a separate experiment, since a bigger window needs more memory. How much more is UNVERIFIED here.
- PORT is your pick. I'm not stating a default port because the part of the README I opened doesn't show one.

## Step 5: tune the split in one direction at a time

1. Confirm the server answers a trivial request from a notebook cell, and print GPU memory use while it's loaded. If it doesn't answer, the split doesn't matter yet.
2. Then move experts onto the GPU gradually: replace --cpu-moe with --n-cpu-moe N and lower N in steps, reloading each time, until the load fails or memory runs out. Then back off to the last N that loaded. The step size is your call. I'm not inventing one.
3. Change one thing per reload. If you change N and CTX together and it breaks, you won't know which one did it.
4. Record every attempt in the notebook: release version, device list output, N, -ngl value, CTX, whether it loaded, and the printed memory figures. That record is the deliverable, because the runtime itself won't survive.
5. If even --cpu-moe with a small CTX won't load, the honest conclusion is that this model file doesn't fit this runtime in this configuration. Don't quietly shrink the context to something useless or switch model files mid-session and call it the same experiment. Report the failure with the printed numbers.

## Flags

- UNTESTED: I haven't run any of this on Colab. The first real run is the test.
- UNVERIFIED: T4 availability on a free runtime, the exact runtime-selection steps, the libcuda path on Colab, whether the CUDA libraries asset is required, CUDA 12 versus 13 for the Colab driver, how --fit treats explicit values, and every fit and speed question for the 35B MoE file.
- The Colab FAQ restrictions are the biggest non-technical risk. Keep it interactive, keep it on localhost, don't expose it, and expect the runtime to be terminable.
- The server README I opened is master branch. The downloaded release may differ. The --version output and the binary's own --help are the authority for the build you actually run.
