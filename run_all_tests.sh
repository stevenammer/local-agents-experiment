#!/usr/bin/env bash
# run_all_tests.sh - run every test_*.py file in a folder, one at a time.
#
# Usage: run_all_tests.sh [folder]
# The folder defaults to the current directory. Files run strictly one
# after another in name order, never in parallel, so their output can't
# interleave and they can't fight over shared state.
#
# How each file runs: the script changes into the folder and runs
# "python3 -m unittest -v <module>", where <module> is the file name
# without the .py ending. That works for unittest-style files even if
# they don't have an "if __name__ == ..." block, which running the file
# directly wouldn't. It also means test files can import sibling
# modules from the same folder. The trade-off is that a test file's name
# has to be a valid Python module name, which test_*.py names are.
# Set PYTHON to use a different interpreter, for example:
#   PYTHON=python3.12 ./run_all_tests.sh tests
#
# Exit codes: 0 if every test file passed, 1 if any test file failed,
# 2 on a usage error, a missing folder, or a folder with no test files.
# The no-test-files case isn't a pass: if you pointed the script at the
# wrong folder, it shouldn't tell you everything is fine.

set -u

usage() {
    printf 'Usage: %s [folder]\n' "$0" >&2
    printf 'Runs every test_*.py in folder (default: .) one file at a time.\n' >&2
}

if [ "$#" -gt 1 ]; then
    printf 'error: expected at most one folder argument\n' >&2
    usage
    exit 2
fi

folder="${1:-.}"
python_bin="${PYTHON:-python3}"

if [ ! -d "$folder" ]; then
    printf 'error: %s is not a directory\n' "$folder" >&2
    exit 2
fi

# With nullglob an unmatched pattern expands to nothing instead of the
# literal pattern text, so an empty folder gives an empty list.
shopt -s nullglob
test_files=( "$folder"/test_*.py )
shopt -u nullglob

if [ "${#test_files[@]}" -eq 0 ]; then
    printf 'error: no test_*.py files found in %s\n' "$folder" >&2
    exit 2
fi

passed=0
failed=0
failed_names=()

# No "set -e" here on purpose: one failing file mustn't stop the rest.
for test_file in "${test_files[@]}"; do
    base_name="$(basename -- "$test_file")"
    module_name="${base_name%.py}"
    printf '== %s ==\n' "$base_name"
    ( cd -- "$folder" && "$python_bin" -m unittest -v "$module_name" )
    status="$?"
    if [ "$status" -eq 0 ]; then
        printf 'PASS: %s\n' "$base_name"
        passed=$((passed + 1))
    else
        printf 'FAIL: %s (exit %s)\n' "$base_name" "$status"
        failed=$((failed + 1))
        failed_names+=( "$base_name" )
    fi
done

total=$((passed + failed))
printf 'Summary: %s passed, %s failed, %s total\n' "$passed" "$failed" "$total"

if [ "$failed" -ne 0 ]; then
    printf 'Failed files: %s\n' "${failed_names[*]}"
    exit 1
fi

exit 0
