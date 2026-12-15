# Why a prebuilt CUDA build prints "Available devices: (none)" (MUSE QUEUE 9, job 4)

Short answer: that line means the CUDA backend didn't register, and
the known failure mode is silent. A missing backend dependency
doesn't produce an error, the program just runs on CPU and the device
list comes up empty. So the checks below are mostly about which
library the loader couldn't find, not about the GPU itself. The
ranking is my ordering by how directly the opened official sources
support each cause. Nothing here was run on a GPU machine, so every
check is UNTESTED and the ranking itself is UNVERIFIED against any
specific machine.

## Source status, official only

- OPENED Dec 14, 2026:
  https://github.com/ggml-org/llama.cpp/issues/33967
  An official repo issue about the cudart package missing a
  dependency, with the exact "(none)" symptom.
- OPENED Dec 14, 2026:
  https://raw.githubusercontent.com/ggml-org/llama.cpp/b11406/tools/server/README.md
  The official server README at build tag b11406, for the
  `--list-devices` flag.
- OPENED Dec 14, 2026:
  https://forums.developer.nvidia.com/t/checkmacros-cpp-272-error-code-1-cuda-runtime-cuda-driver-is-a-stub-library/202911
  NVIDIA's own developer forum, on where `libcuda.so` comes from and
  the toolkit stub. It's a forum answer, not a manual, and it's old,
  so treat its paths as examples, not guarantees.
- NOT OPENED: the llama.cpp release page and asset list, the build
  docs, and any NVIDIA driver or toolkit manual. Causes that would
  need those sources are marked UNVERIFIED below.
- Search results from non official sites were seen but not opened and
  aren't used as evidence here.

## The symptom, from the official issue

Quoted as opened:

> It prints `(none)`: the CUDA backend is not registered and
> everything runs on the CPU with no error.

> This is the same failure mode as #33039 (ROCm zips missing
> rocBLAS/hipBLASLt): a backend dependency is missing and the fallback
> to CPU is silent.

And the device check itself is a documented flag, quoted from the
opened README:

> | `--list-devices` | print list of available devices and exit |

## Ranked causes, with how to check each

### 1. A cudart package dependency is missing, so the backend never loads

This is the cause with direct official evidence. The issue reports
that extracting both the CUDA build and the cudart package still
printed "(none)", quoted as opened:

> 1. Extract `llama-b13036-bin-win-cuda-13.5-x64.zip` and
> `cudart-llama-bin-win-cuda-13.5-x64.zip` into the same folder.
> 2. Run `llama-cli --list-devices`.

> The cudart zip only contains `cudart64_13.dll`, `cublas64_13.dll`
> and `cublasLt64_13.dll`. Since CUDA 12.4 `cublas64_13.dll` loads
> nvJitLink at runtime (it is not in the import table), so these three
> files are not enough on their own.

The reporter verified that on Windows and said the Ubuntu packaging
has the same gap but couldn't test it, quoted as opened:

> Windows (verified). The Ubuntu packaging step has the same gap, so
> Linux is probably affected too, but I could not test it.

> the Ubuntu step copies only `libcudart`, `libcublas` and
> `libcublasLt`.

So on Linux this cause is plausible and officially reported, but the
Linux half is UNVERIFIED by the reporter and UNTESTED here.

How to check: list the extracted folder and confirm which CUDA
runtime libraries are actually present next to the binaries, then run
`ldd` on the CUDA backend library in that folder and look for "not
found" lines. Note the issue's warning that the missing piece is
loaded at runtime and isn't in the import table, so a clean `ldd`
doesn't fully clear this cause. If the folder has only the three
libraries named above and no nvJitLink equivalent, that's consistent
with this cause. The issue names a packaging fix, quoted as opened:
"Packaging fix: #33965". That fix wasn't opened, so whether a given
build already includes it is UNVERIFIED. Check the build number
against the issue's build before assuming.

### 2. The cudart companion archive wasn't extracted where the loader looks

The release ships the CUDA runtime as a separate cudart archive, per
the issue's own steps above, which extract both archives into the
same folder. If only the main archive was extracted, or the cudart
files landed in a different directory that isn't on the library path,
the backend's dependencies won't resolve and the fallback is the same
silent "(none)". On Linux, same folder isn't automatically on the
loader path the way it is for Windows DLLs, so `LD_LIBRARY_PATH` may
need to name the folder explicitly. That Linux loader detail is
general reasoning, not something the opened official sources state,
so it's UNVERIFIED here.

How to check: confirm the cudart archive for the same build and CUDA
version was downloaded and extracted, confirm its libraries sit in
the folder you think they do, print `LD_LIBRARY_PATH` and see whether
that folder is on it, and rerun `--list-devices` with the folder
added. If `CUDA0` appears, this was it. Also confirm the cudart
archive matches the build, since a mismatched CUDA major version
would leave the loader looking for library names that aren't there.
That last sentence is reasoning, UNVERIFIED from opened sources.

### 3. `libcuda` resolves to the toolkit stub, or doesn't resolve at all

The driver library and the toolkit are different things. The cudart
archive supplies runtime libraries, but `libcuda` comes from the GPU
driver install. The NVIDIA forum answer opened for this job puts it
this way, quoted as opened:

> Wherever the GPU driver install put it. This is the proper one to
> use.

> In /usr/local/cuda/lib64/stubs. This is one that should only be used
> for linking purposes and should never be discovered by the runtime
> loader.

> make sure that at no point does your LD_LIBRARY_PATH env var include
> the path /usr/local/cuda/lib64/stubs

> it generally should not be necessary to have the GPU driver install
> location on your LD_LIBRARY_PATH variable. The runtime loader is
> usually already configured (e.g. by ldconfig or similar) to look in
> the location that the GPU driver installer places it.

So installing the CUDA toolkit doesn't substitute for a working
driver, and pointing `LD_LIBRARY_PATH` at the toolkit's stubs folder
actively breaks things. A machine with a toolkit but no usable driver
library would fail to register the backend. Whether that failure
prints exactly "(none)" with no other error is UNVERIFIED from opened
sources.

How to check: run `nvidia-smi` and confirm the driver sees the GPU,
run `ldconfig -p | grep libcuda` and confirm a driver installed copy
is registered, and print `LD_LIBRARY_PATH` and confirm no `stubs`
path is on it. The forum answer suggests locating every copy, quoted
as opened: "use a utility like sudo find / -name libcuda.so to locate
every single instance of that file on your machine". That's its
advice, not something tested here.

### 4. The wrong archive was downloaded

A CPU build, or a CUDA build for a different platform or CUDA major
version than the cudart archive beside it, would also show no CUDA
device. No opened official source covers the release asset naming, so
this cause is UNVERIFIED and ranked on plausibility alone.

How to check: read the archive filenames and confirm the main archive
is the CUDA variant for your platform, and that the cudart archive
carries the same build number and CUDA version. Then rerun
`--list-devices`. Cheap to rule out, which is why it's worth doing
early even though it ranks low on evidence.

### 5. The GPU isn't visible to the process

Environment filtering, container device access, or a driver too old
for the bundled runtime could each hide the GPU from the backend.
None of the opened official sources address these, so all three are
UNVERIFIED hypotheses, listed so they aren't forgotten, not because
there's evidence for them here.

How to check: confirm `nvidia-smi` works in the same shell or
container that runs the binary, check whether `CUDA_VISIBLE_DEVICES`
is set to something empty or restrictive, and compare the driver
version `nvidia-smi` reports against the CUDA version in the archive
name. If `nvidia-smi` fails too, the problem is below llama.cpp and
the device list is telling the truth.

## Suggested order on a real machine

1. `--list-devices` and the archive filenames, to rule out cause 4
   and confirm the symptom.
2. Folder listing plus `LD_LIBRARY_PATH`, for causes 1 and 2.
3. `nvidia-smi` plus `ldconfig -p | grep libcuda`, for causes 3 and 5.
4. `ldd` on the backend library, remembering cause 1 can hide from it.

Every step is UNTESTED here. If a step changes the output, that
machine's cause is found; until then this file is a ranked checklist,
not a diagnosis.
