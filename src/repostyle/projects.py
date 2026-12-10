"""Groups a run's files into projects, each linted with its own settings."""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from repostyle._shared import config_run, find_config_file, find_project_config
from repostyle.rules import Violation
from repostyle.runner import PARSE_FAILURE, lint_package, lint_path, resolve_rules


class Project(NamedTuple):
    """The files of one run that share a config root, and their rules."""

    root: Path
    """The directory the project's package rules scan.

    It is the directory of the config file holding the project's settings. For
    files with no settings above them, it is the directory of the nearest
    config file of any kind above the widest argument naming them, or of that
    argument itself.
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
    project. Files with no settings above them run every rule and group by the
    directory their package scan starts from. The project config of every path
    and root argument is validated, so a bad setting in any of them fails the
    run before a file is linted.

    Raises:
        ValueError: When any of those config files holds an invalid setting.
    """
    with config_run():
        configs = dict.fromkeys(find_project_config(path) for path in (*roots, *paths))
        rules = {config: resolve_rules(config) for config in configs}
        arguments: dict[Path, Path] = {}
        for root in roots:
            _ = arguments.setdefault(Path(os.path.abspath(root)), root)
        grouped: dict[tuple[Path, Path | None], list[Path]] = {}
        for path in paths:
            config = find_project_config(path)
            key = (_scan_root(path, config, arguments), config)
            grouped.setdefault(key, []).append(path)
    return tuple(
        Project(root, tuple(group), *rules[config])
        for (root, config), group in grouped.items()
    )


def _scan_root(path: Path, config: Path | None, arguments: Mapping[Path, Path]) -> Path:
    """Returns the directory the package scan covering `path` starts from.

    `arguments` maps each argument's absolute spelling to the argument, so the
    widest argument holding `path` is found by walking up from it.
    """
    if config is not None:
        return config.parent
    spelled = Path(os.path.abspath(path))
    widest = next(
        arguments[candidate]
        for candidate in reversed((spelled, *spelled.parents))
        if candidate in arguments
    )
    directory = (widest if widest.is_dir() else widest.parent).resolve()
    nearest = find_config_file(directory)
    return directory if nearest is None else nearest.parent


def lint_projects(
    projects: Iterable[Project],
) -> Mapping[Path, Sequence[Violation]]:
    """Runs each project's package rules from its own root.

    Returns findings keyed by each path's resolved location.
    """
    with config_run():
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
