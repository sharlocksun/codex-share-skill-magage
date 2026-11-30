"""Read native Codex rules and edit config.toml without reformatting other settings."""
from __future__ import annotations

import json
import math
import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


class ConfigEditError(ValueError):
    pass


def path_key(value: str | Path, home: Path) -> str:
    path = Path(os.path.expandvars(os.path.expanduser(str(value))))
    if not path.is_absolute():
        path = home / path
    try:
        path = path.resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        pass
    return os.path.normcase(os.path.abspath(path))


def rules(data: dict) -> list:
    skills = data.get("skills", {})
    return skills.get("config", []) if isinstance(skills, dict) else []


def selector(rule, home: Path) -> tuple[str, str] | None:
    if not isinstance(rule, dict):
        return None
    path, name = rule.get("path"), rule.get("name")
    if isinstance(path, str) and path and name is None:
        return "path", path_key(path, home)
    if isinstance(name, str) and name.strip() and path is None:
        return "name", name.strip()
    return None


def enablement(data: dict, home: Path) -> dict[tuple[str, str], tuple[int, bool]]:
    entries = rules(data)
    if not isinstance(entries, list):
        raise ValueError("skills.config 必须是列表。")
    choices = {}
    for index, entry in enumerate(entries):
        key = selector(entry, home)
        if key is not None:
            choices[key] = (index, entry.get("enabled", True) is not False)
    return choices


def _spans(text: str, delimiter: str):
    """Split on separators outside comments, strings and nested values."""
    i = start = depth = 0
    quote = ""
    triple = False
    while i < len(text):
        char = text[i]
        if quote:
            if quote == '"' and char == "\\":
                i += 2
                continue
            if char == quote and (not triple or text.startswith(quote * 3, i)):
                i += 3 if triple else 1
                if triple:
                    while i < len(text) and text[i] == quote:
                        i += 1
                quote = ""
                continue
        elif char in "'\"":
            quote = char
            triple = text.startswith(char * 3, i)
            i += 3 if triple else 1
            continue
        elif char == "#":
            i = text.find("\n", i)
            if i == -1:
                break
            continue
        elif char in "[{":
            depth += 1
        elif char in "]}":
            depth -= 1
        elif char == delimiter and depth == 0:
            yield start, i, True
            start = i + 1
        i += 1
    if start < len(text):
        yield start, len(text), False


def _assignment(statement: str) -> tuple[dict, int]:
    pieces = _spans(statement, "=")
    _, end, has_equal = next(pieces, (0, 0, False))
    if not has_equal:
        return {}, 0
    return tomllib.loads(statement[:end] + " = true"), end + 1


@dataclass
class Source:
    start: int
    end: int
    properties: list[tuple[int, int]] = field(default_factory=list)
    comma: int | None = None


def _array_sources(text: str, start: int, end: int) -> list[Source]:
    items = []
    for left, right, has_comma in _spans(text[start:end], ","):
        part = text[start + left:start + right]
        # Keep comments and whitespace outside the item unchanged.
        skip = re.match(r"(?:\s|#[^\n]*(?:\n|$))*", part).end()
        if skip == len(part):
            continue
        if part[skip] != "{":
            raise ConfigEditError("skills.config 的数组元素必须是表。")
        tail = part.rfind("}")
        # A trailing comment can itself contain braces. Select a closing
        # brace only if everything after it is whitespace or comments.
        while tail >= skip:
            try:
                tomllib.loads("item = " + part[skip:tail + 1])
                break
            except tomllib.TOMLDecodeError:
                tail = part.rfind("}", skip, tail)
        if tail < skip:
            raise ConfigEditError("无法定位 skills.config 数组元素。")
        items.append(Source(start + left + skip, start + left + tail + 1,
                            comma=start + right if has_comma else None))
    return items


def _locate(text: str, count: int) -> tuple[list[Source], int | None]:
    rows: list[Source] = []
    current = None
    context = {}
    array_close = None
    for start, line_end, newline in _spans(text, "\n"):
        end = line_end + newline
        statement = text[start:end].strip()
        if not statement or statement.startswith("#"):
            continue
        if statement.startswith("["):
            context = tomllib.loads(statement)
            current = None
            if context == {"skills": {"config": [{}]}}:
                current = Source(start, end)
                rows.append(current)
        elif current is not None:
            current.properties.append((start, end))
        elif context in ({}, {"skills": {}}):
            key, pos = _assignment(text[start:end])
            if key == ({"config": True} if context else {"skills": {"config": True}}):
                opening = start + pos + len(text[start + pos:end]) - len(text[start + pos:end].lstrip())
                closing = text.rfind("]", opening, end)
                while closing > opening:
                    try:
                        v = tomllib.loads("value = " + text[opening:closing + 1])["value"]
                        if isinstance(v, list):
                            break
                    except tomllib.TOMLDecodeError:
                        pass
                    closing = text.rfind("]", opening, closing)
                if closing <= opening or text[opening] != "[":
                    raise ConfigEditError("无法定位 skills.config 数组。")
                array_close = closing
                rows.extend(_array_sources(text, opening + 1, closing))
    if len(rows) != count:
        raise ConfigEditError("此 config.toml 的 Skill 写法无法原样编辑；配置未修改。")
    return rows, array_close


def _stable(value):
    if isinstance(value, dict):
        return {key: _stable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_stable(item) for item in value]
    if isinstance(value, float) and math.isnan(value):
        return (float, "nan")
    return (type(value), value)


def _apply(text: str, edits: list[tuple[int, int, str]], expected: dict) -> str:
    for start, end, replacement in sorted(edits, reverse=True):
        text = text[:start] + replacement + text[end:]
    try:
        actual = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigEditError("无法在保留其他设置的情况下编辑 skills.config。") from exc
    if expected.get("skills") == {} and "skills" not in actual:
        del expected["skills"]
    if _stable(actual) != _stable(expected):
        raise ConfigEditError("此 config.toml 的 Skill 写法无法原样编辑；配置未修改。")
    return text


def _remove(edits: list, source: Source, inline: bool) -> None:
    edits.extend((left, right, "") for left, right in [(source.start, source.end), *source.properties])
    if inline and source.comma is not None:
        edits.append((source.comma, source.comma + 1, ""))


def remove_switches(text: str, targets: list[Path], home: Path,
                    resolved_paths: dict[str, str] | None = None) -> str:
    expected = tomllib.loads(text)
    entries = rules(expected)
    if not isinstance(entries, list):
        raise ConfigEditError("skills.config 必须是列表。")
    cache = {} if resolved_paths is None else resolved_paths

    def canonical(value: str | Path) -> str:
        key = str(value)
        if key not in cache:
            cache[key] = path_key(value, home)
        return cache[key]

    keys = {canonical(path) for path in targets}
    dropped = [index for index, rule in enumerate(entries)
               if isinstance(rule, dict) and isinstance(rule.get("path"), str)
               and rule["path"] and rule.get("name") is None and canonical(rule["path"]) in keys]
    if not dropped:
        return text
    rows, array_close = _locate(text, len(entries))
    edits: list[tuple[int, int, str]] = []
    for index in dropped:
        _remove(edits, rows[index], array_close is not None)
    kept = [rule for index, rule in enumerate(entries) if index not in dropped]
    if kept or array_close is not None:
        expected["skills"]["config"] = kept
    else:
        del expected["skills"]["config"]
    return _apply(text, edits, expected)


def _switch_existing(text: str, row: Source, inline: bool, enabled: str, newline: str) -> list:
    if inline:
        assignments = _spans(text[row.start + 1:row.end - 1], ",")
        for left, right, _ in assignments:
            start = row.start + 1 + left
            key, offset = _assignment(text[start:row.start + 1 + right])
            if key == {"enabled": True}:
                return [_switch_value(text, start + offset, enabled)]
        at = row.end - 1
        prefix = ", " if text[row.start + 1:at].strip() else ""
        return [(at, at, prefix + "enabled = " + enabled)]
    for start, end in row.properties:
        key, offset = _assignment(text[start:end])
        if key == {"enabled": True}:
            return [_switch_value(text, start + offset, enabled)]
    at = row.properties[-1][1] if row.properties else row.end
    prefix = "" if text[at - 1] == "\n" else newline
    return [(at, at, prefix + "enabled = " + enabled + newline)]


def _switch_value(text: str, offset: int, enabled: str) -> tuple[int, int, str]:
    match = re.match(r"[ \t]*(true|false)(?![\w-])", text[offset:])
    if match is None:
        raise ConfigEditError("skills.config 的 enabled 必须是布尔值。")
    return offset + match.start(1), offset + match.end(1), enabled


def set_switches(text: str, targets: list[tuple[Path, str]], enabled: bool, home: Path) -> str:
    literal = "true" if enabled else "false"
    for path, name in targets:
        expected = tomllib.loads(text)
        skills = expected.setdefault("skills", {})
        if not isinstance(skills, dict):
            raise ConfigEditError("config.toml 中的 skills 不是表。")
        entries = skills.setdefault("config", [])
        if not isinstance(entries, list) or any(not isinstance(rule, dict) for rule in entries):
            raise ConfigEditError("skills.config 必须是配置列表。")
        rows, array_close = _locate(text, len(entries))
        key = ("path", path_key(path, home))
        keys = [selector(rule, home) for rule in entries]
        last_path = max((idx for idx, item in enumerate(keys) if item == key), default=-1)
        last_name = max((idx for idx, item in enumerate(keys) if item == ("name", name)), default=-1)
        newline = "\r\n" if "\r\n" in text else "\n"
        if last_path >= 0 and last_path > last_name:
            entries[last_path]["enabled"] = enabled
            edits = _switch_existing(text, rows[last_path], array_close is not None, literal, newline)
        else:
            # Keep earlier rules for other skills. Append a file override
            # after any name rule so Codex's last-match rule does the rest.
            entries.append({"path": str(path), "enabled": enabled})
            quoted_path = json.dumps(str(path), ensure_ascii=False)
            if array_close is not None:
                item = f"{{ path = {quoted_path}, enabled = {literal} }}"
                edits = [(array_close, array_close, item)]
                if rows and rows[-1].comma is None:
                    at = rows[-1].end
                    if at == array_close:
                        edits = [(at, at, ", " + item)]
                    else:
                        edits.append((at, at, ", "))
            else:
                suffix = newline if text and not text.endswith("\n") else ""
                suffix += f"[[skills.config]]{newline}path = {quoted_path}{newline}enabled = {literal}{newline}"
                edits = [(len(text), len(text), suffix)]
        text = _apply(text, edits, expected)
    return text
