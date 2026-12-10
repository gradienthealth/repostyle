"""Groups a run's files into projects, each linted with its own settings."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from repostyle._shared import find_project_config
from repostyle.rules import Violation
from repostyle.runner import PARSE_FAILURE, lint_package, lint_path, resolve_rules


class Project(NamedTuple):
    """The files of one run that share a config root, and their rules."""

    root: Path
    """The directory that locates the project's package scan.

    It is the config file's directory, or for files with no repostyle settings
    above them, the directory of the argument that named them.
    """
    paths: tuple[Path, ...]
    """The project's files, in the order the run expanded them."""
    enabled: frozenset[str]
    promoted: frozenset[str]


def resolve_projects(
    paths: Sequence[Path], roots: Sequence[Path]
) -> tuple[Project, ...]:
    """Groups the expanded `paths` into projects and resolves each one's rules.

    A file belongs to the project of the nearest config file above it that
    holds repostyle settings, so a project nested in another's tree is its own
    project. Files with no settings above them group by the argument in `roots`
    that named them. The project config of every path and root argument is
    validated, so a bad setting in any of them fails the run before a file is
    linted.

    Raises:
        ValueError: When any of those config files holds an invalid setting.
    """
    configs = dict.fromkeys(find_project_config(path) for path in (*roots, *paths))
    rules = {config: resolve_rules(config) for config in configs}
    grouped: dict[Path, list[Path]] = {}
    for path in paths:
        grouped.setdefault(_project_root(path, roots), []).append(path)
    return tuple(
        Project(root, tuple(group), *rules[find_project_config(root)])
        for root, group in grouped.items()
    )


def _project_root(path: Path, roots: Sequence[Path]) -> Path:
    """Returns the directory the project holding `path` is rooted at."""
    config = find_project_config(path)
    if config is not None:
        return config.parent
    argument = next(
        root for root in roots if root == path or root in path.parents
    ).resolve()
    return argument if argument.is_dir() else argument.parent


def lint_projects(
    projects: Iterable[Project],
) -> Mapping[Path, Sequence[Violation]]:
    """Runs each project's package rules from its own root.

    Returns findings keyed by each path's resolved location.
    """
    return {
        path: violations
        for project in projects
        for path, violations in lint_package(
            project.paths, project.enabled, root_paths=[project.root]
        ).items()
    }


def baseline_rules(
    projects: Iterable[Project], roots: Sequence[Path]
) -> frozenset[str]:
    """Returns the rules a baseline over `projects` records as enabled.

    The first root's own project counts even when the run found no files in it,
    so a baseline over an empty tree still records the configured rules.
    """
    configured = resolve_rules(find_project_config(roots[0])).enabled
    return configured.union(*(project.enabled for project in projects))


def baseline_findings(
    projects: Iterable[Project],
    package: Mapping[Path, Sequence[Violation]],
) -> Mapping[Path, Sequence[Violation]]:
    """Returns every finding a baseline over `projects` would record, by path.

    Args:
        projects: The files the baseline covers, with each project's rules.
        package: The whole-package findings, keyed by resolved path.

    Raises:
        ValueError: A file does not parse, so its rule findings are unknown and
            recording none would erase its grandfathered counts.
    """
    findings = {
        path: sorted(
            set(lint_path(path, project.enabled)) | set(package.get(path.resolve(), []))
        )
        for project in projects
        for path in project.paths
    }
    unparsed = [
        str(path)
        for path, violations in findings.items()
        if any(violation.rule == PARSE_FAILURE for violation in violations)
    ]
    if unparsed:
        message = f"{', '.join(unparsed)} does not parse, so no baseline was written"
        raise ValueError(message)
    return findings
