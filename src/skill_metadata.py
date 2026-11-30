"""Read the YAML front matter at the top of a SKILL.md document."""
from __future__ import annotations

import re

import yaml


_FIELD = re.compile(r"^(name|description)[ \t]*:[ \t]*(.*)$")


def _legacy_fields(lines: list[str]) -> dict[str, str]:
    """Recover top-level strings from legacy front matter with unquoted colons."""
    starts = [i for i, line in enumerate(lines)
              if line and not line[0].isspace() and not line.startswith("#")]
    result = {}
    for start, end in zip(starts, [*starts[1:], len(lines)]):
        match = _FIELD.fullmatch(lines[start])
        if match is None:
            continue
        key, first = match.groups()
        try:
            parsed = yaml.load("\n".join(lines[start:end]), Loader=yaml.BaseLoader)
        except yaml.YAMLError:
            # Valid fields still get full YAML semantics. Keep a malformed
            # plain value as text instead of losing its name or description.
            parts = [first, *(line.strip() for line in lines[start + 1:end])]
            value = " ".join(re.split(r"(?:^|\s+)#", part, maxsplit=1)[0].strip()
                             for part in parts if part and not part.startswith("#")).strip()
        else:
            value = parsed.get(key) if isinstance(parsed, dict) else None
        if isinstance(value, str):
            result[key] = value
    return result


def parse_frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    if not lines or not re.fullmatch(r"---\s*(?:#.*)?", lines[0].lstrip("\ufeff")):
        return {}
    for end in range(1, len(lines)):
        if re.fullmatch(r"(?:---|\.\.\.)\s*(?:#.*)?", lines[end]):
            try:
                # Only metadata strings are used; do not construct Python objects.
                data = yaml.load("\n".join(lines[1:end]), Loader=yaml.BaseLoader)
            except yaml.YAMLError:
                return _legacy_fields(lines[1:end])
            if isinstance(data, dict):
                return {key: value for key, value in data.items() if isinstance(value, str)}
            return {}
    return {}
