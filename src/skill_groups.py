"""Versioned group labels. No skill files or Codex runtime settings are edited."""
from __future__ import annotations

import json
import os
from pathlib import Path

import codex_files

FILE_NAME = ".skill-manager-groups.json"
RESERVED = {"选择分组", "全部分组", "未分组", "新建分组", "官方 skill"}


def path_key(path: str | Path) -> str:
    return os.path.normcase(os.path.abspath(os.path.expandvars(os.path.expanduser(str(path)))))


def valid_name(name: str) -> str:
    name = name.strip()
    if not name or len(name) > 32 or name in RESERVED or any(ord(ch) < 32 for ch in name):
        raise ValueError("组名需为 1–32 个字符，不能使用内置分类名称。")
    return name


def load(home: Path) -> dict:
    path = home / FILE_NAME
    codex_files._assert_no_reparse_target(path, "Skill 分组配置")
    if not path.exists():
        return {"version": 2, "groups": {}, "suppressed_auto": []}
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("Skill 分组配置格式无效")
    # Migration is in memory until the next explicit save. Preserve every
    # existing label and tolerate missing installed members.
    if data.get("version") == 1:
        assignments = data.get("assignments")
        if not isinstance(assignments, dict):
            raise ValueError("旧版分组配置格式无效")
        groups = {}
        for key, name in assignments.items():
            if not isinstance(key, str) or not isinstance(name, str):
                raise ValueError("旧版分组成员格式无效")
            name = valid_name(name)
            spec = groups.setdefault(name, {"members": [], "excluded": []})
            spec["members"].append(path_key(key))
        data = {"version": 2, "groups": groups, "suppressed_auto": []}
    if data.get("version") != 2 or not isinstance(data.get("groups"), dict):
        raise ValueError("Skill 分组配置格式无效")
    suppressed = data.get("suppressed_auto", [])
    if not isinstance(suppressed, list) or any(not isinstance(x, str) for x in suppressed):
        raise ValueError("自动分组配置格式无效")
    result = {"version": 2, "groups": {}, "suppressed_auto": list(suppressed)}
    folded: dict[str, str] = {}
    for name, spec in data["groups"].items():
        if not isinstance(name, str) or valid_name(name) != name:
            raise ValueError("组名无效")
        if not isinstance(spec, dict):
            raise ValueError("分组成员格式无效")
        normal = {}
        for field in ("members", "excluded"):
            values = spec.get(field, [])
            if not isinstance(values, list) or any(not isinstance(x, str) for x in values):
                raise ValueError("分组成员格式无效")
            normal[field] = sorted({path_key(x) for x in values})
        automatic = spec.get("automatic")
        if automatic is not None:
            if automatic != "REA":
                raise ValueError("未知自动分组规则")
            normal["automatic"] = automatic
        canonical = folded.setdefault(name.casefold(), name)
        previous = result["groups"].get(canonical)
        if previous is None:
            result["groups"][canonical] = normal
        else:
            for field in ("members", "excluded"):
                previous[field] = sorted(set(previous[field]) | set(normal[field]))
            if automatic:
                previous["automatic"] = automatic
    return result


def matches_automatic(spec: dict, record: dict) -> bool:
    """Honor an already saved REA rule, without creating a group or a rule."""
    skill = "reverse-engineer-anything"
    return (spec.get("automatic") == "REA"
            and record.get("category") == "personal"
            and record.get("id", "").casefold() == record.get("name", "").casefold() == skill)


def memberships(state: dict, record: dict) -> list[str]:
    key = path_key(record["path"])
    return sorted((name for name, spec in state["groups"].items()
                   if key in spec["members"]
                   or (key not in spec["excluded"] and matches_automatic(spec, record))),
                  key=str.casefold)


def remove_members(spec: dict, records: dict[str, dict]) -> int:
    keys = set(records)
    explicit = set(spec["members"])
    excluded = set(spec["excluded"])
    automatic = {key for key, record in records.items() if matches_automatic(spec, record)}
    spec["members"] = sorted(explicit - keys)
    spec["excluded"] = sorted(excluded | automatic)
    return len((explicit & keys) | (automatic - excluded))


def forget_paths(state: dict, paths: list[Path]) -> bool:
    keys = {path_key(path) for path in paths}
    changed = False
    for spec in state["groups"].values():
        for field in ("members", "excluded"):
            old = spec[field]
            spec[field] = [value for value in old if value not in keys]
            changed |= spec[field] != old
    return changed


def save(home: Path, state: dict, original: bytes | None) -> None:
    path = home / FILE_NAME
    codex_files._assert_no_reparse_target(path, "Skill 分组配置")
    if (path.read_bytes() if path.exists() else None) != original:
        raise RuntimeError("分组配置被其他程序修改，请刷新后重试。")
    codex_files.atomic_text_write(path, json.dumps(state, ensure_ascii=False, indent=2) + "\n")
