"""Element-ordering rule: top-down by dependency, then order free choices.

Two structural conventions, both derived from the code itself rather than from
names. A module-level definition appears above the definitions it uses, so a
module reads top-down from its public surface into the helpers beneath it (the
newspaper layout); mutual-recursion cycles are exempt because no such order
exists. Where the dependency graph leaves the order free -- adjacent private
helpers or classes that do not reference each other -- they go alphabetically,
the one tie-break that stays stable as bodies change.

Within a class, methods run dunders, then public, then private, with the public
and private runs alphabetical; an enum whose members all carry explicit literal
values orders them alphabetically too. Public functions and module constants
are left to the author: a public surface often has a narrative order, and
constants carry implicit orders (a numeric id sequence, say) that a name sort
would destroy.
"""

from __future__ import annotations

import ast
import itertools
import symtable
from collections.abc import Iterator
from pathlib import Path

from repostyle._ast_helpers import SCOPE_DEF_NODES, is_dunder
from repostyle._shared import is_test_class, parse_python, walk_tree
from repostyle.rules._violation import RS_ELEMENT_ORDER, Violation

_ENUM_BASES = frozenset({"Enum", "IntEnum", "StrEnum", "Flag", "IntFlag", "ReprEnum"})


def check_class_member_order(path: Path, source: str) -> Iterator[Violation]:
    """Flags class methods out of band order, or enum members out of order."""
    tree = parse_python(path, source)
    if not isinstance(tree, ast.Module):
        return
    for node in walk_tree(tree):
        if isinstance(node, ast.ClassDef):
            yield from _enum_member_order(node)
            yield from _method_member_order(node)


def _enum_member_order(node: ast.ClassDef) -> Iterator[Violation]:
    """Flags an enum with explicit values whose members are out of order."""
    members = _enum_member_names(node)
    if members is None:
        return
    index = _first_descending(members)
    if index is not None:
        yield Violation(
            node.lineno,
            node.col_offset + 1,
            RS_ELEMENT_ORDER,
            f"enum '{node.name}' member '{members[index]}' is out of "
            + "alphabetical order; members with explicit values sort by name",
        )


def _enum_member_names(node: ast.ClassDef) -> list[str] | None:
    """Returns an enum's member names if every value is an explicit literal.

    Returns `None` when the class is not an enum or any member takes a computed
    value (`auto()`, an expression), since reordering would then change the
    values it assigns.
    """
    bases = {base.id for base in node.bases if isinstance(base, ast.Name)}
    bases |= {b.attr for b in node.bases if isinstance(b, ast.Attribute)}
    if not bases & _ENUM_BASES:
        return None
    members: list[str] = []
    for stmt in node.body:
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            target, value = stmt.target.id, stmt.value
        elif (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
        ):
            target, value = stmt.targets[0].id, stmt.value
        else:
            continue
        if is_dunder(target):
            continue
        if not isinstance(value, ast.Constant):
            return None
        members.append(target)
    return members


def _method_member_order(node: ast.ClassDef) -> Iterator[Violation]:
    """Flags class methods out of band, or unsorted within a band.

    A pytest test class is left alone: its methods follow the happy-path, edge,
    error scenario order, not an alphabetical one.
    """
    if is_test_class(node):
        return
    methods = [
        stmt
        for stmt in node.body
        if isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef)
    ]
    highest = 0
    for method in methods:
        band = _method_band(method)
        if band < highest:
            yield Violation(
                method.lineno,
                method.col_offset + 1,
                RS_ELEMENT_ORDER,
                f"method '{method.name}' is out of order; methods run "
                + "dunder, then public, then private",
            )
        highest = max(highest, band)
    for band in (1, 2):
        named = [method.name for method in methods if _method_band(method) == band]
        index = _first_descending(named)
        if index is not None:
            stmt = next(method for method in methods if method.name == named[index])
            yield Violation(
                stmt.lineno,
                stmt.col_offset + 1,
                RS_ELEMENT_ORDER,
                f"method '{named[index]}' should be ordered before "
                + f"'{named[index - 1]}'; methods sort by name in a band",
            )


def _first_descending(names: list[str]) -> int | None:
    """Returns the index of the first name sorting before its predecessor."""
    for index in range(1, len(names)):
        if names[index] < names[index - 1]:
            return index
    return None


def _method_band(node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """Ranks a method: dunders first, then public, then private."""
    if is_dunder(node.name):
        return 0
    return 2 if node.name.startswith("_") else 1


def check_module_element_order(path: Path, source: str) -> Iterator[Violation]:
    """Flags a top-level definition out of top-down or alphabetical order.

    A definition that sits above a definition using it is reported (a callee
    should follow its callers; mutual-recursion cycles exempt); adjacent
    independent private helpers or classes that are not alphabetical are
    reported too.
    """
    tree = parse_python(path, source)
    if not isinstance(tree, ast.Module):
        return
    body = _body_references(path, source, tree)
    forced = _forced_references(tree)
    reach = _reachability({name: body[name] | forced[name] for name in body})
    yield from _caller_precedes_callee(tree, body, forced, reach)
    yield from _local_alphabetical(tree, reach)


def _body_references(
    path: Path, source: str, tree: ast.Module
) -> dict[str, frozenset[str]]:
    """Maps each function or class to the module names its body reads.

    `symtable` resolves names against their scope, so a deferred body call is
    captured while a local that shadows a module name is not. A constant has no
    body and maps to the empty set.
    """
    names = _top_level_names(tree.body)
    children = {
        child.get_name(): child
        for child in symtable.symtable(source, str(path), "exec").get_children()
    }
    body: dict[str, frozenset[str]] = {}
    for name, _stmt in names.items():
        refs = _collect_global_refs(children[name]) if name in children else set[str]()
        body[name] = frozenset(refs & names.keys()) - {name}
    return body


def _caller_precedes_callee(
    tree: ast.Module,
    body: dict[str, frozenset[str]],
    forced: dict[str, frozenset[str]],
    reach: dict[str, set[str]],
) -> Iterator[Violation]:
    """Flags a function or class that a later definition calls from its body.

    Only body calls order top-down: a module constant stays at the head of the
    file whatever reads it, and a base class, decorator, or default argument
    must precede the definition that names it, so neither is asked to move
    below its user.
    """
    names = _top_level_names(tree.body)
    position = {name: index for index, name in enumerate(names)}
    reported: set[str] = set()
    for user in names:
        for used in body[user]:
            if not isinstance(names[used], SCOPE_DEF_NODES) or used in forced[user]:
                continue
            same_cycle = user in reach[used]
            if (
                position[used] < position[user]
                and not same_cycle
                and used not in reported
            ):
                reported.add(used)
                stmt = names[used]
                yield Violation(
                    stmt.lineno,
                    stmt.col_offset + 1,
                    RS_ELEMENT_ORDER,
                    f"'{used}' is used by '{user}' below it; order a "
                    + "caller above the definitions it uses",
                )


def _collect_global_refs(table: symtable.SymbolTable) -> set[str]:
    """Returns the module globals a symbol table and its nested scopes read.

    `symtable` resolves each name against its scope, so a parameter or local
    that shadows a module name is not reported -- only true global references
    are, which keeps the dependency graph free of phantom edges. An annotation
    scope is skipped: it holds the annotations Python 3.14 defers, which run on
    introspection rather than when the body does, and which a module importing
    `from __future__ import annotations` never compiles at all.
    """
    names = {symbol.get_name() for symbol in table.get_symbols() if symbol.is_global()}
    for child in table.get_children():
        if child.get_type() is not symtable.SymbolTableType.ANNOTATION:
            names |= _collect_global_refs(child)
    return names


def _forced_references(tree: ast.Module) -> dict[str, frozenset[str]]:
    """Maps each top-level name to the names it reads at definition time.

    A class's bases, a function's decorators and default arguments, and a
    constant's value are all evaluated where the statement is written, so the
    names they read must be defined above it.
    """
    names = _top_level_names(tree.body)
    forced: dict[str, frozenset[str]] = {}
    for name, stmt in names.items():
        refs = {
            node.id
            for parent in _definition_time_nodes(stmt)
            for node in ast.walk(parent)
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
        }
        forced[name] = frozenset(refs & names.keys()) - {name}
    return forced


def _definition_time_nodes(stmt: ast.stmt) -> list[ast.AST]:
    """Returns the parts of a statement evaluated when the statement runs."""
    nodes: list[ast.AST] = []
    if isinstance(stmt, SCOPE_DEF_NODES):
        nodes.extend(stmt.decorator_list)
    if isinstance(stmt, ast.ClassDef):
        nodes.extend(stmt.bases)
        nodes.extend(keyword.value for keyword in stmt.keywords)
        # A class body runs when the class statement does, so its field
        # annotations and attribute defaults are evaluated at definition time
        # and their names must precede the class, exactly like a base or
        # decorator. Only the bodies of nested defs defer, and recursing leaves
        # those out.
        for child in stmt.body:
            nodes.extend(_definition_time_nodes(child))
    if isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef):
        defaults = (*stmt.args.defaults, *stmt.args.kw_defaults)
        nodes.extend(default for default in defaults if default is not None)
        # Parameter and return annotations are evaluated when the `def` runs,
        # so a class named in a signature must precede the function, exactly
        # like a default argument.
        if stmt.returns is not None:
            nodes.append(stmt.returns)
        args = stmt.args
        every_arg = (
            *args.posonlyargs,
            *args.args,
            *args.kwonlyargs,
            args.vararg,
            args.kwarg,
        )
        nodes.extend(
            arg.annotation
            for arg in every_arg
            if arg is not None and arg.annotation is not None
        )
    if isinstance(stmt, ast.AnnAssign):
        nodes.append(stmt.annotation)
        if stmt.value is not None:
            nodes.append(stmt.value)
    elif isinstance(stmt, ast.Assign):
        nodes.append(stmt.value)
    return nodes


def _local_alphabetical(
    tree: ast.Module, reach: dict[str, set[str]]
) -> Iterator[Violation]:
    """Flags adjacent same-kind definitions left free but not alphabetical."""
    nodes = _top_level_names(tree.body)
    names = list(nodes)
    for earlier, later in itertools.pairwise(names):
        kind = _alpha_kind(nodes[earlier])
        if kind is None or kind != _alpha_kind(nodes[later]):
            continue
        if later in reach[earlier] or earlier in reach[later]:
            continue
        if later < earlier:
            stmt = nodes[later]
            yield Violation(
                stmt.lineno,
                stmt.col_offset + 1,
                RS_ELEMENT_ORDER,
                f"{kind} '{later}' should be ordered before '{earlier}'; "
                + f"independent {kind}s go alphabetically",
            )


def _alpha_kind(stmt: ast.stmt) -> str | None:
    """Returns a statement's alphabetised kind, or `None` to leave it free.

    Private helper functions and classes are alphabetised where the dependency
    graph allows; public functions, constants, and pytest test classes (ordered
    to mirror their subjects, not by name) are not.
    """
    if isinstance(stmt, ast.ClassDef):
        return None if is_test_class(stmt) else "class"
    if (
        isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef)
        and stmt.name.startswith("_")
        and not is_dunder(stmt.name)
    ):
        return "private helper"
    return None


def _reachability(deps: dict[str, frozenset[str]]) -> dict[str, set[str]]:
    """Maps each name to every name reachable from it, transitively.

    A name in a dependency cycle reaches itself, so two names reach each other
    exactly when they share a cycle -- the test both the cycle exemption and
    the independence check rely on.
    """
    closure = {name: set(targets) for name, targets in deps.items()}
    changed = True
    while changed:
        changed = False
        for name, reached in closure.items():
            expanded = reached.union(*(closure.get(target, ()) for target in reached))
            if expanded != reached:
                closure[name] = expanded
                changed = True
    return closure


def _top_level_names(body: list[ast.stmt]) -> dict[str, ast.stmt]:
    """Maps each top-level binding name to the statement that defines it."""
    names: dict[str, ast.stmt] = {}
    for stmt in body:
        if isinstance(stmt, SCOPE_DEF_NODES):
            names[stmt.name] = stmt
        elif isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name):
                    names[target.id] = stmt
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            names[stmt.target.id] = stmt
    return names
