# Kaggle API cheatsheet

Checked Dec 14, 2026. Official Kaggle docs only. I didn't sign up for anything, and I didn't create any accounts.

Which official docs: the command syntax and metadata fields below come from the official Kaggle CLI repo docs on GitHub, https://github.com/Kaggle/kaggle-api/blob/main/docs/kernels.md and https://github.com/Kaggle/kaggle-api/blob/main/docs/kernels_metadata.md. That's the GitHub Kaggle/kaggle-api official repo docs, not kaggle.com. I also opened the kaggle.com API docs page, https://www.kaggle.com/docs/api, which points to the kaggle CLI and its documentation and covers authentication and rate limits. Where the opened official docs don't list something, I say it's not verified instead of filling it in from third-party pages.

## Sources

OPENED:

- Kaggle CLI kernels commands, official repo docs, https://github.com/Kaggle/kaggle-api/blob/main/docs/kernels.md - OPENED
- Kaggle kernel metadata format, official repo docs, https://github.com/Kaggle/kaggle-api/blob/main/docs/kernels_metadata.md - OPENED
- Kaggle API docs on kaggle.com, https://www.kaggle.com/docs/api - OPENED

NOT OPENED (search-result-only, so I didn't use them as official evidence):

- Third-party guides and skill pages describing kaggle kernels push, status, and output that turned up in search results - NOT OPENED
- Third-party pages listing kernel status strings that turned up in search results - NOT OPENED

## Authentication, briefly

From the opened kaggle.com API docs: for interactive command-line use, run `kaggle auth login` to authenticate via your browser. For automated scripts, notebook workflows, and CI/CD, you can create an API token from your Kaggle account API tokens settings page. The same page says Kaggle uses dynamic rate limiting, and if you hit an HTTP 429, you should pause and retry after a few minutes and check your code for unintended loops. That matters for pollers, and it's covered again below.

## Push a kernel

Exact usage as the docs show it:

```
kaggle kernels push -p <FOLDER_PATH> [options]
```

What it does, in the docs' words: "Pushes new code/notebook and metadata to a kernel, then runs the kernel. Pass `--no-run` to save a new version without running it." The folder has to contain the kernel file, such as a .ipynb or .py file, and the kernel-metadata.json file. If the kernel in the metadata exists under your account, it's updated. Otherwise, a new kernel is created. After uploading, Kaggle attempts to run the kernel.

Options as the docs list them:

- `--accelerator <ACCELERATOR_ID>`: ID name of the accelerator to use during the run. The docs give "NvidiaTeslaT4" as GPU T4 x2 and the default GPU, plus "NvidiaL4", "TpuV5E8", and "TpuV6E8" as examples.
- `-p, --path <FOLDER_PATH>`: path to the folder containing the kernel file and kernel-metadata.json. It defaults to the current directory.
- `-t, --timeout <SECONDS>`: maximum run time in seconds.
- `--no-run`: save a new version without executing the notebook, described as the equivalent of Quick Save in the web UI. The version is created but no cell runs.

Examples exactly as the docs show them:

```
kaggle kernels push -p tests/kernel
```

```
kaggle kernels push -p tests/kernel --no-run
```

Accelerators the docs list as available as of Sep 2026: NvidiaTeslaT4, NvidiaTeslaA100, NvidiaL4, TpuV5E8, NvidiaL4X1, TpuV6E8, NvidiaH100, and NvidiaRtxPro6000. The docs warn that some of these are only available to participants of specific competitions, and some are only available to Kaggle admins, so don't assume every ID works on your account.

## Check status

Exact usage as the docs show it:

```
kaggle kernels status <KERNEL>
```

The `<KERNEL>` argument is the kernel URL suffix in the format `owner/kernel-slug`, or `owner/kernel-slug/version` if you want a specific version, for example `kerneler/sqlite-global-default` or `kerneler/sqlite-global-default/2`. The docs list no options for this command.

Example exactly as the docs show it:

```
kaggle kernels status kerneler/sqlite-global-default
```

What it does, in the docs' words: "Displays the status of the latest run of a kernel", and it "tells you whether the latest run of your kernel is still running, completed successfully, or failed."

## Download output

Exact usage as the docs show it:

```
kaggle kernels output <KERNEL> [options]
```

What it does, in the docs' words: "Gets the data output from the latest run of a kernel." The `<KERNEL>` argument is `owner/kernel-slug`, or `owner/kernel-slug/version` for a specific version. Without a version, the latest version's output is downloaded.

Options as the docs list them:

- `-p, --path <PATH>`: folder to download output files to. It defaults to the current directory.
- `-w, --wp`: download files to the current working path.
- `-o, --force`: force download, overwriting existing files.
- `-q, --quiet`: suppress verbose output.
- `--file-pattern <REGEX>`: regex pattern to match against filenames. Only files matching the pattern will be downloaded.
- `--page-size <SIZE>`: number of output files to request per page. The default size is 20 and the max is 200.
- `--page-token <TOKEN>`: download files from a specific output page. If Kaggle returns another page token, it's printed after the download.

Examples exactly as the docs show them:

```
kaggle kernels output kerneler/sqlite-global-default -o
```

```
kaggle kernels output <kernel> --file-pattern ".*\.png$"
```

```
kaggle kernels output <kernel> --page-token <TOKEN>
```

```
kaggle kernels output <kernel> --page-size 50
```

```
kaggle kernels output <kernel>/2
```

Two details worth knowing from the docs: by default, output downloads scan every available output page, so --file-pattern can match files beyond the first page. And there's a related command, `kaggle kernels files <KERNEL> [options]`, which lists output files for a kernel before you download them, with `-v, --csv`, `--page-token`, and `--page-size` options.

## Attach a dataset in kernel-metadata.json

To upload and run a kernel, a kernel-metadata.json file must be specified in the kernel folder. You can create a template with `kaggle kernels init -p <FOLDER_PATH>`, and the metadata docs also give `kaggle kernels pull -p /path/to/download -k username/kernel-slug -m` as a way to get the metadata for an existing kernel. Note that the kernels commands doc shows pull usage as `kaggle kernels pull <KERNEL> [options]` with `-p, --path`, `-w, --wp`, and `-m, --metadata` options, so the two opened docs don't show the pull syntax in quite the same shape. I'd trust the kernels commands doc for pull and test it once by hand before scripting it.

The basic example exactly as the metadata docs show it:

```
{
  "id": "timoboz/my-awesome-kernel",
  "id_no": 12345,
  "title": "My Awesome Kernel",
  "code_file": "my-awesome-kernel.ipynb",
  "language": "python",
  "kernel_type": "notebook",
  "is_private": "false",
  "enable_gpu": "false",
  "enable_internet": "false",
  "machine_shape": "",
  "dataset_sources": ["timoboz/my-awesome-dataset"],
  "competition_sources": [],
  "kernel_sources": [],
  "model_sources": []
}
```

Attaching a dataset is the `dataset_sources` field. Exact field name: `dataset_sources`. The docs describe it as "A list of dataset sources, specified as `"username/dataset-slug"`". So to attach one dataset, you add its `username/dataset-slug` string to that list, and to attach more than one, you add more strings to the same list. There's no separate attach command in the opened docs, and there's no dataset flag on push. If the dataset isn't in `dataset_sources` in the metadata you push, the opened docs give you no reason to expect it to be attached.

The other exact field names the metadata docs list, so you don't have to guess:

- `id`: the URL slug of your kernel, made of your username slug and a unique kernel slug. One of `id` or `id_no` must be specified, and if both are, `id_no` is preferred.
- `id_no`: the kernel's numeric ID.
- `title`: required for new kernels and optional for existing ones. Kernel titles and slugs are linked, and a slug is always the title lowercased with dashes replacing spaces.
- `code_file`: path to your kernel source code. Required. If it isn't an absolute path, it's relative to the location of kernel-metadata.json.
- `language`: valid options are `python`. Required.
- `kernel_type`: valid options are `script` and `notebook`. Required.
- `is_private`: whether the kernel should be private. If not specified, it'll be `true`.
- `enable_gpu`: whether the kernel should run on a GPU. If not specified, it'll be `false`.
- `enable_internet`: whether the kernel should be able to access the internet. If not specified, it'll be `false`.
- `machine_shape`: the accelerator or GPU type to use, for example `NvidiaTeslaT4` for GPU T4 x2, `NvidiaL4`, or `TpuV5E8`.
- `dataset_sources`: list of `"username/dataset-slug"` strings, as above.
- `competition_sources`: list of `"competition-slug"` strings.
- `kernel_sources`: list of `"username/kernel-slug"` strings.
- `model_sources`: list of `"username/model-slug/framework/variation-slug/version-number"` strings.

One trap to flag: the docs' example shows `is_private`, `enable_gpu`, and `enable_internet` as the strings "false", while the field descriptions talk about `true` and `false` defaults. The opened docs don't resolve whether booleans, strings, or both are accepted. My advice, which is judgment and not a docs claim, is to generate the file with `kaggle kernels init` or pull it with `-m` from a kernel you've configured once, and then copy that shape exactly instead of hand-writing it from the example.

## Status strings

Here's the honest state of the evidence. The opened official kernels doc doesn't list an enumeration of status strings at all. It only says status tells you whether the latest run is still running, completed successfully, or failed. The opened kaggle.com API docs page doesn't list kernel status strings either. So the exact status vocabulary is not verified from the opened official docs, and I won't present third-party search results as official.

The three strings this cheatsheet was asked to cover are COMPLETE, ERROR, and CANCEL_ACKNOWLEDGED. Treat those as the strings your poller must handle, but know that they're not verified on the opened official pages above. Other strings that turned up only in search results, which I didn't open and which aren't official evidence, include QUEUED, RUNNING, and CANCEL_REQUESTED. Those are NOT OPENED and not verified. I'm listing them only so your poller doesn't fall over if it meets them, not because the official docs confirm them.

So the working set for a poller, with provenance attached:

- COMPLETE: asked for in the brief, not verified on the opened official docs. Treat as terminal success.
- ERROR: asked for in the brief, not verified on the opened official docs. Treat as terminal failure.
- CANCEL_ACKNOWLEDGED: asked for in the brief, not verified on the opened official docs. Treat as terminal, and don't expect a clean traceback or complete outputs from a cancelled run.
- QUEUED and RUNNING: search-result-only, NOT OPENED, not verified. Treat as non-terminal if you see them.
- CANCEL_REQUESTED: search-result-only, NOT OPENED, not verified. Treat as non-terminal, since a requested cancel isn't an acknowledged one, but put a deadline on it so you don't poll forever.
- Anything else: unknown. Don't guess. Log the raw output and treat it as non-terminal only until your overall deadline, then fail loudly.

## Poller handling advice

This section is advice, not docs. It's built from the command shapes above plus the rate limit note on the opened kaggle.com page.

- Pin the version if you can. Status and output both accept `owner/kernel-slug/version`, and without a version they act on the latest run. If anything else can push a new version of the same kernel while you're polling, "latest" can change under you, and you can end up downloading a different run's output than the one you waited for.
- Normalize before you compare. Don't match the raw stdout exactly. Extract the status token, strip any prefix before the last dot, and compare in one case. The opened docs don't specify the exact stdout format of `kaggle kernels status`, so a strict string match against a format you've assumed is the most likely way for a poller to break. Log the raw line every time so you can see what it actually said.
- Use a terminal set and an unknown bucket. Stop polling on COMPLETE, ERROR, and CANCEL_ACKNOWLEDGED. Keep polling on QUEUED, RUNNING, and CANCEL_REQUESTED if you see them. For anything unrecognized, keep polling only until a hard deadline, then surface the raw status as an error instead of silently succeeding or looping forever.
- Set two deadlines, not one. A queue deadline for how long you'll wait before the run starts, and a total deadline for the whole poll. A run can sit queued for reasons that have nothing to do with your code, and a poller with no deadline will happily wait all night.
- Back off and respect 429s. The opened kaggle.com docs say Kaggle uses dynamic rate limiting and recommend pausing for a few minutes after an HTTP 429 and checking for unintended loops. So poll on a fixed, modest interval, add backoff after errors, and never poll in a tight loop. The exact safe interval isn't stated in the opened docs, so any specific number would be not verified. Pick something conservative and make it a parameter.
- Only download output on COMPLETE, but still try after ERROR and CANCEL_ACKNOWLEDGED. On COMPLETE, run `kaggle kernels output <KERNEL> -p <PATH> -o` so stale files from a previous run can't masquerade as fresh results. After ERROR or CANCEL_ACKNOWLEDGED, a partial output or log may still be there and may be the only evidence of what happened, so attempt the download, but mark the run as failed regardless of what you manage to fetch. Don't let a successful download turn a failed run into a pass.
- Use --file-pattern and paging deliberately. If you only need one artifact, `--file-pattern` avoids pulling everything, and it scans all output pages by default. If you're downloading everything and the run produces many files, remember the default page size is 20, so check whether you need `--page-size` or `--page-token` handling rather than assuming the first page is the whole output. `kaggle kernels files <KERNEL>` lets you list what's there first.
- Set the push timeout on purpose. `kaggle kernels push` accepts `-t, --timeout <SECONDS>` as the maximum run time. If you don't set it, the opened docs don't tell you what limit applies, so that default is not verified. Set it to something your job should comfortably beat, and make your poller's total deadline longer than the push timeout plus queue time, or you'll give up on runs that were still legitimately running.
- Record provenance with every run. Save the kernel slug, the version if you have it, the accelerator you requested, the metadata you pushed including `dataset_sources`, the raw status lines, and the output file list. When a run fails at 3 a.m., that's the difference between debugging and guessing.
