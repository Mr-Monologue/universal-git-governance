"""Read-only scoped checks for user-maintained C code (Python 3.11+)."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


class Incomplete(Exception):
    """A required input or capability is unavailable."""


NOT_FUNCTIONS = {
    "if", "for", "while", "switch", "return", "sizeof", "alignof", "typeof",
    "_Alignof", "_Generic", "_Static_assert", "static_assert", "defined",
    "void", "int", "char", "short", "long", "float", "double", "signed",
    "unsigned", "struct", "union", "enum", "const", "volatile", "static",
    "inline", "extern", "typedef", "register", "_Bool", "bool",
}


def sources(root, inputs, excludes):
    def local(value):
        path = (root / value).resolve()
        if not path.is_relative_to(root):
            raise ValueError(f"outside project: {value}")
        return path

    excluded = [local(value) for value in excludes]
    found = set()

    def allowed(path):
        return (not path.is_symlink() and path.resolve() == path
                and not any(path.is_relative_to(x) for x in excluded))

    def visit(path):
        if not allowed(path):
            return
        if path.is_dir():
            for child in path.iterdir():
                visit(child)
        elif path.suffix.lower() in (".c", ".h") and path.is_file():
            found.add(path)

    for value in inputs:
        path = local(value)
        if not path.exists():
            raise Incomplete(f"missing input: {value}")
        visit(path)
    if not found:
        raise Incomplete("empty C/H scope")
    return sorted(found)


def command(argv, **kwargs):
    print("argv", json.dumps(list(map(str, argv)), ensure_ascii=False), flush=True)
    return subprocess.run(argv, capture_output=True, **kwargs)


def config_for(path, root):
    for directory in path.parents:
        for name in (".clang-format", "_clang-format"):
            candidate = directory / name
            if candidate.is_file():
                return candidate
        if directory == root:
            break
    return None


def formatting(tool, root, files):
    errors = []
    incomplete = []
    for path in files:
        config = config_for(path, root)
        if not config:
            incomplete.append(f"{path}:1 FORMAT_CONFIG: no covering project config")
            continue
        print(f"{path}: config={config} (project policy)")
        # stdin checks the explicit file even when a .clang-format-ignore is present.
        args = [tool, "--style=file", f"--assume-filename={path}"]
        style = command([*args, "--dump-config"], input=b"")
        if style.returncode:
            errors.append(style.stderr.decode(errors="replace"))
            continue
        for line in style.stdout.splitlines():
            if line.startswith((b"IndentWidth:", b"UseTab:", b"ColumnLimit:", b"BreakBeforeBraces:")):
                print(line.decode().strip())
        if re.search(rb"(?m)^DisableFormat:\s*true\b", style.stdout):
            incomplete.append(f"{path}:1 FORMAT_DISABLED in effective config")
            continue
        result = command([*args, "--dry-run", "--Werror"], input=path.read_bytes())
        if result.returncode:
            errors.append(f"{path}: FORMAT\n{result.stderr.decode(errors='replace')}")
    if incomplete:
        message = "\n".join(incomplete)
        if not errors:
            raise Incomplete(message)
        errors.append("NOT RUN: " + message)
    return errors


def content(node, xpath):
    return " ".join("".join(part.itertext()).strip() for part in node.findall(xpath)).strip()


def check_member(member):
    kind = member.get("kind")
    if kind not in {"function", "define", "typedef", "enum", "variable"}:
        return []
    if member.get("static") == "yes" and kind == "function":
        # Header-only inline functions can be public APIs.
        if member.get("inline") != "yes":
            return []
    errors = []
    brief = content(member, "briefdescription")
    if not brief and (kind == "function" or not content(member, "detaileddescription")):
        errors.append("DOC_PUBLIC: missing description")
    if kind == "function":
        params = {p.text for p in member.findall("param/declname")}
        for param in member.findall("param"):
            if not param.findtext("declname") and content(param, "type") not in {"void", "..."}:
                errors.append("DOC_PARAM: unnamed parameter requires a documented declaration")
        documented = {p.text for p in member.findall('.//parameterlist[@kind="param"]//parametername')}
        for item in member.findall('.//parameterlist[@kind="param"]/parameteritem'):
            if not content(item, "parameterdescription"):
                errors.append("DOC_PARAM: empty parameter description")
        if params != documented:
            errors.append(f"DOC_PARAM: missing={sorted(params-documented)} extra={sorted(documented-params)}")
        if content(member, "type").split()[-1:] != ["void"] and not (
                content(member, './/simplesect[@kind="return"]')
                or content(member, './/parameterlist[@kind="retval"]/parameteritem/parameterdescription')):
            errors.append("DOC_RETURN: missing return description")
    return errors


def file_header(path):
    # Inspect only leading comments, leaving C declarations to Doxygen.
    text = path.read_text(encoding="utf-8-sig")
    leading = re.match(r"(?:\s+|//[^\n]*|/\*[\s\S]*?\*/)*", text).group()
    for block in re.findall(r"/\*\*([\s\S]*?)\*/", leading):
        if re.search(r"(?:^|\s)@file\b", block) and re.search(r"(?:^|\s)@brief[ \t]+\S", block):
            return True
    return False


def project_options(path):
    if not path:
        return ""
    # Import parsing settings only. Never execute a project's filters or inherit output paths.
    supported = {"PREDEFINED", "MACRO_EXPANSION", "EXPAND_ONLY_PREDEF", "EXPAND_AS_DEFINED",
                 "ENABLE_PREPROCESSING"}
    options = []
    for line in path.read_text(encoding="utf-8-sig").replace(chr(92) + "\n", " ").splitlines():
        if line.lstrip().startswith("@INCLUDE"):
            raise Incomplete(f"{path}: included Doxyfiles require a flattened parsing profile")
        key = re.match(r"^\s*(\w+)\s*\+?=", line)
        if key and key[1] in supported:
            options.append(line)
    print("Doxyfile parsing settings", path, options)
    return "\n".join(options)


def doxy_profile(options):
    predefined = set()
    preprocessing = True
    expansion = False
    for line in options.splitlines():
        match = re.match(r"^\s*(\w+)\s*(\+?=)\s*(.*)$", line)
        if not match:
            continue
        key, op, value = match.groups()
        if key == "ENABLE_PREPROCESSING":
            preprocessing = value.strip().upper() not in {"NO", "FALSE", "0"}
        elif key == "MACRO_EXPANSION":
            expansion = value.strip().upper() in {"YES", "TRUE", "1"}
        elif key == "PREDEFINED":
            if op == "=":
                predefined.clear()
            for item in value.split():
                name = re.match(r"([A-Za-z_]\w*)", item)
                if name:
                    predefined.add(name[1])
    return {"preprocessing": preprocessing, "expansion": expansion, "predefined": predefined}


def _active_prefix(stack):
    return all(frame["active"] for frame in stack)


def _eval_if(expr, defined):
    tokens = re.findall(r"&&|\|\||==|!=|<=|>=|defined|[A-Za-z_]\w*|0[xX][0-9A-Fa-f]+|\d+|[<>=!()]|\S",
                        expr.strip())
    index = 0

    def peek():
        return tokens[index] if index < len(tokens) else None

    def take(expected=None):
        nonlocal index
        token = peek()
        if token is None or (expected is not None and token != expected):
            raise ValueError(f"unsupported #if expression: {expr}")
        index += 1
        return token

    def parse_or():
        value = parse_and()
        while peek() == "||":
            take("||")
            rhs = parse_and()
            value = value or rhs
        return value

    def parse_and():
        value = parse_unary()
        while peek() == "&&":
            take("&&")
            rhs = parse_unary()
            value = value and rhs
        return value

    def parse_unary():
        if peek() == "!":
            take("!")
            return not parse_unary()
        return parse_primary()

    def parse_primary():
        token = peek()
        if token == "(":
            take("(")
            value = parse_or()
            take(")")
            return value
        if token == "defined":
            take("defined")
            if peek() == "(":
                take("(")
                name = take()
                take(")")
            else:
                name = take()
            if not re.fullmatch(r"[A-Za-z_]\w*", name or ""):
                raise ValueError(f"unsupported #if expression: {expr}")
            return name in defined
        if token is None:
            raise ValueError(f"unsupported #if expression: {expr}")
        take()
        if re.fullmatch(r"0[xX][0-9A-Fa-f]+|\d+", token):
            return int(token, 0) != 0
        if re.fullmatch(r"[A-Za-z_]\w*", token):
            return token in defined
        raise ValueError(f"unsupported #if expression: {expr}")

    if not tokens:
        raise ValueError("empty #if expression")
    result = parse_or()
    if peek() is not None:
        raise ValueError(f"unsupported #if expression: {expr}")
    return result


def preprocess(text, profile, path):
    if not profile["preprocessing"]:
        return text, []
    defined = set(profile["predefined"])
    stack = []
    output = []
    unclear = []
    index = 0
    length = len(text)
    line_start = True
    in_line_comment = False
    in_block_comment = False
    in_string = None
    while index < length:
        char = text[index]
        nxt = text[index + 1] if index + 1 < length else ""
        if in_line_comment:
            output.append(char if _active_prefix(stack) else ("\n" if char == "\n" else " "))
            if char == "\n":
                in_line_comment = False
                line_start = True
            index += 1
            continue
        if in_block_comment:
            output.append(char if _active_prefix(stack) else ("\n" if char == "\n" else " "))
            if char == "*" and nxt == "/":
                output.append("/" if _active_prefix(stack) else " ")
                index += 2
                in_block_comment = False
                line_start = False
                continue
            if char == "\n":
                line_start = True
            index += 1
            continue
        if in_string:
            output.append(char if _active_prefix(stack) else ("\n" if char == "\n" else " "))
            if char == "\\" and nxt:
                output.append(nxt if _active_prefix(stack) else ("\n" if nxt == "\n" else " "))
                index += 2
                continue
            if char == in_string:
                in_string = None
            if char == "\n":
                line_start = True
            index += 1
            continue
        if char == "/" and nxt == "/":
            in_line_comment = True
            output.append(char if _active_prefix(stack) else " ")
            index += 1
            line_start = False
            continue
        if char == "/" and nxt == "*":
            in_block_comment = True
            output.append(char if _active_prefix(stack) else " ")
            index += 1
            line_start = False
            continue
        if char in {'"', "'"}:
            in_string = char
            output.append(char if _active_prefix(stack) else " ")
            index += 1
            line_start = False
            continue
        if line_start and char in " \t":
            output.append(char if _active_prefix(stack) else " ")
            index += 1
            continue
        if line_start and char == "#":
            end = index
            while end < length:
                if text[end] == "\\" and end + 1 < length and text[end + 1] == "\n":
                    end += 2
                    continue
                if text[end] == "\n":
                    break
                end += 1
            directive = text[index:end]
            logical = directive.replace("\\\n", " ")
            match = re.match(r"\s*#\s*(\w+)(.*)$", logical)
            kind = match.group(1) if match else ""
            rest = match.group(2).strip() if match else ""
            active = _active_prefix(stack)
            try:
                if kind == "ifdef":
                    stack.append({"parent": active, "active": active and rest.split()[0] in defined,
                                  "seen": active and rest.split()[0] in defined, "branch": "if"})
                elif kind == "ifndef":
                    name = rest.split()[0] if rest.split() else ""
                    taken = bool(name) and name not in defined
                    stack.append({"parent": active, "active": active and taken, "seen": active and taken,
                                  "branch": "if"})
                elif kind == "if":
                    taken = _eval_if(rest, defined) if active else False
                    stack.append({"parent": active, "active": active and taken, "seen": active and taken,
                                  "branch": "if"})
                elif kind == "elif":
                    if not stack:
                        raise ValueError("unmatched #elif")
                    frame = stack[-1]
                    taken = (not frame["seen"]) and frame["parent"] and _eval_if(rest, defined)
                    frame["active"] = taken
                    frame["seen"] = frame["seen"] or taken
                    frame["branch"] = "elif"
                elif kind == "else":
                    if not stack:
                        raise ValueError("unmatched #else")
                    frame = stack[-1]
                    frame["active"] = frame["parent"] and not frame["seen"]
                    frame["seen"] = True
                    frame["branch"] = "else"
                elif kind == "endif":
                    if not stack:
                        raise ValueError("unmatched #endif")
                    stack.pop()
                elif active and kind == "define":
                    name = re.match(r"([A-Za-z_]\w*)", rest)
                    if name:
                        defined.add(name[1])
                elif active and kind == "undef":
                    name = re.match(r"([A-Za-z_]\w*)", rest)
                    if name:
                        defined.discard(name[1])
            except (ValueError, IndexError) as error:
                unclear.append(f"{path}:{text.count(chr(10), 0, index) + 1} DOC_COVERAGE: {error}")
                # Fail closed: keep remaining text visible so later mismatches stay visible.
            blank = "".join("\n" if item == "\n" else " " for item in directive)
            output.append(blank if directive.endswith("\n") or end == length else blank)
            if end < length and text[end] == "\n":
                output.append("\n")
                end += 1
            index = end
            line_start = True
            continue
        output.append(char if _active_prefix(stack) else ("\n" if char == "\n" else " "))
        line_start = char == "\n"
        index += 1
    if stack:
        unclear.append(f"{path}:1 DOC_COVERAGE: unterminated conditional compilation")
    return "".join(output), unclear


def scan_comments(text):
    blocks = []
    stripped = []
    index = 0
    length = len(text)
    line = 1
    while index < length:
        char = text[index]
        nxt = text[index + 1] if index + 1 < length else ""
        if char == "/" and nxt == "/":
            stripped.append("  ")
            index += 2
            while index < length and text[index] != "\n":
                stripped.append(" ")
                index += 1
            continue
        if char == "/" and nxt == "*":
            start_line = line
            doxygen = index + 2 < length and text[index + 2] == "*" and (
                index + 3 >= length or text[index + 3] != "/")
            body = []
            stripped.append("  ")
            index += 2
            while index < length:
                if text[index] == "*" and index + 1 < length and text[index + 1] == "/":
                    stripped.append("  ")
                    index += 2
                    break
                body.append(text[index])
                stripped.append("\n" if text[index] == "\n" else " ")
                if text[index] == "\n":
                    line += 1
                index += 1
            if doxygen:
                blocks.append({"start": start_line, "end": line, "text": "".join(body)})
            continue
        if char in {'"', "'"}:
            quote = char
            stripped.append(char)
            index += 1
            while index < length:
                stripped.append(text[index])
                if text[index] == "\\" and index + 1 < length:
                    stripped.append(text[index + 1])
                    if text[index + 1] == "\n":
                        line += 1
                    index += 2
                    continue
                if text[index] == quote:
                    index += 1
                    break
                if text[index] == "\n":
                    line += 1
                index += 1
            continue
        stripped.append(char)
        if char == "\n":
            line += 1
        index += 1
    return "".join(stripped), blocks


def tokenize(code):
    tokens = []
    index = 0
    length = len(code)
    line = 1
    while index < length:
        char = code[index]
        if char in " \t\r":
            index += 1
            continue
        if char == "\n":
            line += 1
            index += 1
            continue
        if char.isalpha() or char == "_":
            start = index
            start_line = line
            index += 1
            while index < length and (code[index].isalnum() or code[index] == "_"):
                index += 1
            tokens.append(("ident", code[start:index], start_line))
            continue
        tokens.append(("punct", char, line))
        index += 1
    return tokens


def function_definitions(code, blocks, path):
    tokens = tokenize(code)
    definitions = []
    unclear = []
    index = 0
    brace = 0
    while index < len(tokens):
        kind, value, line = tokens[index]
        if value == "{":
            if brace == 0:
                # Walk back across GNU attributes between ) and {.
                look = index - 1
                while look >= 0 and tokens[look][1] not in {")", ";", "{", "}"}:
                    look -= 1
                if look >= 0 and tokens[look][1] == ")":
                    depth = 1
                    open_at = look - 1
                    while open_at >= 0 and depth:
                        if tokens[open_at][1] == ")":
                            depth += 1
                        elif tokens[open_at][1] == "(":
                            depth -= 1
                        open_at -= 1
                    open_at += 1
                    name_at = open_at - 1
                    if name_at >= 0 and tokens[name_at][0] == "ident" and tokens[name_at][1] not in NOT_FUNCTIONS:
                        # Reject function-pointer declarators: type (*name)(args) {
                        if not (name_at >= 1 and tokens[name_at - 1][1] == "*"):
                            name = tokens[name_at][1]
                            start_line = tokens[name_at][2]
                            scan = name_at - 1
                            while scan >= 0 and tokens[scan][1] not in {";", "{", "}"}:
                                start_line = tokens[scan][2]
                                scan -= 1
                            definitions.append({
                                "path": path,
                                "name": name,
                                "line": tokens[name_at][2],
                                "start": start_line,
                            })
                        else:
                            unclear.append(
                                f"{path}:{line} DOC_COVERAGE: function pointer definition cannot be classified")
                    elif look >= 0:
                        unclear.append(f"{path}:{line} DOC_COVERAGE: unrecognized definition syntax")
            brace += 1
        elif value == "}":
            brace = max(0, brace - 1)
        index += 1
    if brace:
        unclear.append(f"{path}:1 DOC_COVERAGE: unbalanced braces after preprocessing")
    return definitions, unclear


def function_declarations(code, path):
    tokens = tokenize(code)
    declarations = []
    index = 0
    brace = 0
    while index < len(tokens):
        kind, value, line = tokens[index]
        if value == "{":
            brace += 1
        elif value == "}":
            brace = max(0, brace - 1)
        elif brace == 0 and value == "(" and index > 0 and tokens[index - 1][0] == "ident":
            name = tokens[index - 1][1]
            if name not in NOT_FUNCTIONS and not (index > 1 and tokens[index - 2][1] == "*"):
                depth = 1
                look = index + 1
                while look < len(tokens) and depth:
                    if tokens[look][1] == "(":
                        depth += 1
                    elif tokens[look][1] == ")":
                        depth -= 1
                    look += 1
                after = look
                while after < len(tokens) and tokens[after][1] not in {";", "{"}:
                    after += 1
                nxt = tokens[look][1] if look < len(tokens) else ""
                if nxt == "(":
                    continue
                if after < len(tokens) and tokens[after][1] == ";":
                    start_line = tokens[index - 1][2]
                    scan = index - 2
                    while scan >= 0 and tokens[scan][1] not in {";", "{", "}"}:
                        start_line = tokens[scan][2]
                        scan -= 1
                    declarations.append({"path": path, "name": name, "line": tokens[index - 1][2],
                                         "start": start_line})
        index += 1
    return declarations


def adjacent_documentation(blocks, start_line, lines):
    previous = [block for block in blocks if block["end"] < start_line]
    if not previous:
        return False, "missing definition documentation"
    block = previous[-1]
    for number in range(block["end"] + 1, start_line):
        if number - 1 < len(lines) and lines[number - 1].strip():
            return False, "missing definition documentation"
    text = block["text"]
    if re.search(r"(?:^|\s)@file\b", text):
        return False, "file header cannot document a function definition"
    if not re.search(r"(?:^|\s)@brief[ \t]+\S", text):
        return False, "missing @brief"
    return True, ""


def scan_file(path, profile):
    original = path.read_text(encoding="utf-8-sig")
    processed, unclear = preprocess(original, profile, path)
    code, blocks = scan_comments(processed)
    definitions, syntax = function_definitions(code, blocks, path)
    lines = processed.splitlines()
    findings = []
    documented = 0
    for item in definitions:
        ok, reason = adjacent_documentation(blocks, item["start"], lines)
        item["documented"] = ok
        if ok:
            documented += 1
        else:
            findings.append(f"{path}:{item['line']} {item['name']} DOC_DEF: {reason}")
    if path.suffix.lower() == ".h":
        defined = {(item["name"], item["line"]) for item in definitions}
        for item in function_declarations(code, path):
            if (item["name"], item["line"]) in defined:
                continue
            ok, reason = adjacent_documentation(blocks, item["start"], lines)
            if not ok:
                findings.append(f"{path}:{item['line']} {item['name']} DOC_PUBLIC: {reason}")
    return definitions, findings, unclear + syntax, documented


def xml_definitions(xml_dir, work, originals):
    found = []
    index = xml_dir / "index.xml"
    for item in ET.parse(index).findall("compound"):
        compound = ET.parse(xml_dir / (item.get("refid") + ".xml")).find("compounddef")
        for node in compound.findall("sectiondef/memberdef"):
            if node.get("kind") != "function":
                continue
            loc = node.find("location")
            if loc is None:
                continue
            body = loc.get("bodyfile")
            start = loc.get("bodystart")
            if not body or not start or start == "-1":
                continue
            location = originals.get((work / loc.get("file", "")).resolve())
            body_path = originals.get((work / body).resolve())
            if location is None or body_path is None or location != body_path:
                continue
            found.append({
                "path": location,
                "name": node.findtext("name"),
                "line": int(loc.get("line") or start),
                "start": int(start),
            })
    return found


def match_coverage(scanned, extracted, path_errors):
    errors = list(path_errors)
    used = set()
    unclear = 0
    for item in scanned:
        candidates = [entry for i, entry in enumerate(extracted)
                      if i not in used and entry["path"] == item["path"] and entry["name"] == item["name"]
                      and (entry["start"] in {item["start"], item["line"]}
                           or item["line"] in range(entry["start"], entry["start"] + 8))]
        if len(candidates) != 1:
            unclear += 1
            errors.append(
                f"{item['path']}:{item['line']} {item['name']} DOC_COVERAGE: "
                f"scanner/Doxygen definition mismatch")
            continue
        used.add(extracted.index(candidates[0]))
    extras = [entry for i, entry in enumerate(extracted) if i not in used]
    for entry in extras:
        unclear += 1
        errors.append(
            f"{entry['path']}:{entry['line']} {entry['name']} DOC_COVERAGE: "
            f"Doxygen definition was not independently scanned")
    return errors, unclear


def documentation(tool, root, files, doxyfile):
    options = project_options(doxyfile)
    profile = doxy_profile(options)
    errors = []
    scanned = []
    missing = 0
    documented = 0
    unclear_notes = []
    with tempfile.TemporaryDirectory(prefix="embedded-c-doc-") as tmp:
        work = Path(tmp).resolve()
        scope = work / "src"
        originals = {}
        for path in files:
            copy = scope / path.relative_to(root)
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, copy)
            originals[copy] = path
            if not file_header(copy):
                errors.append(f"{path}:1 DOC_FILE: missing leading @file/@brief block")
            definitions, findings, unclear, covered = scan_file(path, profile)
            scanned.extend(definitions)
            errors.extend(findings)
            unclear_notes.extend(unclear)
            documented += covered
            missing += len(definitions) - covered
        cfg = work / "Doxyfile"
        cfg.write_text(options + """
INPUT = src
RECURSIVE = YES
FILE_PATTERNS = *.h *.c *.H *.C
FULL_PATH_NAMES = YES
STRIP_FROM_PATH =
OUTPUT_DIRECTORY = out
GENERATE_HTML = NO
GENERATE_LATEX = NO
GENERATE_XML = YES
XML_PROGRAMLISTING = NO
EXTRACT_ALL = YES
EXTRACT_STATIC = YES
OPTIMIZE_OUTPUT_FOR_C = YES
SEARCH_INCLUDES = NO
WARNINGS = YES
WARN_IF_DOC_ERROR = YES
WARN_IF_INCOMPLETE_DOC = YES
HAVE_DOT = NO
QUIET = YES
""", encoding="utf-8")
        print("cwd", work)
        result = command([tool, cfg], cwd=work)
        diagnostics = result.stderr.decode("utf-8", errors="replace").strip()
        if result.returncode or diagnostics:
            errors.append(f"DOXYGEN ({result.returncode}): " + diagnostics.replace(str(scope), str(root))
                          .replace(scope.as_posix(), root.as_posix()))
        xml = work / "out/xml"
        if not (xml / "index.xml").is_file():
            raise Incomplete("Doxygen did not generate XML: " + diagnostics)
        seen = set()
        for item in ET.parse(xml / "index.xml").findall("compound"):
            compound = ET.parse(xml / (item.get("refid") + ".xml")).find("compounddef")
            for node in [compound, *compound.findall("sectiondef/memberdef")]:
                loc = node.find("location")
                if loc is None:
                    continue
                path = originals.get((work / loc.get("file", "")).resolve())
                if path is None:
                    continue
                kind = node.get("kind")
                if kind == "file":
                    seen.add(path)
                    if not content(node, "briefdescription"):
                        errors.append(f"{path}:1 DOC_FILE: Doxygen did not associate a brief with the file")
                    continue
                if path.suffix.lower() != ".h":
                    continue
                if kind in {"struct", "union"}:
                    findings = [] if content(node, "briefdescription") or content(node, "detaileddescription") else [
                        "DOC_TYPE: missing public type description"]
                elif compound.get("kind") in {"struct", "union"} and kind == "variable":
                    # Physical meaning and constraints of fields require semantic review.
                    continue
                else:
                    findings = check_member(node)
                for finding in findings:
                    name = node.findtext("name") or node.findtext("compoundname")
                    errors.append(f"{path}:{loc.get('line', 1)} {name} {finding}")
        if missing_files := set(files) - seen:
            errors.append(f"DOC_SCOPE: missing XML file entries: {sorted(map(str, missing_files))}")
        extracted = xml_definitions(xml, work, originals)
        if profile["expansion"]:
            unclear_notes.append("DOC_COVERAGE: MACRO_EXPANSION makes independent definition coverage unclear")
        errors.extend(unclear_notes)
        matched, unclear = match_coverage(scanned, extracted, [])
        errors.extend(matched)
        unclear_total = unclear + len(unclear_notes)
        print("coverage definitions=%d documented=%d missing=%d unclear=%d" % (
            len(scanned), documented, missing, unclear_total))
        if unclear_total and not any("DOC_COVERAGE" in item for item in errors):
            errors.append("DOC_COVERAGE: function definition coverage is unclear")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("docs", "format"))
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--input", action="append", required=True)
    parser.add_argument("--exclude", action="append", default=[])
    parser.add_argument("--tool", help="Executable path or command name")
    parser.add_argument("--doxyfile", type=Path, help="Project parsing options, relative to root")
    args = parser.parse_args()
    if args.doxyfile and args.mode != "docs":
        parser.error("--doxyfile applies only to docs")
    root = args.root.resolve()
    print("root", root, "inputs", args.input, "exclusions", args.exclude)
    print("Review separately: build variants, API visibility, member semantics, units, naming, "
          "disabled formatting regions, ABI and runtime behavior.")
    try:
        files = sources(root, args.input, args.exclude)
        print("files", *files, sep="\n")
        name = args.tool or ("doxygen" if args.mode == "docs" else "clang-format")
        tool = shutil.which(name)
        if not tool:
            raise Incomplete(f"tool unavailable: {name}")
        tool = str(Path(tool).resolve())
        version = command([tool, "--version"])
        if version.returncode:
            raise Incomplete(f"version check failed: {tool}")
        print(version.stdout.decode(errors="replace").strip())
        if args.mode == "docs":
            cfg = root / args.doxyfile if args.doxyfile else None
            errors = documentation(tool, root, files, cfg)
        else:
            errors = formatting(tool, root, files)
    except Incomplete as error:
        print("NOT RUN:", error)
        return 2
    except (OSError, ValueError, ET.ParseError) as error:
        print("FAIL:", error)
        return 1
    for error in errors:
        print(error)
    print("FAIL" if errors else "PASS")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
