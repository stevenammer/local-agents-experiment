# Prebuilt llama.cpp binary for Kaggle T4

Date accessed for every opened page below: Dec 14, 2026. I didn't verify anything by running it on Kaggle, so runtime claims are labelled by source and trust.

## Short answer

Yes, it looks like you don't need to compile. Recent official llama.cpp numbered builds ship Ubuntu x64 CUDA tarballs, and a secondary source that quotes the project's CUDA architecture list says that list includes 75-virtual, which is the Turing target a T4 needs. You should still smoke-test one pinned build in a short Kaggle session before you trust it in a long run, because I couldn't verify the exact asset list from the extracted text of the official release page, and I didn't open the README install section.

## What I opened, and what I didn't

- Opened: the official release page for build b13099 at https://github.com/ggml-org/llama.cpp/releases/tag/b13099 (accessed Dec 14, 2026). The extracted text showed the release notes, but it didn't show the asset list, so the asset names below aren't sourced from that page's extracted text.
- NOT OPENED: the llama.cpp README install section. I can't confirm what it currently recommends.
- NOT OPENED: any official Kaggle page stating the current driver or CUDA version. The Kaggle numbers below come from a user dataset collected on Kaggle, not from Kaggle itself.

## Asset names and CUDA versions

Claim: build b13099, dated Dec 9, 2026, lists Ubuntu x64 CUDA assets named `llama-b13099-bin-ubuntu-cuda-12.8-x64.tar.gz` with a matching `cudart-llama-b13099-bin-ubuntu-cuda-12.8-x64.tar.gz`, and `llama-b13099-bin-ubuntu-cuda-13.5-x64.tar.gz` with a matching cudart archive. The cudart archive name for the CUDA 13.5 build was cut off in the page text I opened, so I won't print it as verified.
Source: https://whatsnew.fyi/product/llama-cpp/releases/b13099/llms.txt (accessed Dec 14, 2026). Trust: medium. It's an index that links to the vendor notes, not the vendor page itself, and it says so.

Claim: build b13083, dated Dec 8, 2026, published `llama-b13083-bin-ubuntu-cuda-12.8-x64.tar.gz` plus `cudart-llama-b13083-bin-ubuntu-cuda-12.8-x64.tar.gz`, and a CUDA 13.5 Ubuntu x64 tarball. The same page says you need the cudart archive too if the machine doesn't already have the matching CUDA runtime, because the binaries won't start without it.
Source: https://localaimaster.com/blog/pascal-gpus-after-cuda-13 (accessed Dec 14, 2026). Trust: medium-low for asset names, since it's a third-party summary, but it agrees with the index above on the naming pattern.

Claim: a November 2026 guide that ran llama.cpp v0.9.0, prebuilt build b12110, on CPU-only cloud VMs says the release line offers CUDA 12.8 and CUDA 13.4 GPU tarballs, and that a versioned release's only asset is a small text file naming the numbered build that holds the tarballs.
Source: https://computingforgeeks.com/run-local-llm-llama-cpp/ (accessed Dec 14, 2026). Trust: medium. It doesn't test the CUDA tarball itself, so don't treat it as proof the CUDA build runs.

## Will it run on a T4 at compute capability 7.5?

Claim: the T4 is Turing at compute capability 7.5, and CUDA 13 dropped architectures below Turing while keeping 7.5 supported.
Source: https://localaimaster.com/blog/pascal-gpus-after-cuda-13 (accessed Dec 14, 2026). Trust: medium. It's a secondary summary of vendor and project docs that I didn't open directly.

Claim: llama.cpp's CUDA architecture list includes 75-virtual alongside newer targets, and older targets are only added when the toolkit is older than CUDA 13. In plain terms, the T4 target is in the list for both the CUDA 12.8 and CUDA 13.5 builds, and 75-virtual means PTX that the driver compiles for the card on first use rather than ready-made device code.
Source: https://localaimaster.com/blog/pascal-gpus-after-cuda-13 (accessed Dec 14, 2026). Trust: medium-low. I didn't open the CMake file it quotes, so the exact list is UNVERIFIED from a primary source here. The first-run compile cost on a T4 is also UNVERIFIED, and I won't guess a number for it.

Claim: the prebuilt CPU tarball needed the GCC OpenMP runtime library on a fresh Ubuntu image, and it ran on a system with glibc 2.39.
Source: https://computingforgeeks.com/run-local-llm-llama-cpp/ (accessed Dec 14, 2026). Trust: medium for the CPU tarball. Whether the CUDA tarball has the same library needs is UNVERIFIED, and Kaggle's glibc version is UNVERIFIED from anything I opened.

## Kaggle driver and CUDA

Claim: a Kaggle T4 x2 session collected on Oct 17, 2026 reported driver 580.178.04, a CUDA 13.0 driver level, a CUDA 12.8 runtime, and 15,360 MiB per card.
Source: https://www.kaggle.com/datasets/stanislavkublitskiy/t4-gpu-telemetry-baseline-kaggle/data (accessed Dec 14, 2026). Trust: medium for that one host on that date. It isn't an official Kaggle statement, and it doesn't prove what you'll get today.

What that means for the choice: if your session matches that report, the CUDA 12.8 tarball plus its cudart archive is the safer first try, since the reported runtime is 12.8. The CUDA 13.5 tarball needs a driver and runtime story I couldn't verify for Kaggle, so I'd treat it as the second try, not the first. That's my inference from the two sources above, not a sourced guarantee.

## Ranked options, with time estimates

Your starting point, from the job brief, is about 38 minutes of compiling in a 9 hour session. I didn't verify that figure; it's yours.

1. Download the official Ubuntu x64 CUDA 12.8 tarball plus its cudart archive, unpack, and smoke-test.
   Time saved: potentially almost all of the 38 minutes, minus download and unpack. The only timed prebuilt install I opened was a CPU tarball that took under a minute with a 22 MB download, from https://computingforgeeks.com/run-local-llm-llama-cpp/ (accessed Dec 14, 2026). The CUDA tarball's size and download time on Kaggle are UNVERIFIED, so don't budget the CPU number for it. Trust: medium that this is the fastest route if it runs, low on the exact minutes.

2. Build once, save the binary and its libraries as a private Kaggle dataset, and attach that dataset to later notebooks.
   Time saved: the full compile on every later session, minus the time to mount and copy or link the files, which is UNVERIFIED. A third-party guide says Kaggle datasets are private by default when created with the CLI, and that an attached dataset mounts read-only under /kaggle/input, at https://www.codersinhoods.com/setup/kaggle-gpu (accessed Dec 14, 2026). Trust: medium-low, since it isn't Kaggle's own documentation, which I didn't open. This is also your fallback if the official tarball won't run, because you control the build flags.

3. Keep compiling, but restrict the build to sm_75 with `-DCMAKE_CUDA_ARCHITECTURES=75`, and turn off tests and examples if you don't need them.
   Time saved: UNVERIFIED as a number. One guide says targeting a single architecture cuts minutes off the build and that a full CUDA build on a modern eight-core machine took 4 to 12 minutes, at https://sinapti.ca/post/en/llama-server-from-source-code-compile-llamacpp-with-cuda-and-x912q363 (accessed Dec 14, 2026). Another guide says dropping tests and examples cut a CPU-only source build from 11 min 32 s to 9 min 8 s on its test VM, at https://computingforgeeks.com/run-local-llm-llama-cpp/ (accessed Dec 14, 2026). Neither number is a Kaggle T4 CUDA build, so I won't convert them into a promised saving. Trust: medium that it helps, low on how much.

4. Add ccache, with the cache stored somewhere that survives between sessions.
   Time saved: UNVERIFIED for this setup. The same build guide says ccache saves most of the time when you recompile after updates, at https://sinapti.ca/post/en/llama-server-from-source-code-compile-llamacpp-with-cuda-and-x912q363 (accessed Dec 14, 2026), but it gives no measured figure, and a cache that doesn't persist between Kaggle sessions saves nothing. Trust: low as a standalone fix. It only makes sense combined with option 2 or 3.

## Flags

- NOT OPENED: llama.cpp README install section, and any official Kaggle driver or CUDA page.
- UNVERIFIED: the CUDA 13.5 cudart archive's exact name, the CUDA tarball's size and Kaggle download time, first-run PTX compile time on a T4, Kaggle's glibc version, and whether the CUDA tarball needs the OpenMP runtime.
- The asset names and the 75-virtual claim come from secondary sources that agree with each other, not from primary text I could extract. Pin one build number, test it once, and keep the compile path as your fallback until that test passes.
