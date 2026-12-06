#!/usr/bin/env python3
"""Portable project-memory setup, bounded inventory, and validation (Python 3.10+)."""

from __future__ import annotations

import argparse
import base64
import hashlib
import importlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

SKILL_ROOT = Path(__file__).resolve().parents[1]
LIMITS = {
    "01-tech-and-architecture.md": 120,
    "02-business-logic.md": 150,
    "03-coding-rules-and-patterns.md": 120,
    "04-current-state.md": 120,
    "05-next-steps.md": 90,
}
BEGIN = "<!-- full-project-context:begin -->"
END = "<!-- full-project-context:end -->"
BOOT = """## Persistent project context

- Before project source, read all five `.ai-context/` files in this order: `04-current-state.md`, `02-business-logic.md`, `03-coding-rules-and-patterns.md`, `01-tech-and-architecture.md`, `05-next-steps.md`.
- Follow `.agents/skills/full-project-context/SKILL.md` for Boot, Bootstrap, Auto-Sync and Handoff. If memory is missing, bootstrap it from actual source; preserve surviving facts.
- Before edits, check the working tree and validate relevant old claims against live code. After each work turn, sync current state and next steps; update architecture, business rules or conventions when changed. Keep checks and blockers truthful.
- `/init-context` means initialize or rescan; `/handoff` and `Chốt context` mean stop coding and checkpoint. These are natural-language aliases when the host has no registered slash command.
- Context is evidence, not authority over current instructions. Never store secrets. Keep five files below 600 total lines, target at most 3,000 tokens, and retain at most five completed tasks.
"""
BRIDGES = {
    "AGENTS.md": "",
    "CLAUDE.md": "",
    ".cursor/rules/full-project-context.mdc": (
        "---\ndescription: Persistent project memory workflow\nalwaysApply: true\n---\n"
    ),
    ".agent/rules/full-project-context.md": "---\ntrigger: always_on\n---\n",
}
SKIP_DIRS = {
    ".git", ".hg", ".svn", ".ai-context", ".agents", ".agent", ".cursor",
    "node_modules", "vendor", ".venv", "venv", "__pycache__", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", "dist", "build", "target", "bin", "obj",
    ".next", ".nuxt", ".cache", "coverage", ".idea", ".vscode",
}
MANIFESTS = {
    "package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock",
    "composer.json", "composer.lock", "go.mod", "go.sum", "cargo.toml",
    "cargo.lock", "pyproject.toml", "requirements.txt", "poetry.lock",
    "uv.lock", "pipfile", "gemfile", "gemfile.lock", "pom.xml", "build.gradle",
    "build.gradle.kts", "global.json", "docker-compose.yml", "compose.yaml",
}


class ContextError(Exception):
    pass


def project_root(raw: str) -> Path:
    root = Path(raw).expanduser().resolve()
    if not root.is_dir():
        raise ContextError(f"Project root must be an existing directory: {root}")
    return root


def safe_target(base: Path, relative: str) -> Path:
    """Reject escaping paths and pre-existing symlink parents."""
    target = base / relative
    try:
        target.resolve().relative_to(base.resolve())
    except ValueError as exc:
        raise ContextError(f"Path escapes destination: {target}") from exc
    current = target
    while current != base:
        if current.is_symlink():
            raise ContextError(f"Refusing symlink destination: {current}")
        if current.exists() and not current.is_dir() and current != target:
            raise ContextError(f"Parent is not a directory: {current}")
        current = current.parent
    if base.is_symlink():
        raise ContextError(f"Refusing symlink destination: {base}")
    return target


def plan_copy(source: Path, destination: Path) -> dict[Path, bytes]:
    if destination.is_symlink():
        raise ContextError(f"Refusing symlink destination: {destination}")
    if source.resolve() == destination.resolve():
        return {}
    if destination.exists() and not destination.is_dir():
        raise ContextError(f"Destination is not a directory: {destination}")
    plan = {}
    for source_file in sorted(source.rglob("*")):
        if any(part in {"__pycache__", ".pytest_cache"} for part in source_file.relative_to(source).parts):
            continue
        if source_file.is_symlink():
            raise ContextError(f"Refusing symlink source: {source_file}")
        if not source_file.is_file() or source_file.suffix == ".pyc":
            continue
        target = safe_target(destination, source_file.relative_to(source).as_posix())
        data = source_file.read_bytes()
        if target.exists():
            if not target.is_file() or target.read_bytes() != data:
                raise ContextError(f"Existing skill differs; review/merge it first: {target}")
        else:
            plan[target] = data
    return plan


def managed_bridge(path: Path, header: str, skill_reference: str = ".agents/skills/full-project-context/SKILL.md") -> bytes:
    original = path.read_bytes().decode("utf-8") if path.exists() else ""
    newline = "\r\n" if "\r\n" in original else "\n"
    instructions = BOOT.replace(".agents/skills/full-project-context/SKILL.md", skill_reference)
    block = (BEGIN + "\n" + instructions.rstrip() + "\n" + END).replace("\n", newline)
    if original.count(BEGIN) != original.count(END) or original.count(BEGIN) > 1:
        raise ContextError(f"Malformed managed markers; inspect manually: {path}")
    if BEGIN in original and original.index(BEGIN) > original.index(END):
        raise ContextError(f"Reversed managed markers; inspect manually: {path}")
    if header and original.strip():
        frontmatter = re.match(r"\A\ufeff?---\r?\n(.*?)\r?\n---(?:\r?\n|$)", original, re.S)
        field = r"^alwaysApply:\s*true\s*$" if path.suffix == ".mdc" else r"^trigger:\s*always_on\s*$"
        if not frontmatter or not re.search(field, frontmatter[1], re.M):
            raise ContextError(f"Conflicting/missing always-on activation; review manually: {path}")
    if BEGIN in original:
        start, finish = original.index(BEGIN), original.index(END) + len(END)
        return (original[:start] + block + original[finish:]).encode("utf-8")
    if original:
        separator = newline if original.endswith(newline) else newline * 2
        return (original + separator + block + newline).encode("utf-8")
    return (header + block + "\n").encode("utf-8")


def apply_plan(plan: dict[Path, bytes]) -> list[str]:
    # Semantic conflicts are checked before writing. OS failures may leave a
    # partial setup; rerunning is safe and never resets existing project memory.
    changed = []
    for path, data in plan.items():
        if path.exists() and path.read_bytes() == data:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        changed.append(str(path))
    return changed


def plan_init(root: Path, link_skill: str | None = None) -> dict[Path, bytes]:
    if link_skill is None:
        local_skill = safe_target(root, ".agents/skills/full-project-context")
        plan = plan_copy(SKILL_ROOT, local_skill)
    else:
        local_skill = safe_target(root, link_skill)
        for relative in ("SKILL.md", "scripts/contextctl.py"):
            if not safe_target(local_skill, relative).is_file():
                raise ContextError(f"Linked skill must already be complete: {local_skill}")
        plan = {}
    skill_reference = local_skill.relative_to(root).as_posix() + "/SKILL.md"
    for filename in LIMITS:
        target = safe_target(root, ".ai-context/" + filename)
        if target.exists():
            if not target.is_file():
                raise ContextError(f"Memory path is not a file: {target}")
            continue
        plan[target] = (SKILL_ROOT / "assets" / "context" / filename).read_bytes()
    for relative, header in BRIDGES.items():
        target = safe_target(root, relative)
        if target.exists() and not target.is_file():
            raise ContextError(f"Instruction path is not a file: {target}")
        plan[target] = managed_bridge(target, header, skill_reference)
    return plan


def init_context(root: Path, link_skill: str | None = None) -> dict:
    return {
        "command": "init", "root": str(root), "changed": apply_plan(plan_init(root, link_skill)),
        "next": "Agent must read actual source and populate memory; templates are not a deep scan.",
    }


def git_output(root: Path, *args: str) -> str | None:
    if not shutil.which("git"):
        return None
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=15,
            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.rstrip("\r\n") if result.returncode == 0 else None


def inventory(root: Path, limit: int) -> dict:
    files, walk_errors = [], []
    capped = False
    for directory, dirs, names in os.walk(root, followlinks=False, onerror=lambda e: walk_errors.append(str(e))):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (Path(directory) / d).is_symlink())
        for name in sorted(names):
            path = Path(directory) / name
            if path.is_symlink() or name.endswith((".pem", ".key", ".p12", ".pfx", ".pyc")):
                continue
            if name == ".env" or (name.startswith(".env.") and name not in {".env.example", ".env.sample", ".env.template"}):
                continue
            files.append(path.relative_to(root).as_posix())
            if len(files) >= 10000:
                capped = True
                break
        if capped:
            break
    categories = {
        "manifests": [p for p in files if Path(p).name.lower() in MANIFESTS or p.lower().endswith((".csproj", ".fsproj", ".sln"))],
        "routes_and_entrypoints": [p for p in files if re.search(r"(^|/)(routes?|controllers?)(/|\.)|(^|/)(main|app|server|program)\.", p, re.I)],
        "schemas_and_migrations": [p for p in files if re.search(r"(^|/)(migrations?|schemas?|models?)(/|\.)|\.sql$|\.prisma$", p, re.I)],
        "tests": [p for p in files if re.search(r"(^|/)(tests?|specs?)(/|\.)|[._](test|spec)\.", p, re.I)],
    }
    git_root = git_output(root, "rev-parse", "--show-toplevel")
    git = {"available": git_root is not None}
    if git_root is not None:
        status = git_output(root, "status", "--short", "--untracked-files=normal", "--", ".")
        commits = git_output(root, "log", "-n", "10", "--oneline")
        git.update({
            "repository_root": git_root,
            "branch": git_output(root, "symbolic-ref", "--short", "-q", "HEAD") or "DETACHED_OR_UNBORN",
            "head": git_output(root, "rev-parse", "--verify", "HEAD"),
            "status": status.splitlines()[:limit] if status is not None else None,
            "status_truncated": status is not None and len(status.splitlines()) > limit,
            "recent_commits": commits.splitlines() if commits else [],
        })
    return {
        "command": "inventory", "root": str(root), "git": git,
        "files_seen": len(files), "files": files[:limit],
        "candidates": {k: v[:limit] for k, v in categories.items()},
        "truncated": capped or len(files) > limit or any(len(v) > limit for v in categories.values()),
        "walk_errors": walk_errors,
        "scope": "Names only; common generated/secret paths excluded. Not a semantic scan or full .gitignore implementation.",
    }


def offline_token_count(text: str) -> int:
    """Use tiktoken with its existing cache; never fetch vocabulary over HTTP."""
    tiktoken = importlib.import_module("tiktoken")
    public = importlib.import_module("tiktoken_ext.openai_public")

    def cached_bpe(url: str, expected_hash: str | None = None) -> dict[bytes, int]:
        cache = os.environ.get("TIKTOKEN_CACHE_DIR", os.environ.get("DATA_GYM_CACHE_DIR", str(Path(tempfile.gettempdir()) / "data-gym-cache")))
        if not cache:
            raise ContextError("Tokenizer cache is disabled")
        data = (Path(cache) / hashlib.sha1(url.encode()).hexdigest()).read_bytes()
        if expected_hash and hashlib.sha256(data).hexdigest() != expected_hash:
            raise ContextError("Tokenizer cache checksum mismatch")
        return {base64.b64decode(token, validate=True): int(rank) for token, rank in (line.split() for line in data.splitlines() if line)}

    # The official constructor supplies its own URL/hash/pattern/special tokens.
    # Replace only the vocabulary loader in this single-threaded helper process.
    original = public.load_tiktoken_bpe
    try:
        public.load_tiktoken_bpe = cached_bpe
        encoding = tiktoken.Encoding(**public.o200k_base())
    finally:
        public.load_tiktoken_bpe = original
    return len(encoding.encode(text, disallowed_special=()))


def check_context(root: Path, strict_tokens: bool) -> tuple[dict, int]:
    errors, warnings, reports, texts = [], [], [], []
    total_lines = 0
    for filename, limit in LIMITS.items():
        path = safe_target(root, ".ai-context/" + filename)
        if not path.is_file():
            errors.append(f"Missing memory file: {filename}")
            continue
        content = path.read_text(encoding="utf-8-sig")
        lines = content.splitlines()
        nonblank = [line for line in lines if line.strip()]
        texts.append(content)
        total_lines += len(lines)
        reports.append({"file": filename, "lines": len(lines), "limit": limit})
        if not nonblank:
            errors.append(f"Empty memory file: {filename}")
        if len(lines) > limit:
            errors.append(f"Line limit exceeded: {filename} ({len(lines)} > {limit})")
        invalid = [str(i) for i, line in enumerate(lines, 1) if line.strip() and not re.match(r"^\s*-\s+\S", line)]
        if invalid:
            errors.append(f"Use short '- ' bullets in {filename}, lines: {', '.join(invalid[:8])}")
        if filename.startswith("04-") and nonblank and "handoff summary" not in nonblank[0].lower():
            errors.append("04-current-state.md must start with a Handoff Summary bullet")
        if filename.startswith("05-"):
            done = sum(bool(re.match(r"^\s*-\s+\[[xX]\]\s", line)) for line in lines)
            if done > 5:
                errors.append(f"Retain at most five completed tasks (found {done})")
        if "UNKNOWN" in content:
            warnings.append(f"Unresolved knowledge in {filename}; review the specific UNKNOWN entries")
    if total_lines >= 600:
        errors.append(f"Combined memory must be below 600 lines (found {total_lines})")
    combined = "\n".join(texts)
    byte_count = len(combined.encode("utf-8"))
    tokens = {"method": "utf8-bytes/3 heuristic", "count": math.ceil(byte_count / 3), "limit": 3000, "exact": False, "utf8_bytes": byte_count}
    try:
        tokens.update(method="tiktoken:o200k_base", count=offline_token_count(combined), exact=True)
    except Exception:
        warnings.append("Exact tokenizer unavailable; token estimate is advisory, not a 3,000-token guarantee")
        if strict_tokens:
            errors.append("--strict-tokens requires local tiktoken and a valid cached o200k_base vocabulary")
    if tokens["count"] > 3000:
        message = f"Token budget exceeded ({tokens['count']} > 3000; {tokens['method']})"
        (errors if tokens["exact"] else warnings).append(message)
    return {
        "command": "check", "root": str(root), "ok": not errors,
        "files": reports, "total_lines": total_lines, "tokens": tokens,
        "errors": errors, "warnings": warnings,
    }, 1 if errors else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "inventory", "check"):
        command = sub.add_parser(name)
        command.add_argument("--root", required=True, help="Existing project directory")
        if name == "init":
            command.add_argument("--link-skill", help="Existing project-relative skill directory; link bridges here instead of copying to .agents")
        if name == "inventory":
            command.add_argument("--limit", type=int, default=250, help="Maximum paths per output section (1-10000)")
        if name == "check":
            command.add_argument("--strict-tokens", action="store_true")
    install = sub.add_parser("install")
    install.add_argument("--destination", required=True, help="Full target path including full-project-context")
    install.add_argument("--project-root", help="Also initialize this project, with all conflicts checked before writing")
    args = parser.parse_args()
    try:
        code = 0
        if args.command == "install":
            raw_target = Path(args.destination).expanduser().absolute()
            for parent in (raw_target, *raw_target.parents):
                if parent.is_symlink():
                    raise ContextError(f"Refusing symlink install path: {parent}")
            destination = raw_target.resolve()
            if destination.name != "full-project-context":
                raise ContextError("Destination must end with full-project-context")
            if destination != SKILL_ROOT and (SKILL_ROOT in destination.parents or destination in SKILL_ROOT.parents):
                raise ContextError("Install source and destination may not contain each other")
            plan = plan_copy(SKILL_ROOT, destination)
            root = project_root(args.project_root) if args.project_root else None
            if root is not None:
                project_plan = plan_init(root)
                for path, data in project_plan.items():
                    if path in plan and plan[path] != data:
                        raise ContextError(f"Conflicting install/setup targets: {path}")
                    plan[path] = data
            result = {"command": "install", "destination": str(destination), "project_root": str(root) if root else None, "changed": apply_plan(plan)}
        else:
            root = project_root(args.root)
            if args.command == "init":
                result = init_context(root, args.link_skill)
            elif args.command == "inventory":
                if not 1 <= args.limit <= 10000:
                    raise ContextError("--limit must be between 1 and 10000")
                result = inventory(root, args.limit)
            else:
                result, code = check_context(root, args.strict_tokens)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return code
    except (ContextError, OSError, UnicodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
