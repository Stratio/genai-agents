#!/usr/bin/env python3
"""check-opencode-config.py — Checks the agents' OpenCode config against what the Stratio sandbox
(OpenCode 2) needs from a bundle, while it stays in the 1.x format that OpenCode 2 still reads.

- Shell rules (`bash`/`shell`) only in the root `permission`: never per agent, in `opencode.json`
  or in a markdown agent's frontmatter. RTK rewrites shell commands and respects only the rules
  it can read, and OpenCode 1.x does not give it the agent.
- No OpenCode plugins: the sandbox loads none from a project, and a `-<id>` or `-*` entry in
  `plugins` turns off the ones it loads itself.
- No key OpenCode 2 drops (`packages/core/src/config/normalize.ts`, 2.4.3).

Usage:
  bin/check-opencode-config.py              # check agents/*
  bin/check-opencode-config.py --self-test  # check the checker

Exit code: 0 if OK, 1 if any error.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

SHELL_KEYS = {"bash", "shell"}
PLUGIN_KEYS = {"plugin", "plugins"}
# Keys OpenCode 2.4.3 drops (normalize.ts): unsupportedTopLevel, unsupportedExperimental,
# unsupportedProvider and unsupportedModel.
DROPPED_TOP_LEVEL = {"logLevel", "server", "subagent_depth", "layout"}
DROPPED_EXPERIMENTAL = {
    "disable_paste_summary",
    "batch_tool",
    "openTelemetry",
    "primary_tools",
    "continue_loop_on_deny",
}
DROPPED_PROVIDER = {"id", "whitelist", "blacklist"}
DROPPED_MODEL = {"release_date", "attachment", "reasoning", "temperature", "experimental"}

FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---", re.S)


def _has_shell_rule(permission: object) -> bool:
    """A permission map (1.x) or rule list (2.x) that says something about the shell."""
    if isinstance(permission, dict):
        return bool(SHELL_KEYS & permission.keys())
    if isinstance(permission, list):
        return any(isinstance(r, dict) and r.get("action") in SHELL_KEYS for r in permission)
    return False


def config_errors(config: object) -> list[str]:
    if not isinstance(config, dict):
        return ["the root is not an object"]
    errors = []
    for key in sorted(PLUGIN_KEYS & config.keys()):
        errors.append(f"`{key}`: a bundle carries no OpenCode plugins")
    for key in sorted(DROPPED_TOP_LEVEL & config.keys()):
        errors.append(f"`{key}`: OpenCode 2 drops it")
    experimental = config.get("experimental")
    if isinstance(experimental, dict):
        for key in sorted(DROPPED_EXPERIMENTAL & experimental.keys()):
            errors.append(f"`experimental.{key}`: OpenCode 2 drops it")
    providers = config.get("provider")
    if isinstance(providers, dict):
        for pid, provider in providers.items():
            if not isinstance(provider, dict):
                continue
            for key in sorted(DROPPED_PROVIDER & provider.keys()):
                errors.append(f"`provider.{pid}.{key}`: OpenCode 2 drops it")
            models = provider.get("models")
            for mid, model in (models.items() if isinstance(models, dict) else ()):
                for key in sorted(DROPPED_MODEL & (model.keys() if isinstance(model, dict) else set())):
                    errors.append(f"`provider.{pid}.models.{mid}.{key}`: OpenCode 2 drops it")
    for section in ("agent", "agents"):
        agents = config.get(section)
        for aid, agent in (agents.items() if isinstance(agents, dict) else ()):
            if not isinstance(agent, dict):
                continue
            for key in ("permission", "permissions"):
                if _has_shell_rule(agent.get(key)):
                    errors.append(f"`{section}.{aid}.{key}`: shell rules go in the root `permission`")
    return errors


def markdown_agent_errors(text: str) -> list[str]:
    match = FRONTMATTER_RE.match(text)
    if not match:
        return []
    lines = match.group(1).splitlines()
    in_permission = False
    for line in lines:
        if re.match(r"^permissions?:", line):
            in_permission = True
        elif line and not line[0].isspace():
            in_permission = False
        elif in_permission and re.match(r"^\s+[\"']?(bash|shell)[\"']?\s*:", line):
            return ["frontmatter `permission`: shell rules go in the root `permission` of opencode.json"]
    return []


def check_agent(agent_dir: Path) -> list[str]:
    errors = []
    config_file = agent_dir / "opencode.json"
    if config_file.is_file():
        try:
            config = json.loads(config_file.read_text())
        except json.JSONDecodeError as e:
            errors.append(f"{config_file.relative_to(REPO_ROOT)}: invalid JSON ({e})")
        else:
            errors += [f"{config_file.relative_to(REPO_ROOT)}: {e}" for e in config_errors(config)]
    for folder in ("agent", "agents"):
        for md in sorted((agent_dir / ".opencode" / folder).glob("**/*.md")):
            errors += [f"{md.relative_to(REPO_ROOT)}: {e}" for e in markdown_agent_errors(md.read_text())]
    return errors


def self_test() -> None:
    ok = {
        "permission": {"bash": {"*": "allow"}, "task": "allow"},
        "mcp": {"x": {"type": "remote", "url": "{env:X}", "timeout": 90000}},
    }
    assert config_errors(ok) == []
    assert config_errors({"plugin": ["-*"]})
    assert config_errors({"plugins": []})
    assert config_errors({"logLevel": "DEBUG"})
    assert config_errors({"experimental": {"batch_tool": True}})
    assert config_errors({"provider": {"p": {"whitelist": []}}})
    assert config_errors({"provider": {"p": {"models": {"m": {"temperature": True}}}}})
    assert config_errors({"agent": {"build": {"permission": {"bash": {"rm *": "deny"}}}}})
    assert config_errors({"agents": {"b": {"permissions": [{"action": "shell", "effect": "deny"}]}}})
    assert config_errors({"agent": {"build": {"permission": {"edit": "deny"}}}}) == []
    assert markdown_agent_errors("---\npermission:\n  bash:\n    '*': ask\n---\nbody")
    assert markdown_agent_errors("---\npermission:\n  edit: deny\nmode: subagent\n---\nbash: x")  == []
    assert markdown_agent_errors("no frontmatter") == []
    print("==> check-opencode-config self-test OK")


def main() -> int:
    if "--self-test" in sys.argv[1:]:
        self_test()
        return 0
    errors = []
    for agent_dir in sorted(p for p in (REPO_ROOT / "agents").iterdir() if p.is_dir()):
        errors += check_agent(agent_dir)
    for e in errors:
        print(f"  ERROR: {e}", file=sys.stderr)
    if not errors:
        print("  [OK] OpenCode config of every agent")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
