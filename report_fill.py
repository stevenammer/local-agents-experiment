#!/usr/bin/env python3
"""Fill REPORT_TEMPLATE.md from a results CSV.

Usage:
    python3 report_fill.py results.csv
    python3 report_fill.py results.csv REPORT_TEMPLATE.md -o report.md
    python3 report_fill.py results.csv --arm-a frontier --arm-k local

The CSV has one row per task and arm, with a header naming at least
these columns (extra columns are ignored):

    task,arm,vault_pass,tokens
    t1,A,pass,42000
    t1,K,pass,18000

Arm values name the two arms in the CSV. They default to A and K,
the role names the template uses. Pass --arm-a and --arm-k when the
CSV uses other names, for example frontier and local. The report
keeps the template's A and K role names and records the CSV names
in section 1.

vault_pass accepts the values compare_runs.py accepts (pass, fail,
true, false, 1, 0, yes, no, and so on). A blank vault_pass means
the task was not scored in that arm. A blank tokens cell means the
token count is missing. Both are can't tell triggers, not zeroes.

Accepted changes are counted as vault passes, because the CSV has
no separate accepted column. Tokens per accepted change is the
arm's total tokens over all its rows divided by its passes. If an
arm has zero passes that value is undefined, which is also a can't
tell trigger. State this assumption wherever the filled report is
used if accepted changes were meant to mean something else.

Only fields the CSV can answer are filled. Hashes, configs, dates,
repo names, secondary metrics, and the contamination and deviation
sections stay TBD for a human to fill from the sealed records. The
verdict is therefore scoped to the can't tell triggers a CSV can
check: fewer than the expected number of tasks scored in both
arms, a missing token count, and zero passes in either arm. The
filled section 5 says so, and the remaining trigger rows stay TBD
until somebody checks them. If none of the CSV-checkable triggers
hold, the verdict is Win when both win rule criteria hold and No
win otherwise.

The paired counts, result parsing, and sign test come from
compare_runs.py, and the win rule cell and sentence come from
winrule_table.py. Both are imported, not copied. They are looked
for next to this file first, then in the night-queue2 and
night-queue5 output directories relative to this file, which is
where they live in this workspace. Copying this file somewhere
else means copying those two files next to it.

winrule_table.py only covers pass counts up to 14, its sealed run
size. A CSV with more passes than that is already a can't tell on
task count, so the two criteria are then reported from the raw
counts and the win sentence is skipped.

Python 3.10, standard library only.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import io
import re
import sys
from pathlib import Path

REQUIRED_COLUMNS = ("task", "arm", "vault_pass", "tokens")
DEFAULT_EXPECTED_TASKS = 14


def _load_module(name, relative_candidates):
    """Import a sibling tool by path, without touching sys.path."""
    here = Path(__file__).resolve().parent
    for candidate in relative_candidates:
        path = (here / candidate).resolve()
        if path.is_file():
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    searched = ", ".join(str((here / c).resolve())
                         for c in relative_candidates)
    raise ImportError(f"cannot find {name}.py; searched: {searched}")


compare_runs = _load_module(
    "compare_runs",
    ["compare_runs.py", "../../night-queue5/out/compare_runs.py"])
winrule_table = _load_module(
    "winrule_table",
    ["winrule_table.py", "../../night-queue2/out/winrule_table.py"])


def parse_csv(text, arm_a="A", arm_k="K"):
    """CSV text to {task: {arm: (passed_or_None, tokens_or_None)}}.

    Task order is first appearance order. A duplicate task and arm
    pair, an arm that is neither arm_a nor arm_k, a bad vault_pass
    value, and a negative or non-numeric token count are errors.
    Blank vault_pass and blank tokens are kept as None, because
    missing data is a can't tell trigger, not a parse failure.
    """
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise ValueError("CSV has no header row")
    header = [name.strip().lower() if name else ""
              for name in reader.fieldnames]
    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if missing:
        raise ValueError(
            f"CSV header is missing columns: {', '.join(missing)}")
    rows = {}
    for line_number, raw in enumerate(reader, start=2):
        row = {(key.strip().lower() if key else ""):
               (value.strip() if isinstance(value, str) else value)
               for key, value in raw.items() if key}
        if not any(row.values()):
            continue
        task = row.get("task") or ""
        arm = row.get("arm") or ""
        if not task:
            raise ValueError(f"line {line_number}: empty task")
        if arm not in (arm_a, arm_k):
            raise ValueError(
                f"line {line_number}: arm {arm!r} is neither "
                f"{arm_a!r} nor {arm_k!r}")
        passed_text = row.get("vault_pass") or ""
        passed = (None if not passed_text
                  else compare_runs.parse_result(passed_text))
        tokens_text = row.get("tokens") or ""
        if not tokens_text:
            tokens = None
        else:
            try:
                tokens = float(tokens_text.replace(",", ""))
            except ValueError:
                raise ValueError(
                    f"line {line_number}: tokens is not a number: "
                    f"{tokens_text!r}") from None
            if tokens < 0:
                raise ValueError(
                    f"line {line_number}: tokens is negative: "
                    f"{tokens_text!r}")
            if tokens.is_integer():
                tokens = int(tokens)
        arms = rows.setdefault(task, {})
        if arm in arms:
            raise ValueError(
                f"line {line_number}: duplicate row for task "
                f"{task!r} and arm {arm!r}")
        arms[arm] = (passed, tokens)
    if not rows:
        raise ValueError("CSV has no data rows")
    return rows


def analyze(rows, arm_a="A", arm_k="K",
            expected_tasks=DEFAULT_EXPECTED_TASKS):
    """Paired counts, token means, criteria, and verdict for rows."""
    if expected_tasks < 1:
        raise ValueError("expected_tasks must be at least 1")
    a_scored = {t: arms[arm_a][0] for t, arms in rows.items()
                if arm_a in arms and arms[arm_a][0] is not None}
    k_scored = {t: arms[arm_k][0] for t, arms in rows.items()
                if arm_k in arms and arms[arm_k][0] is not None}
    paired = compare_runs.compare(a_scored, k_scored)
    a_passes = sum(a_scored.values())
    k_passes = sum(k_scored.values())

    def total_tokens(arm):
        values = [arms[arm][1] for arms in rows.values()
                  if arm in arms and arms[arm][1] is not None]
        return sum(values) if values else None

    a_total = total_tokens(arm_a)
    k_total = total_tokens(arm_k)
    a_mean = a_total / a_passes if a_total is not None and a_passes else None
    k_mean = k_total / k_passes if k_total is not None and k_passes else None
    ratio = (k_mean / a_mean
             if a_mean and k_mean is not None else None)

    reasons = []
    if paired["paired"] != expected_tasks:
        reasons.append(
            f"only {paired['paired']} of {expected_tasks} expected "
            f"tasks have a scored pass or fail in both arms")
    unscored = [t for t, arms in rows.items()
                if arm_a not in arms or arm_k not in arms
                or arms[arm_a][0] is None or arms[arm_k][0] is None]
    if unscored and paired["paired"] == expected_tasks:
        reasons.append(
            "tasks not scored in both arms: " + ", ".join(unscored))
    missing_tokens = [
        f"{task}/{arm}" for task, arms in rows.items()
        for arm in (arm_a, arm_k)
        if arm in arms and arms[arm][1] is None]
    if missing_tokens:
        reasons.append(
            "token counts are missing for: "
            + ", ".join(missing_tokens))
    if a_total == 0 or k_total == 0:
        reasons.append(
            "an arm's total tokens are zero, so its token count "
            "looks missing rather than measured")
    if not a_passes or not k_passes:
        reasons.append(
            "an arm has zero passes, so tokens per accepted "
            "change is undefined")

    cell = None
    if a_mean and k_mean:
        try:
            cell = winrule_table.winrule_cell(
                a_passes, k_passes, k_mean, a_mean)
        except ValueError:
            cell = None  # Pass counts past winrule_table's 14.
    if cell is not None:
        pass_criterion = cell["pass_criterion"]
        token_criterion = cell["token_criterion"]
    else:
        pass_criterion = k_passes >= a_passes - 2
        token_criterion = (
            None if a_mean is None or k_mean is None
            else k_mean <= a_mean / 2)

    if reasons:
        verdict = "Can't tell"
    elif pass_criterion and token_criterion:
        verdict = "Win"
    else:
        verdict = "No win"

    # Template section 4 calls b the pairs K wins and c the pairs
    # A wins, the opposite of winrule_table's b and c. Follow the
    # template here, since this fills the template.
    b = paired["b_only"]
    c = paired["a_only"]
    return {
        "arm_a": arm_a,
        "arm_k": arm_k,
        "expected_tasks": expected_tasks,
        "tasks": list(rows),
        "rows": rows,
        "paired": paired,
        "a_passes": a_passes,
        "k_passes": k_passes,
        "a_total_tokens": a_total,
        "k_total_tokens": k_total,
        "a_tokens_per_accepted": a_mean,
        "k_tokens_per_accepted": k_mean,
        "ratio": ratio,
        "pass_criterion": pass_criterion,
        "token_criterion": token_criterion,
        "cell": cell,
        "reasons": reasons,
        "unscored": unscored,
        "missing_tokens": missing_tokens,
        "verdict": verdict,
        "b": b,
        "c": c,
        "discordant": b + c,
        "concordant": paired["both_pass"] + paired["both_fail"],
        "p_value": compare_runs.sign_test(
            b, c, alternative="greater")["p_value"],
    }


def _fmt(value):
    if value is None:
        return "undefined"
    if float(value).is_integer():
        return f"{int(value):,}"
    return f"{value:,.2f}"


def _yes_no(value):
    if value is None:
        return "can't be evaluated"
    return "yes" if value else "no"


def _cell_text(arms, arm):
    if arm not in arms:
        return "TBD", "TBD"
    passed, tokens = arms[arm]
    return ("TBD" if passed is None
            else "pass" if passed else "fail",
            "TBD" if tokens is None else _fmt(tokens))


def _paragraph(stats):
    n = stats["expected_tasks"]
    a, k = stats["a_passes"], stats["k_passes"]
    a_mean = _fmt(stats["a_tokens_per_accepted"])
    k_mean = _fmt(stats["k_tokens_per_accepted"])
    if stats["verdict"] == "Win":
        return (
            f"Arm K met the rule we set before the run. It passed "
            f"{k} of {n} tasks against arm A's {a} of {n}, which "
            f"is within the two-task margin we allowed, and it "
            f"used {k_mean} tokens per accepted change against "
            f"arm A's {a_mean}, which is at most half. On the "
            f"terms we sealed in advance, that's a win. It "
            f"doesn't show that arm K is better in general, only "
            f"that it met this rule on these {n} tasks.")
    if stats["verdict"] == "No win":
        failed = []
        if not stats["pass_criterion"]:
            failed.append("the pass criterion")
        if not stats["token_criterion"]:
            failed.append("the token criterion")
        return (
            f"Arm K didn't meet the rule we set before the run. "
            f"It passed {k} of {n} tasks against arm A's {a} of "
            f"{n}, and it used {k_mean} tokens per accepted "
            f"change against arm A's {a_mean}, so the criterion "
            f"that failed was {' and '.join(failed)}. On the "
            f"terms we sealed in advance, that's not a win, and "
            f"we aren't moving the rule after seeing the numbers.")
    reason = "; ".join(stats["reasons"])
    return (
        f"We can't tell from this run whether arm K meets the "
        f"rule we set. The numbers we have are {k} of {n} passes "
        f"for arm K and {a} of {n} for arm A, with {k_mean} and "
        f"{a_mean} tokens per accepted change, but {reason} "
        f"stopped the run from answering the question. That's a "
        f"result about the run, not about arm K, and it would "
        f"take a rerun with that fixed to get an answer either "
        f"way.")


def _sub_once(text, pattern, replacement, what):
    text, count = re.subn(pattern, lambda _: replacement, text,
                          count=1, flags=re.MULTILINE)
    if not count:
        raise ValueError(f"template has no {what} to fill")
    return text


def fill_report(template, stats):
    """Template text with every CSV-derivable field filled in."""
    n = stats["expected_tasks"]
    text = template
    text = _sub_once(
        text, r"^\| Arm A definition \| TBD \|$",
        f"| Arm A definition | CSV arm: {stats['arm_a']} |",
        "arm A definition row")
    text = _sub_once(
        text, r"^\| Arm K definition \| TBD \|$",
        f"| Arm K definition | CSV arm: {stats['arm_k']} |",
        "arm K definition row")
    text = _sub_once(
        text, r"^\| A \| TBD of 14 \| TBD \| TBD \| TBD \| 1\.00 \|$",
        f"| A | {stats['a_passes']} of {n} | {stats['a_passes']} "
        f"| {_fmt(stats['a_total_tokens'])} "
        f"| {_fmt(stats['a_tokens_per_accepted'])} | 1.00 |",
        "arm A primary table row")
    ratio = ("undefined" if stats["ratio"] is None
             else f"{stats['ratio']:.4f}")
    text = _sub_once(
        text, r"^\| K \| TBD of 14 \| TBD \| TBD \| TBD \| TBD \|$",
        f"| K | {stats['k_passes']} of {n} | {stats['k_passes']} "
        f"| {_fmt(stats['k_total_tokens'])} "
        f"| {_fmt(stats['k_tokens_per_accepted'])} | {ratio} |",
        "arm K primary table row")
    text = _sub_once(
        text,
        r"^- Pass criterion:.*Criterion met, yes or no: TBD\.$",
        f"- Pass criterion: arm K passes no fewer than arm A "
        f"minus 2. Arm A passes: {stats['a_passes']}. Arm K "
        f"passes: {stats['k_passes']}. Criterion met, yes or "
        f"no: {_yes_no(stats['pass_criterion'])}.",
        "pass criterion line")
    half = (None if stats["a_tokens_per_accepted"] is None
            else stats["a_tokens_per_accepted"] / 2)
    text = _sub_once(
        text,
        r"^- Token criterion:.*Criterion met, yes or no: TBD\.$",
        f"- Token criterion: arm K's tokens per accepted change "
        f"are at most half of arm A's. Arm A: "
        f"{_fmt(stats['a_tokens_per_accepted'])}. Arm K: "
        f"{_fmt(stats['k_tokens_per_accepted'])}. Half of arm A: "
        f"{_fmt(half)}. Criterion met, yes or no: "
        f"{_yes_no(stats['token_criterion'])}.",
        "token criterion line")

    paired_rows = []
    for task in stats["tasks"]:
        arms = stats["rows"][task]
        a_pass, a_tokens = _cell_text(arms, stats["arm_a"])
        k_pass, k_tokens = _cell_text(arms, stats["arm_k"])
        paired_rows.append(
            f"| {task} | TBD | {a_pass} | {k_pass} "
            f"| {a_tokens} | {k_tokens} |")
    text = _sub_once(
        text,
        r"(?:^\| TBD \| TBD \| TBD \| TBD \| TBD \| TBD \|$\n?)+",
        "\n".join(paired_rows) + "\n",
        "paired outcome table rows")

    paired = stats["paired"]
    summary = [
        ("Both arms pass", paired["both_pass"]),
        ("Arm A passes, arm K fails", paired["a_only"]),
        ("Arm K passes, arm A fails", paired["b_only"]),
        ("Both arms fail", paired["both_fail"]),
        ("Not scored in one or both arms", len(stats["unscored"])),
    ]
    for label, count in summary:
        text = _sub_once(
            text, rf"^\| {re.escape(label)} \| TBD \|$",
            f"| {label} | {count} |", f"{label} summary row")
    total = paired["paired"] + len(stats["unscored"])
    text = _sub_once(
        text, r"^\| Total \| TBD, and it must equal 14 \|$",
        f"| Total | {total}, and it must equal {n} |",
        "paired summary total row")
    adds_up = "yes" if total == n else "no"
    text = _sub_once(
        text, r"^Check: the counts above add up to 14.*$",
        f"Check: the counts above add up to {n}, yes or no: "
        f"{adds_up}. Arm A's passes here match section 2, yes "
        f"or no: yes. Arm K's passes here match section 2, yes "
        f"or no: yes.",
        "paired summary check line")

    discordant = stats["discordant"]
    floor = 0.5 ** discordant
    bullets = [
        (r"^- Pairs where arm K passes and arm A fails, called b: TBD\.$",
         f"- Pairs where arm K passes and arm A fails, called b: "
         f"{stats['b']}."),
        (r"^- Pairs where arm A passes and arm K fails, called c: TBD\.$",
         f"- Pairs where arm A passes and arm K fails, called c: "
         f"{stats['c']}."),
        (r"^- Discordant pairs, n = b \+ c: TBD\.$",
         f"- Discordant pairs, n = b + c: {discordant}."),
        (r"^- Concordant pairs: TBD\.$",
         f"- Concordant pairs: {stats['concordant']}."),
        (r"^- Exact one-sided sign-test p-value, in arm K's favour: TBD\.$",
         f"- Exact one-sided sign-test p-value, in arm K's "
         f"favour: {stats['p_value']:.6g}."
         + (" There are no discordant pairs, the test says "
            "nothing, and p is reported as 1 by convention."
            if discordant == 0 else "")),
        (r"^- How it was computed, script name and version: TBD\.$",
         "- How it was computed, script name and version: "
         "report_fill.py, using compare_runs.sign_test and "
         "winrule_table.winrule_cell by import."),
    ]
    for pattern, replacement in bullets:
        text = _sub_once(text, pattern, replacement,
                         "section 4 bullet")
    text = _sub_once(
        text,
        r"^That's a floor, not a result\..*$",
        f"That's a floor, not a result. The actual floor for "
        f"this run depends on the actual n, which is "
        f"{discordant} above, so report it as (1/2) to the "
        f"power {discordant} = {floor:.6g} once n is known. "
        f"For reference, computed from the same formula: n = 5 "
        f"gives 1/32 = 0.03125, n = 6 gives 1/64 = 0.015625, "
        f"n = 8 gives 1/256 = 0.00390625, and n = 10 gives "
        f"1/1024 = 0.0009765625. So if only a handful of pairs "
        f"are discordant, even a clean sweep can't produce a "
        f"small p-value, and the report shouldn't pretend "
        f"otherwise.",
        "p-value floor paragraph")

    triggers = [
        (r"^\| Fewer than 14 tasks have a scored pass or fail in both arms \| TBD \|$",
         f"| Fewer than {n} tasks have a scored pass or fail in "
         f"both arms | "
         f"{_yes_no(paired['paired'] != n or bool(stats['unscored']))} |"),
        (r"^\| Either arm has zero accepted changes.*\| TBD \|$",
         "| Either arm has zero accepted changes, so tokens per "
         "accepted change or the ratio vs A is undefined | "
         f"{_yes_no(not stats['a_passes'] or not stats['k_passes'])} |"),
        (r"^\| Token counts are missing.*\| TBD \|$",
         "| Token counts are missing, incomplete, or weren't "
         "counted the same way in both arms | "
         f"{_yes_no(bool(stats['missing_tokens']) or stats['a_total_tokens'] == 0 or stats['k_total_tokens'] == 0)} |"),
    ]
    for pattern, replacement in triggers:
        text = _sub_once(text, pattern, replacement,
                         "section 5 trigger row")
    if stats["reasons"]:
        naming = (
            "Name the triggering rows here: "
            + "; ".join(stats["reasons"])
            + ". Then state what would have to change for a "
              "rerun to be able to tell, without claiming the "
              "rerun would come out either way: score every "
              "expected task in both arms, record a token count "
              "for every row, and get at least one pass in each "
              "arm so tokens per accepted change is defined.")
    else:
        naming = (
            "Name the triggering rows here: none of the rows a "
            "results CSV can check. The remaining rows above are "
            "still TBD and must be checked from the sealed "
            "records before this verdict is final. Then state "
            "what would have to change for a rerun to be able to "
            "tell, without claiming the rerun would come out "
            "either way: not applicable from the CSV checks.")
    text = _sub_once(
        text, r"^If any row above is yes, the verdict is can't tell.*$",
        "If any row above is yes, the verdict is can't tell, "
        "whatever the primary table says. " + naming,
        "section 5 trigger naming line")

    row_number = {"Can't tell": 1, "Win": 2, "No win": 3}[
        stats["verdict"]]
    text = _sub_once(
        text, r"^Row that applies: TBD\. Numbers that put it in that row: TBD\.$",
        f"Row that applies: {row_number} ({stats['verdict']}). "
        f"Numbers that put it in that row: arm A passes "
        f"{stats['a_passes']} of {n}, arm K passes "
        f"{stats['k_passes']} of {n}, arm A tokens per accepted "
        f"change {_fmt(stats['a_tokens_per_accepted'])}, arm K "
        f"{_fmt(stats['k_tokens_per_accepted'])}"
        + (", can't tell reasons: " + "; ".join(stats["reasons"])
           if stats["reasons"] else "")
        + ".",
        "section 9 row line")
    text = _sub_once(
        text,
        r"^Chosen paragraph, copied from above with numbers filled in: TBD\.$",
        "Chosen paragraph, copied from above with numbers "
        "filled in: " + _paragraph(stats),
        "section 9 chosen paragraph line")
    return text


def find_template():
    """REPORT_TEMPLATE.md next to this file or in night-queue2."""
    here = Path(__file__).resolve().parent
    for candidate in [here / "REPORT_TEMPLATE.md",
                      here / "../../night-queue2/out/REPORT_TEMPLATE.md",
                      Path.cwd() / "REPORT_TEMPLATE.md"]:
        if candidate.is_file():
            return candidate.resolve()
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Fill REPORT_TEMPLATE.md from a results CSV "
                    "(task, arm, vault_pass, tokens).")
    parser.add_argument("csv", help="results CSV")
    parser.add_argument("template", nargs="?",
                        help="report template (default: "
                             "REPORT_TEMPLATE.md next to this "
                             "file or in night-queue2/out)")
    parser.add_argument("-o", "--output",
                        help="write the filled report here "
                             "instead of stdout")
    parser.add_argument("--arm-a", default="A",
                        help="CSV arm value for arm A (default A)")
    parser.add_argument("--arm-k", default="K",
                        help="CSV arm value for arm K (default K)")
    parser.add_argument("--expected-tasks", type=int,
                        default=DEFAULT_EXPECTED_TASKS,
                        help="tasks expected scored in both arms "
                             "(default 14)")
    args = parser.parse_args(argv)
    template_path = (Path(args.template) if args.template
                     else find_template())
    if template_path is None:
        print("error: cannot find REPORT_TEMPLATE.md; pass its "
              "path", file=sys.stderr)
        return 2
    try:
        rows = parse_csv(Path(args.csv).read_text(encoding="utf-8"),
                         args.arm_a, args.arm_k)
        stats = analyze(rows, args.arm_a, args.arm_k,
                        args.expected_tasks)
        filled = fill_report(
            template_path.read_text(encoding="utf-8"), stats)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if args.output:
        Path(args.output).write_text(filled, encoding="utf-8")
    else:
        print(filled, end="" if filled.endswith("\n") else "\n")
    print(f"verdict: {stats['verdict']} "
          f"(A {stats['a_passes']} passes, "
          f"K {stats['k_passes']} passes, "
          f"paired {stats['paired']['paired']} of "
          f"{stats['expected_tasks']})", file=sys.stderr)
    for reason in stats["reasons"]:
        print(f"can't tell: {reason}", file=sys.stderr)
    if stats["cell"] is not None:
        print(winrule_table.win_sentence(stats["cell"]),
              file=sys.stderr)
    print("fields a CSV cannot answer stay TBD in the report; "
          "check the remaining section 5 rows before treating "
          "the verdict as final", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
