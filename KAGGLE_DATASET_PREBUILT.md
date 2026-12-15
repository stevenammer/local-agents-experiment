# Kaggle dataset for a prebuilt llama.cpp tarball (queue 6, job 9)

Access date: Dec 14, 2026. I didn't upload anything and I didn't run a kernel, so mount behavior in your account is UNVERIFIED until you've done the one kernel smoke test at the end.

## Sources

- OPENED: Kaggle CLI kernel metadata docs, official Kaggle repo, https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels_metadata.md (accessed Dec 14, 2026). This is the source for `dataset_sources` below.
- OPENED, but it's a mirror and not Kaggle's own host: Datasets page labeled Kaggle Docs, https://xiaoqianran.github.io/kaggle-docs/platform/datasets.html (accessed Dec 14, 2026). I couldn't get Kaggle's own docs host to surface in search, so I won't pretend this mirror is the official page. The limits below are what that mirror says, and they need a check against Kaggle's own docs or your account page before you rely on them.
- NOT OPENED: Kaggle's own datasets and notebooks docs pages on kaggle.com. Search didn't return them directly, so anything only they'd settle is UNVERIFIED here.

## What the mirror says about size and visibility

- 200GB per dataset limit.
- 200GB max across your private datasets. If you exceed it, the docs say to make datasets public or delete unused ones.
- A max of 50 top level files. If you've got more, use a directory structure and upload an archive.
- Datasets are private by default. Private means visible only to you and your collaborators, plus Kaggle for purposes consistent with its privacy policy.
- Archives such as ZIP files are uncompressed on Kaggle's side so their contents are accessible in notebooks, and directory structure is preserved. It also says compressed files make upload faster and can let you upload datasets that would otherwise exceed size limits, which sits oddly next to the uncompression line. Whether the 200GB limit is measured before or after uncompression is UNVERIFIED from what I opened, and it doesn't matter for a llama.cpp tarball, which is nowhere near either number.
- A dataset can be created from exactly one source: local files, remote URLs, a GitHub repo, or notebook outputs. You can't mix sources in one dataset, but you can attach multiple datasets to one notebook.

## How you'd attach it to a kernel

The official CLI docs say a kernel needs a `kernel-metadata.json`, and `dataset_sources` is a list of dataset sources written as `"username/dataset-slug"`. So the attach step is one line in the metadata you already push:

```json
"dataset_sources": ["your-username/llama-cpp-prebuilt"]
```

That's the whole mechanism on paper. What I didn't verify from official text is the exact mount path inside the running kernel, whether it's read only, and whether a `.tar.gz` stays as a tarball or gets uncompressed like a ZIP. The mirror only promises uncompression for archives generally and names ZIP and 7z. Whether `.tar.gz` counts is UNVERIFIED. Plan for both: in the kernel, list the input directory first, and unpack if you find a tarball or use the files directly if you find them already expanded. Don't hardcode a path you haven't seen in a real run.

## The practical recipe

1. Build or download the prebuilt tarball once, with its matching cudart archive if your build needs one. Keep the build number in the dataset title or description, because a dataset that silently changes version under the same slug would change your instrument mid experiment.
2. Create a private dataset from those local files. Private is the default, so don't flip it public, and don't add collaborators you don't need.
3. Add the slug to `dataset_sources` in every kernel that needs it, instead of downloading the tarball in each run.
4. In the kernel, find the files, unpack into the working directory if needed, and record the dataset version and build number in the receipt.
5. When you move to a new llama.cpp build, publish a new dataset version and say so in the receipt. Don't overwrite quietly and then compare runs across builds as if nothing changed.

## What this buys and what it doesn't

It should remove the per run download and, if the tarball is a prebuilt binary, the compile too. I can't put minutes on that saving from anything I opened, so the saving is UNVERIFIED as a number. It doesn't remove the need to check that the binary runs on Kaggle's driver and CUDA runtime, and it doesn't tell you whether attaching a dataset counts against any quota. Quota treatment of dataset mounts is UNVERIFIED here.

## Cheapest test

One short kernel with the dataset attached and internet off if Kaggle lets you. It should list the input files, unpack or locate the binary, run a one line generation, and print the build number and elapsed time. If that works, you've proven the mount, the path, the archive handling, and the binary in one run. If it doesn't, you've only spent a smoke test, and the compile path stays as your fallback.
