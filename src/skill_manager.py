"""Scan installed Codex skills and manage their native enable settings."""

from __future__ import annotations

import os
import shutil
import stat
import sys
import tomllib
from pathlib import Path
from typing import Any

import codex_files
import skill_groups
import skill_config
from skill_metadata import parse_frontmatter


GROUPS_FILE = skill_groups.FILE_NAME


def _shared_skills_root() -> Path:
    """The user's shared agent skills are independent of CODEX_HOME."""
    return Path.home() / ".agents" / "skills"


def _personal_skill_roots(home: Path) -> list[Path]:
    return list(dict.fromkeys((codex_files.codex_skills_path(home).absolute(),
                               _shared_skills_root().absolute())))


def _normalise_path(path: str | Path, *, base: Path | None = None) -> str:
    raw = os.path.expandvars(os.path.expanduser(str(path)))
    candidate = Path(raw)
    if not candidate.is_absolute() and base is not None:
        candidate = base / candidate
    # ``absolute`` normalises ``.`` without following a user-controlled link.
    return os.path.normcase(os.path.abspath(os.fspath(candidate)))


def _read_config_for_write(config: Path) -> tuple[bytes | None, str, bool]:
    codex_files._assert_no_reparse_target(config, "Codex 配置")
    original = config.read_bytes() if config.exists() else None
    text, bom = codex_files._decode_utf8_preserving_bom(original or b"")
    return original, text, bom


def _commit_config(config: Path, original: bytes | None, text: str, bom: bool) -> None:
    codex_files._assert_no_reparse_target(config, "Codex 配置")
    if (config.read_bytes() if config.exists() else None) != original:
        raise RuntimeError("config.toml 被其他程序修改，请刷新后重试。")
    payload = ("\ufeff" if bom else "") + text
    if payload.encode("utf-8") != (original or b""):
        codex_files.atomic_text_write(config, payload)


def _official_roots(home: Path) -> tuple[Path, Path]:
    return home / "skills" / ".system", home / "plugins" / "cache"


def _discover(root: Path, *, personal: bool, warnings: list[str]):
    """Yield skill documents; never traverse child aliases recursively."""
    def warn(path):
        warnings.append(str(path))

    try:
        codex_files._assert_no_reparse_target(root, "Skill 目录")
        if not root.is_dir():
            return
    except (OSError, RuntimeError):
        warn(root)
        return
    for current, folders, filenames in os.walk(root, followlinks=False,
                                               onerror=lambda exc: warn(exc.filename or root)):
        directory = Path(current)
        candidate = directory / "SKILL.md"
        if (not personal or directory != root) and any(
            os.path.normcase(name) == os.path.normcase("SKILL.md") for name in filenames
        ):
            try:
                linked = codex_files._is_reparse_point(candidate)
                if candidate.is_file():
                    yield candidate, linked
                    # Subdirectories of a skill belong to that skill.
                    if personal:
                        folders.clear()
                        continue
                elif linked:
                    warn(candidate)
            except OSError:
                warn(candidate)
        safe_folders = []
        for name in sorted(folders, key=str.casefold):
            if personal and name.startswith("."):
                continue
            child = directory / name
            try:
                if codex_files._is_reparse_point(child):
                    linked_doc = child / "SKILL.md"
                    if personal and linked_doc.is_file():
                        yield linked_doc, True
                    elif personal:
                        warn(child)
                else:
                    safe_folders.append(name)
            except OSError:
                warn(child)
        folders[:] = safe_folders


def _frontmatter(path: Path) -> tuple[str, str]:
    skill_file = path / "SKILL.md"
    try:
        front = parse_frontmatter(skill_file.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError, TypeError):
        return path.name, "无法读取 SKILL.md 元数据"
    name = str(front.get("name") or path.name).strip() or path.name
    description = str(front.get("description") or "").strip()
    return name, description


def list_skills(codex_dir: str | None = None) -> dict[str, Any]:
    """Return user-local skills plus their native Codex enabled state."""
    home = codex_files.codex_home_from(codex_dir)
    skills_root = codex_files.codex_skills_path(home)
    personal_roots = _personal_skill_roots(home)
    config = home / "config.toml"
    result: dict[str, Any] = {
        "ok": True,
        "codex_dir": str(home),
        "skills_root": str(skills_root),
        "personal_skills_roots": [str(root) for root in personal_roots],
        "config": str(config),
        "skills": [],
        "personal_count": 0,
        "official_count": 0,
        "enabled_count": 0,
        "disabled_count": 0,
        "config_warning": None,
        "group_warning": None,
        "scan_warning": None,
        "groups": [],
    }
    choices = {}
    state_known = True
    try:
        codex_files._assert_no_reparse_target(config, "Codex 配置")
        if config.exists():
            _, text, _ = _read_config_for_write(config)
            choices = skill_config.enablement(tomllib.loads(text), home)
        else:
            result["config_warning"] = "尚未找到 config.toml；首次启停时会创建。"
    except (OSError, RuntimeError, UnicodeError, ValueError) as exc:
        state_known = False
        result["config_warning"] = f"无法读取 config.toml，启停状态未知：{exc}"
    result["config_editable"] = state_known
    try:
        group_state = skill_groups.load(home)
    except (OSError, RuntimeError, ValueError, UnicodeError) as exc:
        group_state = {"version":2,"groups":{},"suppressed_auto":[]}
        result["group_warning"] = f"分组读取失败：{exc}"
    warnings: list[str] = []
    discovered: list[tuple[Path, str, bool]] = []
    for root in personal_roots:
        discovered.extend((path, "personal", linked) for path, linked in
                          _discover(root, personal=True, warnings=warnings))
    for root in _official_roots(home):
        discovered.extend((path, "official", linked) for path, linked in
                          _discover(root, personal=False, warnings=warnings))
    if warnings:
        result["scan_warning"] = (f"跳过 {len(warnings)} 个无法安全扫描的路径，例如："
                                  f"{warnings[0]}")
    elif not discovered and not config.is_file():
        result["scan_warning"] = "当前 Codex 目录未发现可管理的 Skill。"
    seen_paths: set[str] = set()
    for skill_file, category, linked in discovered:
        directory = skill_file.parent
        path_key = _normalise_path(skill_file)
        if path_key in seen_paths:
            continue
        seen_paths.add(path_key)
        display_name, description = _frontmatter(directory)
        path = skill_file.absolute()
        path_choice = choices.get(("path", skill_config.path_key(path, home)), (-1, True))
        name_choice = choices.get(("name", display_name), (-1, True))
        is_enabled = max(path_choice, name_choice, key=lambda rule: rule[0])[1] if state_known else None
        source = "官方 skill" if category == "official" else "个人 skill"
        record = {
            "id": directory.name,
            "name": display_name,
            "description": description,
            "path": str(path),
            "directory": str(directory),
            "location": ("链接 · 只读" if linked else
                         "共享技能目录" if directory.is_relative_to(_shared_skills_root().absolute()) else source),
            "enabled": is_enabled,
            "toggleable": state_known and not linked,
            "category": category,
            "source": source,
            "deletable": state_known and category == "personal" and not linked,
            "group": "",
            "groups": [],
        }
        result["skills"].append(record)
        result[f"{category}_count"] += 1
        if is_enabled is not None:
            result["enabled_count" if is_enabled else "disabled_count"] += 1
    for item in result["skills"]:
        item["groups"] = skill_groups.memberships(group_state,item)
        item["group"] = " / ".join(item["groups"]) or ("官方 skill" if item["category"] == "official" else "")
    for name in sorted(group_state["groups"],key=str.casefold):
        members = [item for item in result["skills"] if name in item["groups"]]
        enabled_count = sum(item["enabled"] is True for item in members)
        result["groups"].append({"name": name, "count": len(members), "enabled_count": enabled_count,
                                 "disabled_count": sum(item["enabled"] is False for item in members)})
    return result


def edit_group(action: str, group: str, skill_paths: list[str] | None = None,
               new_name: str | None = None, codex_dir: str | None = None) -> dict[str, Any]:
    """Edit group labels and membership without changing Skill files or switches."""
    home = codex_files.codex_home_from(codex_dir)
    try:
        name = skill_groups.valid_name(group) if action != "reset" else ""
        if action not in {"create","add","remove","rename","delete","reset"}:
            raise ValueError("未知分组操作")
        if action in {"add","remove","reset"} and not skill_paths:
            raise ValueError("请先勾选 Skill。")
        with codex_files.codex_transaction_lock(home):
            path = home / GROUPS_FILE
            codex_files._assert_no_reparse_target(path, "Skill 分组配置")
            original = path.read_bytes() if path.exists() else None
            state = skill_groups.load(home)
            snapshot = list_skills(str(home))
            if not snapshot.get("ok"):
                raise ValueError(snapshot.get("error", "Skill 列表读取失败"))
            records = {_normalise_path(item["path"]): item for item in snapshot["skills"]}
            groups = state["groups"]
            keys = set(_normalise_path(path, base=home/"skills") for path in (skill_paths or [])) if action in {"add","remove","reset"} else set()
            for key in keys:
                record = records.get(key)
                if not record:
                    raise ValueError("Skill 已不存在或不在已安装列表中，请刷新。")
            collision = next((n for n in groups if n.casefold() == name.casefold()),None)
            if action == "create":
                if collision:
                    raise ValueError("已存在同名分组，请换一个名称。")
                groups[name] = {"members":[],"excluded":[]}
                message = f"已创建「{name}」组。"
            elif action == "add":
                if collision and collision != name:
                    raise ValueError(f"已有「{collision}」组，请使用该名称。")
                spec = groups.setdefault(name,{"members":[],"excluded":[]})
                spec["members"] = sorted(set(spec["members"]) | keys)
                spec["excluded"] = sorted(set(spec["excluded"]) - keys)
                message = f"已将 {len(keys)} 个 Skill 加入「{name}」；其他组保持不变。"
            elif action in {"remove","rename","delete"}:
                if name not in groups:
                    raise ValueError("分组已不存在，请刷新。")
                spec = groups[name]
                if action == "remove":
                    removed = skill_groups.remove_members(spec, {key: records[key] for key in keys})
                    message = f"已从「{name}」移除 {removed} 个 Skill，仅解除该组关联。"
                elif action == "rename":
                    renamed = skill_groups.valid_name(new_name or "")
                    if any(n != name and n.casefold() == renamed.casefold() for n in groups):
                        raise ValueError("已存在同名分组，请换一个名称。")
                    groups[renamed] = groups.pop(name)
                    name = renamed
                    message = f"分组已改名为「{renamed}」。"
                else:
                    if spec.get("automatic"):
                        state["suppressed_auto"] = sorted(set(state["suppressed_auto"]) | {spec["automatic"]})
                    del groups[name]
                    message = f"已删除「{name}」组。Skill 文件、开关和其他分组均未改变。"
            else:
                for spec in groups.values():
                    skill_groups.remove_members(spec, {key: records[key] for key in keys})
                message = f"已清除 {len(keys)} 个 Skill 的分组关联。"
            skill_groups.save(home,state,original)
        return {"ok":True,"status":"grouped","group":name,"previous_group":group,"action":action,"message":message}
    except (OSError, RuntimeError, UnicodeError, ValueError) as exc:
        return {"ok":False,"status":"group-error","message":f"分组未保存：{exc}"}


def assign_group(skill_paths: list[str], group: str | None, codex_dir: str | None = None) -> dict[str, Any]:
    return edit_group("add" if group is not None else "reset",group or "",skill_paths,codex_dir=codex_dir)


def set_group_enabled(group: str, enabled: bool, codex_dir: str | None = None) -> dict[str, Any]:
    """Change all writable group members in one config write."""
    home = codex_files.codex_home_from(codex_dir)
    try:
        if not group or group in skill_groups.RESERVED:
            raise ValueError("请先选择一个 Skill 分组。")
        with codex_files.codex_transaction_lock(home):
            snapshot = list_skills(str(home))
            if not snapshot.get("ok") or snapshot.get("group_warning") or not snapshot["config_editable"]:
                raise ValueError(snapshot.get("error") or snapshot.get("group_warning") or snapshot.get("config_warning"))
            all_members = [item for item in snapshot["skills"] if group in item["groups"]]
            members = [item for item in all_members if item["toggleable"]]
            if not members:
                raise ValueError("该分组没有可切换的 Skill。")
            targets = [(Path(item["path"]), item["name"]) for item in members]
            for target, _ in targets:
                codex_files._assert_no_reparse_target(target, "分组开关目标")
                if not target.is_file():
                    raise ValueError("分组成员已变化，请刷新列表。")
            config = home / "config.toml"
            original, text, bom = _read_config_for_write(config)
            updated = skill_config.set_switches(text, targets, enabled, home)
            _commit_config(config, original, updated, bom)
        skipped = len(all_members) - len(members)
        suffix = f"另跳过 {skipped} 个只读 Skill。" if skipped else ""
        verb = "启用" if enabled else "停用"
        return {"ok": True, "status": "updated", "count": len(members),
                "message": f"已{verb}「{group}」组的 {len(members)} 个 Skill。{suffix}"}
    except (OSError, RuntimeError, UnicodeError, ValueError) as exc:
        return {"ok": False, "status": "group-error", "message": f"分组开关未修改：{exc}"}


def set_enabled(skill_path: str, enabled: bool, codex_dir: str | None = None) -> dict[str, Any]:
    home = codex_files.codex_home_from(codex_dir)
    target = Path(skill_path)
    if not target.is_absolute():
        target = home / "skills" / target
    target = Path(os.path.abspath(target))
    if target.name.casefold() != "skill.md" or not target.is_file():
        return {"ok": False, "status": "invalid", "message": "目标不是有效的 SKILL.md 文件。"}
    if not any(target.parent.is_relative_to(root) for root in (*_personal_skill_roots(home), *_official_roots(home))):
        return {"ok": False, "status": "invalid", "message": "目标不在 Codex Skill 目录中。"}
    try:
        with codex_files.codex_transaction_lock(home):
            codex_files._assert_no_reparse_target(target, "Skill 开关目标")
            if not target.is_file():
                raise ValueError("目标 Skill 已不存在，请刷新列表。")
            config = home / "config.toml"
            original, text, bom = _read_config_for_write(config)
            name, _ = _frontmatter(target.parent)
            updated = skill_config.set_switches(text, [(target, name)], enabled, home)
            _commit_config(config, original, updated, bom)
    except tomllib.TOMLDecodeError as exc:
        return {"ok": False, "status": "config-error", "message": f"原 config.toml 无法解析，未修改：{exc}"}
    except (OSError, RuntimeError, UnicodeError, ValueError) as exc:
        return {"ok": False, "status": "error", "message": f"修改 Skill 开关失败：{exc}"}
    return {"ok": True, "status": "updated", "enabled": enabled, "path": str(target),
            "message": f"已{'启用' if enabled else '停用'} {target.parent.name}。"}


def _personal_delete_target(skill_path: str, home: Path) -> Path:
    """Validate an individual personal directory without following aliases."""
    skills_root = codex_files.codex_skills_path(home).absolute()
    target = Path(skill_path)
    if not target.is_absolute():
        target = skills_root / target
    target = Path(os.path.abspath(target))
    roots = [root for root in _personal_skill_roots(home)
             if target.parent != root and target.parent.is_relative_to(root)]
    roots.sort(key=lambda x: len(x.parts), reverse=True)
    relative = target.parent.relative_to(roots[0]) if roots else None
    if (target.name.casefold() != "skill.md" or not relative
            or any(part.startswith(".") for part in relative.parts)
            or any(target.is_relative_to(root) for root in _official_roots(home))):
        raise ValueError("仅允许删除个人 Skill；官方 Skill 不可删除。")
    codex_files._assert_no_reparse_target(target, "待删除 Skill")
    if not target.is_file():
        raise ValueError("目标 Skill 已不存在或不是有效的 SKILL.md 文件，请刷新列表。")
    for parent in target.parent.parents:
        if parent == roots[0]:
            break
        if (parent / "SKILL.md").is_file():
            raise ValueError("目标位于另一个 Skill 的目录内，不能单独删除。")
    return target.parent


def _validate_delete_tree(directory: Path) -> None:
    """Preflight the complete tree, rejecting symlinks and reparse points."""
    def fail(error: OSError) -> None:
        raise error

    for current, folders, files in os.walk(directory, followlinks=False, onerror=fail):
        path = Path(current)
        codex_files._assert_no_reparse_target(path, "待删除 Skill 目录")
        for name in folders + files:
            if codex_files._is_reparse_point(path / name):
                raise ValueError("Skill 目录内含符号链接或 Windows 重解析点，已拒绝删除。")


def _remove_tree(directory: Path) -> None:
    def retry_readonly(function, raw_path, error) -> None:
        if os.name != "nt" or not isinstance(error, PermissionError):
            raise error
        path = Path(os.path.abspath(raw_path))
        if not path.is_relative_to(directory):
            raise error
        codex_files._assert_no_reparse_target(path, "只读删除目标")
        info = path.lstat()
        if not info.st_file_attributes & stat.FILE_ATTRIBUTE_READONLY:
            raise error
        regular_file = (function in (os.unlink, os.remove) and stat.S_ISREG(info.st_mode)
                        and info.st_nlink == 1)
        empty_dir = function is os.rmdir and stat.S_ISDIR(info.st_mode)
        if not (regular_file or empty_dir):
            raise error
        path.chmod(info.st_mode | stat.S_IWRITE)
        function(raw_path)

    if sys.version_info >= (3, 12):
        shutil.rmtree(directory, onexc=retry_readonly)
    else:
        shutil.rmtree(directory, onerror=lambda fn, path, exc: retry_readonly(fn, path, exc[1]))


def delete_skill(skill_path: str, codex_dir: str | None = None) -> dict[str, Any]:
    """Permanently delete one confirmed personal Skill."""
    batch = delete_skills([skill_path], codex_dir)
    result = batch["results"][0]
    if result["ok"] and batch.get("warnings"):
        result["warning"] = "\n".join(batch["warnings"])
    return result


def delete_skills(skill_paths: list[str], codex_dir: str | None = None) -> dict[str, Any]:
    home = codex_files.codex_home_from(codex_dir)
    paths = list({_normalise_path(path, base=home / "skills"): path for path in skill_paths}.values())
    results: list[dict[str, Any]] = []
    warnings: list[str] = []
    deleted: list[Path] = []
    try:
        if not paths:
            raise ValueError("请先勾选要删除的个人 Skill。")
        for path in paths:
            _personal_delete_target(path, home)
        with codex_files.codex_transaction_lock(home):
            directories = [_personal_delete_target(path, home) for path in paths]
            for directory in directories:
                _validate_delete_tree(directory)
            targets = [directory / "SKILL.md" for directory in directories]
            config = home / "config.toml"
            original, text, bom = _read_config_for_write(config)
            # Check the whole config edit before removing any directory.
            resolved_paths: dict[str, str] = {}
            all_cleaned = skill_config.remove_switches(text, targets, config.parent, resolved_paths)
            groups_path = home / GROUPS_FILE
            group_error = None
            try:
                codex_files._assert_no_reparse_target(groups_path, "Skill 分组配置")
                original_groups = groups_path.read_bytes() if groups_path.exists() else None
                state = skill_groups.load(home)
            except (OSError, RuntimeError, ValueError) as exc:
                group_error = exc

            _commit_config(config, original, text, bom)  # Verify that the snapshot is still current.
            for path, directory, target in zip(paths, directories, targets):
                started = False
                try:
                    if _personal_delete_target(path, home) != directory:
                        raise ValueError("Skill 路径已变化，请刷新。")
                    _validate_delete_tree(directory)
                    started = True
                    _remove_tree(directory)
                except (OSError, RuntimeError, ValueError) as exc:
                    suffix = "可能已有部分文件被删除。" if started else "未删除此目录。"
                    results.append({"ok": False, "path": path, "status": "partial-delete" if started else "delete-refused",
                                    "message": f"删除失败：{exc}\n{suffix}"})
                else:
                    deleted.append(target)
                    results.append({"ok": True, "status": "deleted", "path": path, "name": directory.name,
                                    "directory": str(directory), "message": f"已永久删除 {directory.name}。"})

            if deleted:
                try:
                    cleaned = all_cleaned if len(deleted) == len(targets) else (
                        skill_config.remove_switches(text, deleted, config.parent, resolved_paths))
                    _commit_config(config, original, cleaned, bom)
                except (OSError, RuntimeError, ValueError) as exc:
                    warnings.append(f"目录已删除，但开关配置未清理：{exc}")
                try:
                    if group_error is not None:
                        raise group_error
                    if skill_groups.forget_paths(state, deleted):
                        skill_groups.save(home, state, original_groups)
                except (OSError, RuntimeError, ValueError) as exc:
                    warnings.append(f"目录已删除，但分组记录未清理：{exc}")
    except (OSError, RuntimeError, ValueError) as exc:
        message = f"删除未开始：{exc}"
        return {"ok": False, "started": False, "message": message, "deleted_count": 0,
                "results": [{"ok": False, "status": "delete-refused", "path": path, "message": message}
                            for path in paths]}
    failed = len(results) - len(deleted)
    message = f"已永久删除 {len(deleted)} 个个人 Skill。"
    if failed:
        message += f"有 {failed} 个未完成，请查看详情。"
    elif deleted:
        message += "重启 Codex 后刷新可用列表。"
    return {"ok": failed == 0, "message": message, "deleted_count": len(deleted),
            "results": results, "warnings": warnings}


