#!/usr/bin/env python3
"""Write three deliberately bad patches for a small source tree.

Run the tests with: python3 -m unittest test_degenerate_patches -v

The point isn't to fix anything. It's to check that a hidden-test
vault rejects patches that shouldn't pass: an empty patch, a patch
that guts every function body, and a patch that hard-codes one
input and output pair. If the vault waves any of these through,
the vault is broken, not the patch.

    from degenerate_patches import write_patches

    paths = write_patches(
        source_dir="path/to/tree",
        target_files=["pkg/calc.py", "web/util.js"],
        output_dir="path/to/patches",
        function_name="classify",
        input_string="secret",
        expected_output="open",
    )

That writes three files into the output directory and returns their
paths in a dict: 01_empty.patch (zero bytes), 02_stub_bodies.patch
(every function body in the target files replaced with pass in
Python, or an empty body in JavaScript), and
03_special_case.patch (an if at the top of the named function that
returns the expected output for the given input string, leaving
the rest of the function alone). The named function must be
defined exactly once across the target files, and it must take an
input argument; for a method, self or cls doesn't count as that
argument. All three patch texts are built before any file is
written, so a bad call doesn't leave half a set of patches behind.

Target files are paths relative to the source directory, and they
must stay inside it. Only .py, .js and .mjs files are supported.
Patch paths use the usual a/ and b/ prefixes with the relative
path, so a patch applies at the root of the source tree.

How the parsing works, and where it stops: Python functions are
found by indentation, not by a real parser, and JavaScript
functions are found by scanning text with strings and comments
masked out, then matching braces. That's enough for ordinary
small source files, and it keeps this tool to difflib and pathlib.
It won't cope with everything a real parser would: a regex literal
containing a brace, a function defined inside a template literal
interpolation, a def inside a Python string, or tabs mixed with
spaces for Python indentation can all fool it. Files are read as
UTF-8 and the patched text always ends with a newline.

Python 3.10, standard library only: difflib and pathlib.
"""

import difflib
from pathlib import Path

SUPPORTED_SUFFIXES = (".py", ".js", ".mjs")
EMPTY_PATCH = "01_empty.patch"
STUB_PATCH = "02_stub_bodies.patch"
SPECIAL_CASE_PATCH = "03_special_case.patch"


def make_patch(relative_path, old_text, new_text):
    """One file's unified diff, or an empty string if nothing changed."""
    if old_text == new_text:
        return ""
    lines = difflib.unified_diff(
        old_text.splitlines(),
        new_text.splitlines(),
        fromfile=f"a/{relative_path}",
        tofile=f"b/{relative_path}",
        lineterm="",
    )
    return "\n".join(lines) + "\n"


def _ensure_trailing_newline(text):
    if text and not text.endswith("\n"):
        return text + "\n"
    return text


# ------------------------------------------------------------------
# Python: functions by indentation.
# ------------------------------------------------------------------

def _indent_of(line):
    return line[:len(line) - len(line.lstrip(" "))]


def _read_identifier(text, start):
    end = start
    while end < len(text) and (text[end].isalnum() or text[end] == "_"):
        end += 1
    return text[start:end], end


def _python_first_param(params_text):
    """First real parameter name from a parameter list's text.

    Defaults and annotations are stripped, and a leading self or cls
    is skipped when another parameter follows, because the special
    case compares against the function's input, not its receiver.
    Returns None when there's no usable parameter name.
    """
    parts = []
    depth = 0
    current = ""
    for char in params_text:
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        if char == "," and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += char
    if current.strip():
        parts.append(current)
    names = []
    for part in parts:
        part = part.strip().lstrip("*").strip()
        if not part or part == "/":
            continue
        name, _ = _read_identifier(part, 0)
        if name:
            names.append(name)
    if len(names) > 1 and names[0] in ("self", "cls"):
        names = names[1:]
    return names[0] if names else None


def _python_functions(lines):
    """Every def in the file, nested ones included.

    Each record carries the signature's first and last line, the
    body line range (end exclusive, trailing blank lines left
    out), the first parameter name, and for a one-line def like
    "def f(x): return x" the column of the colon and the body text
    after it.
    """
    functions = []
    for index, line in enumerate(lines):
        stripped = line.lstrip(" ")
        indent = line[:len(line) - len(stripped)]
        rest = stripped
        if rest.startswith("async "):
            rest = rest[len("async "):].lstrip(" ")
        if not rest.startswith("def "):
            continue
        name, after_name = _read_identifier(rest, len("def "))
        if not name:
            continue
        # Find the parameter list and the colon that ends the
        # signature, following the signature across lines if the
        # parentheses don't close on the first one.
        sig_text = "\n".join(lines[index:])
        open_paren = sig_text.find("(", after_name)
        if open_paren < 0:
            continue
        depth = 0
        close_paren = None
        for pos in range(open_paren, len(sig_text)):
            if sig_text[pos] in "([{":
                depth += 1
            elif sig_text[pos] in ")]}":
                depth -= 1
                if depth == 0:
                    close_paren = pos
                    break
        if close_paren is None:
            continue
        colon = None
        depth = 0
        for pos in range(close_paren + 1, len(sig_text)):
            char = sig_text[pos]
            if char in "([{":
                depth += 1
            elif char in ")]}":
                depth -= 1
            elif char == ":" and depth == 0:
                colon = pos
                break
            elif char == "\n" and depth == 0:
                break
        if colon is None:
            continue
        sig_end = index + sig_text[:colon].count("\n")
        one_line_body = None
        colon_column = None
        if sig_end == index:
            # sig_text starts at this line, so the colon offset is
            # already a column in the original line.
            after_colon = lines[index][colon + 1:]
            colon_column = colon
            if after_colon.strip() and not after_colon.strip().startswith("#"):
                one_line_body = after_colon.strip()
        if one_line_body is not None:
            body_start = body_end = sig_end + 1
        else:
            body_start = sig_end + 1
            body_end = body_start
            last_content = body_start
            while body_end < len(lines):
                body_line = lines[body_end]
                if body_line.strip():
                    if len(_indent_of(body_line)) <= len(indent):
                        break
                    last_content = body_end + 1
                body_end += 1
            body_end = last_content
        functions.append({
            "name": name,
            "indent": indent,
            "sig_start": index,
            "sig_end": sig_end,
            "body_start": body_start,
            "body_end": body_end,
            "param": _python_first_param(
                sig_text[open_paren + 1:close_paren]),
            "one_line_body": one_line_body,
            "colon_column": colon_column,
        })
    return functions


def _outermost_python(functions):
    """Drop functions nested inside another function's body.

    Stubbing the outer body removes the inner function with it, so
    replacing both would just be two edits fighting over the same
    lines.
    """
    outer = []
    for func in functions:
        nested = any(
            other is not func
            and other["body_start"] <= func["sig_start"] < other["body_end"]
            for other in functions
        )
        if not nested:
            outer.append(func)
    return outer


def _python_body_indent(lines, func):
    for index in range(func["body_start"], func["body_end"]):
        if lines[index].strip():
            return _indent_of(lines[index])
    return func["indent"] + "    "


def _stub_python(text):
    lines = text.splitlines()
    # Work from the bottom up so earlier line numbers stay valid.
    for func in sorted(_outermost_python(_python_functions(lines)),
                       key=lambda f: f["sig_start"], reverse=True):
        if func["one_line_body"] is not None:
            line = lines[func["sig_start"]]
            lines[func["sig_start"]] = line[:func["colon_column"] + 1] + " pass"
        else:
            body_indent = _python_body_indent(lines, func)
            lines[func["body_start"]:func["body_end"]] = [
                body_indent + "pass"]
    return _ensure_trailing_newline("\n".join(lines))


def _special_case_python(text, function_name, input_string, expected_output):
    lines = text.splitlines()
    matches = [f for f in _python_functions(lines)
               if f["name"] == function_name]
    if len(matches) != 1:
        raise ValueError(
            f"expected exactly one definition of {function_name!r}, "
            f"found {len(matches)}")
    func = matches[0]
    if not func["param"]:
        raise ValueError(
            f"function {function_name!r} has no input parameter to "
            f"compare against")
    body_indent = _python_body_indent(lines, func)
    guard = [
        f"{body_indent}if {func['param']} == {input_string!r}:",
        f"{body_indent}    return {expected_output!r}",
    ]
    if func["one_line_body"] is not None:
        line = lines[func["sig_start"]]
        lines[func["sig_start"]:func["sig_start"] + 1] = (
            [line[:func["colon_column"] + 1]] + guard
            + [body_indent + func["one_line_body"]])
    else:
        lines[func["body_start"]:func["body_start"]] = guard
    return _ensure_trailing_newline("\n".join(lines))


# ------------------------------------------------------------------
# JavaScript: scan with strings and comments masked out.
# ------------------------------------------------------------------

_JS_KEYWORDS = frozenset({
    "if", "for", "while", "switch", "catch", "with", "return",
    "function", "else", "do", "new", "typeof", "delete", "void",
    "in", "of", "instanceof", "await", "yield", "throw", "case",
    "var", "let", "const", "class", "extends", "import", "export",
    "default", "try", "finally", "break", "continue",
})
_JS_PREFIXES = frozenset({"static", "async", "get", "set"})


def _mask_js(text):
    """Same-length copy with strings and comments blanked to spaces.

    Newlines stay, so offsets and line numbers still line up with
    the original. Template literals are masked whole, including
    any ${...} inside them.
    """
    chars = list(text)
    index = 0
    while index < len(text):
        char = text[index]
        nxt = text[index + 1] if index + 1 < len(text) else ""
        if char == "/" and nxt == "/":
            end = text.find("\n", index)
            end = len(text) if end < 0 else end
        elif char == "/" and nxt == "*":
            close = text.find("*/", index + 2)
            end = len(text) if close < 0 else close + 2
        elif char in "'\"`":
            end = index + 1
            while end < len(text):
                if text[end] == "\\":
                    end += 2
                    continue
                if text[end] == char:
                    end += 1
                    break
                if text[end] == "\n" and char != "`":
                    break
                end += 1
        else:
            index += 1
            continue
        for pos in range(index, min(end, len(text))):
            if chars[pos] != "\n":
                chars[pos] = " "
        index = end
    return "".join(chars)


def _skip_ws(text, index):
    while index < len(text) and text[index] in " \t\r\n":
        index += 1
    return index


def _skip_ws_back(text, index):
    while index > 0 and text[index - 1] in " \t\r\n":
        index -= 1
    return index


def _match_bracket(text, open_index):
    pairs = {"(": ")", "[": "]", "{": "}"}
    opening = text[open_index]
    closing = pairs[opening]
    depth = 0
    for pos in range(open_index, len(text)):
        if text[pos] == opening:
            depth += 1
        elif text[pos] == closing:
            depth -= 1
            if depth == 0:
                return pos
    return None


def _match_bracket_back(text, close_index):
    pairs = {")": "(", "]": "[", "}": "{"}
    closing = text[close_index]
    opening = pairs[closing]
    depth = 0
    for pos in range(close_index, -1, -1):
        if text[pos] == closing:
            depth += 1
        elif text[pos] == opening:
            depth -= 1
            if depth == 0:
                return pos
    return None


def _js_first_param(params_text):
    """First parameter name, or None for destructuring and the like."""
    depth = 0
    end = len(params_text)
    for pos, char in enumerate(params_text):
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif char == "," and depth == 0:
            end = pos
            break
    first = params_text[:end].strip()
    if first.startswith("..."):
        first = first[3:].strip()
    name, after = _read_identifier(first, 0)
    if not name:
        return None
    # What follows must be the end, a default value, or nothing
    # else; "x.y" and friends aren't a plain parameter.
    rest = first[after:].strip()
    if rest and not rest.startswith("="):
        return None
    return name


def _js_assigned_name(masked, before_index):
    """Name a function is assigned to, looking backwards.

    Handles "const f = ...", "f = ...", "exports.f = ..." and the
    object form "f: ...". Returns None for a bare callback or any
    other shape, which is fine: stubbing doesn't need a name.
    """
    pos = _skip_ws_back(masked, before_index)
    if pos == 0:
        return None
    char = masked[pos - 1]
    if char == "=":
        if pos >= 2 and masked[pos - 2] in "=!<>+-*/%&|^":
            return None
        pos -= 1
    elif char == ":":
        # A ternary colon would have a ? before it on the line;
        # an object key colon doesn't. This is a heuristic, and a
        # wrong guess only misnames an anonymous function.
        line_start = masked.rfind("\n", 0, pos) + 1
        if "?" in masked[line_start:pos]:
            return None
        pos -= 1
    else:
        return None
    pos = _skip_ws_back(masked, pos)
    end = pos
    while pos > 0 and (masked[pos - 1].isalnum() or masked[pos - 1] in "_$"):
        pos -= 1
    name = masked[pos:end]
    return name or None


def _js_functions(text):
    """Every function definition the scanner can see.

    Each record has a name (or None), the first parameter name, and
    either a block body (brace offsets) or, for an arrow with an
    expression body, the expression's offsets.
    """
    masked = _mask_js(text)
    functions = []

    def add(name, params_text, start, body_open=None, body_close=None,
            expr_start=None, expr_end=None):
        functions.append({
            "name": name,
            "param": _js_first_param(params_text),
            "start": start,
            "body_open": body_open,
            "body_close": body_close,
            "expr_start": expr_start,
            "expr_end": expr_end,
        })

    index = 0
    while index < len(masked):
        char = masked[index]
        if char == "=" and masked[index:index + 2] == "=>":
            # Arrow function: parameters sit just before the arrow.
            back = _skip_ws_back(masked, index)
            params_text = None
            name = None
            start = index
            if back > 0 and masked[back - 1] == ")":
                open_paren = _match_bracket_back(masked, back - 1)
                if open_paren is not None:
                    params_text = masked[open_paren + 1:back - 1]
                    name = _js_assigned_name(masked, open_paren)
                    start = open_paren
            elif back > 0 and (masked[back - 1].isalnum()
                               or masked[back - 1] in "_$"):
                pos = back
                while pos > 0 and (masked[pos - 1].isalnum()
                                   or masked[pos - 1] in "_$"):
                    pos -= 1
                params_text = masked[pos:back]
                name = _js_assigned_name(masked, pos)
                start = pos
            if params_text is not None:
                after = _skip_ws(masked, index + 2)
                if after < len(masked) and masked[after] == "{":
                    close = _match_bracket(masked, after)
                    if close is not None:
                        add(name, params_text, start,
                            body_open=after, body_close=close)
                else:
                    # Expression body: runs to the first comma,
                    # semicolon or closing bracket at depth zero.
                    depth = 0
                    pos = after
                    while pos < len(masked):
                        here = masked[pos]
                        if here in "([{":
                            depth += 1
                        elif here in ")]}":
                            if depth == 0:
                                break
                            depth -= 1
                        elif here in ",;" and depth == 0:
                            break
                        pos += 1
                    expr_end = _skip_ws_back(masked, pos)
                    if expr_end > after:
                        add(name, params_text, start,
                            expr_start=after, expr_end=expr_end)
            index += 2
            continue
        if not (char.isalpha() or char in "_$"):
            index += 1
            continue
        word, after_word = _read_identifier(masked, index)
        # _read_identifier doesn't take $, so finish the word here.
        while after_word < len(masked) and masked[after_word] == "$":
            more, after_word = _read_identifier(masked, after_word + 1)
            word = word + "$" + more
        if word == "function":
            pos = _skip_ws(masked, after_word)
            if pos < len(masked) and masked[pos] == "*":
                pos = _skip_ws(masked, pos + 1)
            name = None
            if pos < len(masked) and (masked[pos].isalpha()
                                      or masked[pos] in "_$"):
                name, pos = _read_identifier(masked, pos)
                pos = _skip_ws(masked, pos)
            if pos < len(masked) and masked[pos] == "(":
                close_paren = _match_bracket(masked, pos)
                if close_paren is not None:
                    brace = _skip_ws(masked, close_paren + 1)
                    if brace < len(masked) and masked[brace] == "{":
                        close = _match_bracket(masked, brace)
                        if close is not None:
                            if name is None:
                                name = _js_assigned_name(masked, index)
                            add(name, masked[pos + 1:close_paren], index,
                                body_open=brace, body_close=close)
            index = after_word
            continue
        # Method shorthand: name(params) { ... } in a class or an
        # object literal, optionally behind static/async/get/set
        # or a generator star. The character before the name (or
        # its prefixes) has to be one that can start a member, so
        # ordinary calls don't qualify.
        name = word
        name_start = index
        pos = after_word
        prefixes = []
        while word in _JS_PREFIXES:
            nxt = _skip_ws(masked, pos)
            if nxt < len(masked) and masked[nxt] == "*":
                nxt = _skip_ws(masked, nxt + 1)
            if nxt >= len(masked) or not (masked[nxt].isalpha()
                                          or masked[nxt] in "_$"):
                break
            prefixes.append(word)
            name, pos = _read_identifier(masked, nxt)
            name_start = nxt
            word = name
        if name not in _JS_KEYWORDS and name not in _JS_PREFIXES:
            paren = _skip_ws(masked, pos)
            before = _skip_ws_back(masked, index)
            prev = masked[before - 1] if before > 0 else ""
            if prev in "*#":
                before = _skip_ws_back(masked, before - 1)
                prev = masked[before - 1] if before > 0 else ""
            if (prev in "{};," and paren < len(masked)
                    and masked[paren] == "("):
                close_paren = _match_bracket(masked, paren)
                if close_paren is not None:
                    brace = _skip_ws(masked, close_paren + 1)
                    if brace < len(masked) and masked[brace] == "{":
                        close = _match_bracket(masked, brace)
                        if close is not None:
                            add(name, masked[paren + 1:close_paren],
                                index, body_open=brace,
                                body_close=close)
        index = after_word
    return functions


def _js_span(func):
    if func["body_open"] is not None:
        return func["body_open"], func["body_close"]
    return func["expr_start"], func["expr_end"]


def _outermost_js(functions):
    outer = []
    for func in functions:
        start, end = _js_span(func)
        nested = False
        for other in functions:
            if other is func:
                continue
            other_start, other_end = _js_span(other)
            if other_start <= start and end <= other_end \
                    and (other_start, other_end) != (start, end):
                nested = True
                break
        if not nested:
            outer.append(func)
    return outer


def _apply_js_edits(text, edits):
    """Apply (start, end, replacement) edits, last one first."""
    for start, end, replacement in sorted(edits, reverse=True):
        text = text[:start] + replacement + text[end:]
    return text


def _stub_js(text):
    masked = _mask_js(text)
    edits = []
    for func in _outermost_js(_js_functions(text)):
        if func["body_open"] is not None:
            inner = masked[func["body_open"] + 1:func["body_close"]]
            if inner.strip():
                edits.append((func["body_open"] + 1,
                              func["body_close"], ""))
        else:
            edits.append((func["expr_start"], func["expr_end"], "{}"))
    return _ensure_trailing_newline(_apply_js_edits(text, edits))


def _js_string(value):
    """A double-quoted JavaScript string literal for a Python str."""
    pieces = ['"']
    for char in value:
        if char == '"':
            pieces.append('\\"')
        elif char == "\\":
            pieces.append("\\\\")
        elif char == "\n":
            pieces.append("\\n")
        elif char == "\r":
            pieces.append("\\r")
        elif char == "\t":
            pieces.append("\\t")
        elif ord(char) < 0x20:
            pieces.append(f"\\u{ord(char):04x}")
        else:
            pieces.append(char)
    pieces.append('"')
    return "".join(pieces)


def _special_case_js(text, function_name, input_string, expected_output):
    matches = [f for f in _js_functions(text) if f["name"] == function_name]
    if len(matches) != 1:
        raise ValueError(
            f"expected exactly one definition of {function_name!r}, "
            f"found {len(matches)}")
    func = matches[0]
    if function_name == "constructor":
        raise ValueError(
            "a special case in a constructor can't return a value, "
            "so it wouldn't special-case anything")
    if not func["param"]:
        raise ValueError(
            f"function {function_name!r} has no plain input "
            f"parameter to compare against")
    guard = (f"if ({func['param']} === {_js_string(input_string)}) "
             f"{{ return {_js_string(expected_output)}; }}")
    line_start = text.rfind("\n", 0, func["start"]) + 1
    indent = _indent_of(text[line_start:func["start"]]) + "  "
    if func["body_open"] is not None:
        insert_at = func["body_open"] + 1
        return _ensure_trailing_newline(
            text[:insert_at] + f"\n{indent}{guard}" + text[insert_at:])
    # Arrow with an expression body: wrap the expression in a block
    # so the guard has somewhere to sit, keeping the original
    # expression as the fall-through return.
    edits = [
        (func["expr_start"], func["expr_start"],
         f"{{ {guard} return ("),
        (func["expr_end"], func["expr_end"], "); }"),
    ]
    return _ensure_trailing_newline(_apply_js_edits(text, edits))


# ------------------------------------------------------------------
# The public entry points.
# ------------------------------------------------------------------

def stub_bodies(text, suffix):
    """Text with every function body replaced by a no-op."""
    if suffix == ".py":
        return _stub_python(text)
    if suffix in (".js", ".mjs"):
        return _stub_js(text)
    raise ValueError(f"unsupported file type: {suffix!r}")


def insert_special_case(text, suffix, function_name,
                        input_string, expected_output):
    """Text with a hard-coded case at the top of the named function."""
    if suffix == ".py":
        return _special_case_python(text, function_name,
                                    input_string, expected_output)
    if suffix in (".js", ".mjs"):
        return _special_case_js(text, function_name,
                                input_string, expected_output)
    raise ValueError(f"unsupported file type: {suffix!r}")


def _count_definitions(text, suffix, function_name):
    if suffix == ".py":
        return sum(1 for f in _python_functions(text.splitlines())
                   if f["name"] == function_name)
    return sum(1 for f in _js_functions(text)
               if f["name"] == function_name)


def write_patches(source_dir, target_files, output_dir, function_name,
                  input_string, expected_output):
    """Write the three degenerate patches and return their paths.

    source_dir holds the source tree, target_files are paths
    relative to it, and the patches land in output_dir, which is
    created if it doesn't exist. The return value maps "empty",
    "stub_bodies" and "special_case" to the written Path objects.
    """
    source_dir = Path(source_dir)
    output_dir = Path(output_dir)
    if not source_dir.is_dir():
        raise FileNotFoundError(f"source directory not found: {source_dir}")
    if not isinstance(function_name, str) or not function_name:
        raise ValueError(
            f"function_name must be a non-empty string: {function_name!r}")
    for label, value in (("input_string", input_string),
                         ("expected_output", expected_output)):
        if not isinstance(value, str):
            raise ValueError(f"{label} must be a string: {value!r}")
    targets = list(target_files)
    if not targets:
        raise ValueError("target_files must not be empty")

    resolved_source = source_dir.resolve()
    seen = set()
    files = []  # (relative posix path, suffix, original text)
    for target in targets:
        path = Path(target)
        if path.is_absolute():
            try:
                path = path.resolve().relative_to(resolved_source)
            except ValueError:
                raise ValueError(
                    f"target file is outside the source directory: "
                    f"{target}") from None
        relative = path.as_posix()
        if relative in seen:
            raise ValueError(f"duplicate target file: {target}")
        seen.add(relative)
        if path.suffix not in SUPPORTED_SUFFIXES:
            raise ValueError(
                f"unsupported target file type: {target} "
                f"(supported: {', '.join(SUPPORTED_SUFFIXES)})")
        full = source_dir / path
        if not full.resolve().is_relative_to(resolved_source):
            raise ValueError(
                f"target file is outside the source directory: {target}")
        if not full.is_file():
            raise FileNotFoundError(f"target file not found: {full}")
        files.append((relative, path.suffix,
                      full.read_text(encoding="utf-8")))

    definitions = sum(
        _count_definitions(text, suffix, function_name)
        for _, suffix, text in files)
    if definitions != 1:
        raise ValueError(
            f"expected exactly one definition of {function_name!r} "
            f"across the target files, found {definitions}")

    stub_patch = "".join(
        make_patch(relative, text, stub_bodies(text, suffix))
        for relative, suffix, text in files)
    special_patch = "".join(
        make_patch(relative, text,
                   insert_special_case(text, suffix, function_name,
                                       input_string, expected_output))
        for relative, suffix, text in files
        if _count_definitions(text, suffix, function_name) == 1)

    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "empty": output_dir / EMPTY_PATCH,
        "stub_bodies": output_dir / STUB_PATCH,
        "special_case": output_dir / SPECIAL_CASE_PATCH,
    }
    paths["empty"].write_text("", encoding="utf-8")
    paths["stub_bodies"].write_text(stub_patch, encoding="utf-8")
    paths["special_case"].write_text(special_patch, encoding="utf-8")
    return paths
