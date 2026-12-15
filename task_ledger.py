"""A ledger that puts each commit in at most one set.

The ledger is a JSON object mapping commit id to set name:
{"abc123": "dev", "def456": "sealed"}

Only the standard library is used. Python 3.10 or newer.
"""

import json
import os
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

VALID_SETS = frozenset(
    {"screening", "sealed", "longitudinal", "sealed-2", "dev", "training"}
)


class LedgerError(ValueError):
    """The ledger or a request against it is invalid."""


class OverlapError(LedgerError):
    """A commit already belongs to a different set."""


def _check_commit(commit: object) -> str:
    if not isinstance(commit, str) or not commit:
        raise LedgerError("commit id must be a non-empty string")
    return commit


def _check_set_name(set_name: object) -> str:
    if set_name not in VALID_SETS:
        raise LedgerError(f"unknown set: {set_name!r}")
    return set_name  # type: ignore[return-value]


class TaskLedger:
    """In-memory ledger. Use load and save for the JSON file."""

    def __init__(self, entries: Mapping[str, str] | None = None) -> None:
        self._entries: dict[str, str] = {}
        if entries is None:
            return
        if not isinstance(entries, Mapping):
            raise LedgerError("ledger must be a mapping of commit id to set name")
        for commit, set_name in entries.items():
            self.add(_check_commit(commit), _check_set_name(set_name))

    def __len__(self) -> int:
        return len(self._entries)

    def __contains__(self, commit: object) -> bool:
        return commit in self._entries

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, TaskLedger):
            return NotImplemented
        return self._entries == other._entries

    def get(self, commit: str) -> str | None:
        """Return the set a commit belongs to, or None if unassigned."""
        return self._entries.get(commit)

    def to_dict(self) -> dict[str, str]:
        """Return a copy of the commit to set mapping."""
        return dict(self._entries)

    def add(self, commit: str, set_name: str) -> bool:
        """Assign a commit to a set.

        Returns True if the commit was newly assigned, False if it was
        already in that set. Raises OverlapError if it is in another set.
        """
        commit = _check_commit(commit)
        set_name = _check_set_name(set_name)
        existing = self._entries.get(commit)
        if existing == set_name:
            return False
        if existing is not None:
            raise OverlapError(
                f"commit {commit!r} is already in set {existing!r}, "
                f"refusing to also add it to {set_name!r}"
            )
        self._entries[commit] = set_name
        return True

    @classmethod
    def load(cls, path: str | Path, *, missing_ok: bool = False) -> "TaskLedger":
        """Read a ledger from a JSON file.

        A missing file raises FileNotFoundError unless missing_ok is set,
        in which case an empty ledger is returned. A malformed file
        raises LedgerError.
        """
        path = Path(path)
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            if missing_ok:
                return cls()
            raise
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LedgerError(f"malformed ledger file: {path}") from exc
        if not isinstance(data, dict):
            raise LedgerError(f"malformed ledger file: {path}")
        try:
            return cls(data)
        except LedgerError as exc:
            raise LedgerError(f"malformed ledger file: {path}: {exc}") from exc

    def save(self, path: str | Path) -> None:
        """Write the ledger as JSON, replacing any existing file.

        The write goes to a temporary file in the same directory and is
        then renamed over the target, so a crash mid-write cannot leave
        a half-written ledger behind.
        """
        path = Path(path)
        text = json.dumps(self._entries, indent=2, sort_keys=True) + "\n"
        fd, tmp_name = tempfile.mkstemp(
            dir=str(path.parent), prefix=path.name + ".", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp:
                tmp.write(text)
            os.replace(tmp_name, path)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except FileNotFoundError:
                pass
            raise


def check_disjoint(sets: Mapping[str, Iterable[str]]) -> dict[str, list[str]]:
    """Report commits that appear in more than one set.

    Takes a mapping of set name to commit ids. Returns a mapping of
    each overlapping commit to the sorted list of sets containing it.
    An empty return value means the sets are disjoint. A commit listed
    twice in the same set is not an overlap.
    """
    if not isinstance(sets, Mapping):
        raise LedgerError("sets must be a mapping of set name to commit ids")
    seen: dict[str, list[str]] = {}
    for set_name, commits in sets.items():
        set_name = _check_set_name(set_name)
        if isinstance(commits, (str, bytes)) or not isinstance(commits, Iterable):
            raise LedgerError(f"set {set_name!r} must be an iterable of commit ids")
        for commit in set(commits):
            seen.setdefault(_check_commit(commit), []).append(set_name)
    return {
        commit: sorted(names) for commit, names in seen.items() if len(names) > 1
    }


def count_before_cutoff(
    commit_order: Sequence[str], cutoff_commits: Iterable[str]
) -> int:
    """Count commits strictly before the earliest cutoff commit.

    commit_order is first-parent history, oldest first. The return
    value is the count and nothing else: this function never prints
    or returns which commits are the cutoffs, and its error messages
    do not name them either.

    Raises LedgerError if no cutoff is given, if any cutoff is not in
    commit_order, or if commit_order contains a duplicate.
    """
    if isinstance(commit_order, (str, bytes)) or not isinstance(
        commit_order, Sequence
    ):
        raise LedgerError("commit_order must be a sequence of commit ids")
    if isinstance(cutoff_commits, (str, bytes)) or not isinstance(
        cutoff_commits, Iterable
    ):
        raise LedgerError("cutoff_commits must be an iterable of commit ids")

    cutoffs = set(cutoff_commits)
    if not cutoffs:
        raise LedgerError("at least one cutoff commit is required")
    for commit in cutoffs:
        if not isinstance(commit, str) or not commit:
            raise LedgerError("cutoff commit id must be a non-empty string")

    position: dict[str, int] = {}
    for index, commit in enumerate(commit_order):
        if not isinstance(commit, str) or not commit:
            raise LedgerError("commit id must be a non-empty string")
        if commit in position:
            raise LedgerError("commit_order contains a duplicate commit")
        position[commit] = index

    earliest = None
    for commit in cutoffs:
        index = position.get(commit)
        if index is None:
            raise LedgerError("unknown cutoff commit")
        if earliest is None or index < earliest:
            earliest = index
    # earliest is the index of the first cutoff, which is also the
    # number of commits strictly before it.
    return earliest  # type: ignore[return-value]
