"""Who calls whom.

There is no type checker here, so calls are matched to functions by what can be read off the
code: the class a method is in, what a file imports, and what a variable was made from. A call
that could mean several things is left out. Questions are built on these links, so a missing
one is better than a wrong one.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from functools import cached_property

from tree_sitter import Node

from .listing import bare_lines
from .model import Call, SourceFile, Unit, line, text
from .syntax import arguments, string_value

_ITSELF = {"self", "cls", "this", "$this", "super()", "super", "base", "parent", "static"}
_ABOVE = {"super()", "super", "base", "parent"}
# Names that every library has. `x.save()` says nothing about which `save` is meant.
_COMMON = frozenset(
    """
    get set add append push pop save update delete remove find filter map join split close open
    read write send json log print format run start stop next values keys items copy clear count
    index insert execute commit fetch render toString equals hashCode size length connect on emit
    then catch use test exec parse stringify load dump loads dumps create build init main name type
    id check apply call bind reset submit handle process update_one insert_one find_one findOne
    status redirect include sort reverse contains empty begin end front back first last all any
    exists sum min max mean fit predict transform forward show display setup teardown add_argument
    register login logout encode decode encrypt decrypt sign verify hash compare info error warning
    debug put post patch acquire release wait notify subscribe publish
    """.split()
)


@dataclass(frozen=True, eq=False)
class Link:
    """One function using another."""

    caller: Unit
    callee: Unit
    line: int
    order: int  # where in the file the call is finished, which is the order calls are made in
    passed: bool = False  # handed over by name, such as `onClick={save}`, and called later
    raised: bool = False  # made only to be thrown, such as `raise NotFound(…)`


class Graph:
    def __init__(self, units: dict[SourceFile, list[Unit]]) -> None:
        self._units = units
        self._functions: dict[tuple[str, str], list[Unit]] = defaultdict(list)
        self._classes: dict[tuple[str, str], list[Unit]] = defaultdict(list)
        self._methods: dict[tuple[Unit, str], list[Unit]] = defaultdict(list)
        self._imports: dict[SourceFile, dict[str, tuple[str, str]]] = {}
        self._made_from: dict[SourceFile, dict[str, str]] = {}
        self._uses: dict[Unit, list[Link]] = defaultdict(list)
        self._used_by: dict[Unit, list[Link]] = defaultdict(list)

        for members in units.values():
            for unit in members:
                key = (unit.lang.family, unit.name)
                if unit.kind == "class":
                    self._classes[key].append(unit)
                elif unit.is_code:
                    self._functions[key].append(unit)
        for file, members in units.items():
            classes = {unit.name: unit for unit in members if unit.kind == "class"}
            for unit in members:
                if unit.kind == "method":
                    home = classes.get(unit.owner) or self._class(unit.owner, file)
                    if home is not None:  # C++ often keeps the class in a header
                        self._methods[(home, unit.name)].append(unit)
        for file in units:
            self._imports[file] = _imports(file)
            self._made_from[file] = self._read_types(file)
        for members in units.values():
            for unit in members:
                self._link(unit)

    # ------------------------------------------------------------ what others ask for

    def uses(self, unit: Unit) -> list[Link]:
        """What a function calls, once each, in the order the calls are made."""
        return _once(self._uses[unit], key=lambda link: link.callee)

    def runs(self, unit: Unit) -> list[Link]:
        """The functions that a function runs itself, once each, in the order it does so."""
        return [
            link
            for link in self.uses(unit)
            if link.callee.is_code and not link.passed and not link.raised and not link.callee.is_accessor
        ]

    def used_by(self, unit: Unit) -> list[Link]:
        """Who calls a function, once each."""
        return _once(self._used_by[unit], key=lambda link: link.caller)

    def links(self) -> list[Link]:
        """Every place where one function uses another."""
        return [link for links in self._uses.values() for link in links]

    def class_named(self, name: str, near: SourceFile) -> Unit | None:
        return self._class(name, near)

    def method(self, owner: Unit, name: str, given: int | None = None) -> Unit | None:
        """A method of a class, looked up in the classes it is based on as well.

        Java, C# and C++ can have several with one name. `given`, the number of arguments,
        tells them apart.
        """
        seen: set[Unit] = set()
        queue = [owner]
        while queue:
            current = queue.pop(0)
            if current in seen:
                continue
            seen.add(current)
            if own := self._methods.get((current, name)):
                return next((unit for unit in own if len(unit.params) == given), own[0])
            queue += filter(None, (self._class(base, current.file) for base in current.bases))
        return None

    def resolve(self, name: str, unit: Unit) -> Unit | None:
        """The function or class that a bare name means inside a unit."""
        return self._bare(name, unit)

    def reference(self, node: Node, unit: Unit) -> Unit | None:
        """The function meant by `login` or `views.login`, without calling it."""
        if node.type == "identifier":
            return self._bare(text(node), unit)
        for owner, name in (("object", "attribute"), ("object", "property"), ("expression", "name")):
            named = node.child_by_field_name(name)
            if named is not None:
                receiver = text(node.child_by_field_name(owner))
                return self._target(Call(text(named), receiver, node), unit)
        return None

    def import_of(self, name: str, file: SourceFile) -> tuple[str, str] | None:
        """Where a name comes from: `from app.auth import bp` -> ("app.auth", "bp")."""
        found = self._imports[file].get(name)
        if found is None:
            return None
        module, original = found
        inside = f"{module}.{original}"  # `from app import users` can also mean a module
        if original and any(_is_module(other.path, inside) for other in self._units):
            return inside, ""
        return found

    def imports(self, file: SourceFile) -> set[tuple[str, str]]:
        return set(self._imports[file].values())

    def from_outside(self, file: SourceFile) -> set[str]:
        """The names in a file that were imported from a library, and not from the project."""
        return {
            local
            for local, (module, _) in self._imports[file].items()
            if not module.startswith((".", "@/", "~/", "/"))
            and re.split(r"[./]", module)[0] not in self._places
        }

    @cached_property
    def _places(self) -> frozenset[str]:
        """The names of all folders and files, which an import can begin with."""
        parts = {part for file in self._units for part in file.path.split("/")}
        return frozenset(part.rsplit(".", 1)[0] for part in parts)

    def is_module(self, file: SourceFile, module: str) -> bool:
        return _is_module(file.path, module)

    # ------------------------------------------------------------ building it

    def _link(self, unit: Unit) -> None:
        for call in unit.calls:
            callee = self._target(call, unit)
            if callee is not None and callee is not unit:
                above = call.node.parent
                raised = above is not None and above.type.startswith(("raise", "throw"))
                self._join(Link(unit, callee, call.line, call.node.end_byte, raised=raised))
        for node in unit.of(("identifier", "shorthand_property_identifier")):
            above = node.parent
            if above is None or above.type not in _HANDED_OVER:
                continue
            if above.type == "keyword_argument" and above.child_by_field_name("name") == node:
                continue
            callee = self._bare(text(node), unit)
            if callee is not None and callee.is_code and callee is not unit:
                self._join(Link(unit, callee, line(node), node.end_byte, passed=True))

    def _join(self, link: Link) -> None:
        self._uses[link.caller].append(link)
        self._used_by[link.callee].append(link)

    def _target(self, call: Call, unit: Unit) -> Unit | None:
        receiver, name = call.receiver.strip(), call.name
        given = len(arguments(call.node))
        if not receiver:
            return self._bare(name, unit, given)
        if receiver in _ITSELF or receiver.startswith("super("):
            home = self._class(unit.owner, unit.file) if unit.owner else None
            if home is None:
                return None
            if receiver in _ABOVE or receiver.startswith("super("):
                above = (self._class(base, unit.file) for base in home.bases)
                found = (self.method(base, name, given) for base in above if base is not None)
                return next(filter(None, found), None)
            return self.method(home, name, given)

        last = re.split(r"\.|->|::|\?\.", receiver)[-1].strip("$?!() ")
        head = re.split(r"\.|->|::|\?\.", receiver)[0].strip("$?!() ")
        imported = self._imports[unit.file].get(receiver) or self._imports[unit.file].get(head)
        if imported is not None and receiver in (head, last):
            module, original = imported
            if (home := self._class(original or last, unit.file)) is not None:
                return self.method(home, name, given)
            homes = [f"{module}/{original}", module] if original else [module]
            inside = [
                found
                for found in self._functions[(unit.lang.family, name)]
                if any(_is_module(found.file.path, home) for home in homes)
            ]
            return inside[0] if len(inside) == 1 else None
        if (home := self._class(last, unit.file)) is not None and last[:1].isupper():
            return self.method(home, name, given)
        if (made_from := self._type_of(last, unit.file, head in _ITSELF)) is not None:
            return self.method(made_from, name, given)
        target = call.node.child_by_field_name("function")
        if target is not None and target.type == "qualified_identifier":
            return None  # `std::to_string` belongs to a namespace that is not here
        candidates = self._functions[(unit.lang.family, name)]
        if len(candidates) != 1 or name in _COMMON or candidates[0].kind != "method":
            return None
        # `error.getMessage()` need not be the only `getMessage` that happens to be in the project.
        return None if re.match(r"(get|set|is|has|to)_?[A-Z]", name) else candidates[0]

    def _bare(self, name: str, unit: Unit, given: int | None = None) -> Unit | None:
        family = unit.lang.family
        functions, classes = self._functions[(family, name)], self._classes[(family, name)]
        here = [f for f in functions if f.file is unit.file and f.kind != "method"]
        inside = [f for f in here if f.qualname.startswith(unit.qualname + ".")]
        if inside or here:
            return (inside or here)[0]
        if family in ("java", "csharp", "cpp", "php") and unit.owner:
            home = self._class(unit.owner, unit.file)
            if home is not None and (own := self.method(home, name, given)) is not None:
                return own
        if own_class := [c for c in classes if c.file is unit.file]:
            return own_class[0]
        if family in ("python", "javascript"):
            if name not in self._imports[unit.file]:
                return None  # neither defined nor imported here, so it is built in
            module, original = self._imports[unit.file][name]
            wanted = original if original not in ("", "default") else name
            pool = self._functions[(family, wanted)] + self._classes[(family, wanted)]
            matching = [u for u in pool if _is_module(u.file.path, module)]
            if not matching and module.startswith("."):  # re-exported from an index file
                matching = [u for u in pool if u.kind != "method"]
            return matching[0] if len(matching) == 1 else None
        pool = [f for f in functions if f.kind != "method"] + classes
        return pool[0] if len(pool) == 1 else None

    def _class(self, name: str, near: SourceFile) -> Unit | None:
        found = self._classes.get((near.lang.family, name), [])
        same = [unit for unit in found if unit.file is near]
        if same:
            return same[0]
        return found[0] if len(found) == 1 else None

    def _type_of(self, variable: str, file: SourceFile, is_attribute: bool) -> Unit | None:
        name = self._made_from[file].get(variable)
        if name is None and is_attribute:  # may be set in another file, if all of them agree
            others = {
                types[variable]
                for other, types in self._made_from.items()
                if variable in types and other.lang.family == file.lang.family
            }
            name = others.pop() if len(others) == 1 else None
        return self._class(name, file) if name else None

    def _read_types(self, file: SourceFile) -> dict[str, str]:
        """What variables hold, read from `x = Store(…)`, `x: Store` and `Store x`."""
        known = {name for family, name in self._classes if family == file.lang.family}
        source = "\n".join(bare_lines(file))
        patterns = _TYPED if file.lang.family in ("python", "javascript") else (*_TYPED, _DECLARED)
        found: dict[str, set[str]] = defaultdict(set)
        for pattern in patterns if known else ():
            for match in pattern.finditer(source):
                if match["type"] in known:
                    found[match["name"]].add(match["type"])
        return {variable: types.pop() for variable, types in found.items() if len(types) == 1}


_TYPED = (
    # x = Store(…), this.x = new Store(…), x: Store = await stores.Store(…)
    re.compile(
        r"\b(?P<name>\w+)[ \t]*(?::[^=\n,()]*?)?=\s*(?:await\s+)?(?:new\s+)?(?:\w+\.)*(?P<type>\w+)\s*(?:<[^<>\n]*>)?\("
    ),
    # x: Store, x?: Store, x: Optional[Store]
    re.compile(r"\b(?P<name>\w+)\??[ \t]*:[ \t]*[\"']?(?:Optional\[)?(?P<type>\w+)\b"),
    # with Store(…) as x
    re.compile(r"\b(?P<type>\w+)\([^()\n]*\)[ \t]+as[ \t]+(?P<name>\w+)"),
)
# Store x;  Store* x = …  List<Store> is not one.
_DECLARED = re.compile(r"\b(?P<type>\w+)(?:<[^<>\n]*>)?[ \t*&]+\$?(?P<name>\w+)[ \t]*[;=,)({]")
_HANDED_OVER = {
    "argument_list", "arguments", "argument", "keyword_argument", "jsx_expression", "pair",
    "array", "list", "object",
}  # fmt: skip


def _once(links: list[Link], key) -> list[Link]:
    seen: set[Unit] = set()
    unique = []
    for link in sorted(links, key=lambda link: (link.passed, link.order)):
        if key(link) not in seen:
            seen.add(key(link))
            unique.append(link)
    return sorted(unique, key=lambda link: (link.caller.path, link.order))


def _is_module(path: str, module: str) -> bool:
    """Whether `./utils/format` or `cadence.store` can mean this file."""
    parts = [part for part in re.split(r"[./\\]", module) if part and part not in ("@", "~", "src")]
    if module.endswith((".js", ".jsx", ".ts", ".tsx", ".mjs")):
        parts = parts[:-1]
    stem = re.sub(r"\.\w+$", "", path)
    stem = re.sub(r"/(index|__init__)$", "", stem)
    wanted = "/".join(parts)
    return bool(wanted) and (stem == wanted or stem.endswith("/" + wanted))


def _imports(file: SourceFile) -> dict[str, tuple[str, str]]:
    """Local name -> (module, name in that module). The second is empty for a whole module."""
    found: dict[str, tuple[str, str]] = {}
    root = file.tree.root_node
    if file.lang.key == "python":
        for node in _statements(root, ("import_statement", "import_from_statement")):
            module = text(node.child_by_field_name("module_name"))
            for name in node.children_by_field_name("name"):
                original = text(name.child_by_field_name("name")) or text(name)
                local = text(name.child_by_field_name("alias")) or original
                if module:
                    found[local] = (module, original)
                else:
                    found[local if name.type == "aliased_import" else local.split(".")[0]] = (original, "")
    elif file.lang.family == "javascript":
        for node in _statements(root, ("import_statement", "variable_declarator")):
            if node.type == "import_statement":
                module = string_value(node.child_by_field_name("source")) or ""
                clause = next((c for c in node.named_children if c.type == "import_clause"), None)
                for part in clause.named_children if clause is not None else ():
                    if part.type == "identifier":
                        found[text(part)] = (module, "default")
                    elif part.type == "namespace_import":
                        found[text(part.named_children[-1])] = (module, "")
                    else:
                        for item in part.named_children:
                            original = text(item.child_by_field_name("name"))
                            found[text(item.child_by_field_name("alias")) or original] = (module, original)
            elif module := _required(node.child_by_field_name("value")):
                target = node.child_by_field_name("name")
                if target is not None and target.type == "identifier":
                    found[text(target)] = (module, "")
                for item in target.named_children if target is not None else ():
                    original = text(item.child_by_field_name("key")) or text(item)
                    found[text(item.child_by_field_name("value")) or original] = (module, original)
    return found


def _statements(root: Node, kinds: tuple[str, ...]) -> list[Node]:
    """Statements of these kinds near the top of a file, where imports are."""
    found, queue = [], list(root.named_children)
    while queue:
        node = queue.pop(0)
        if node.type in kinds:
            found.append(node)
        elif node.type in (
            "lexical_declaration", "variable_declaration", "export_statement",
            "try_statement", "if_statement", "block", "function_definition", "class_definition",
            "decorated_definition",
        ):  # fmt: skip
            queue += node.named_children
    return found


def _required(node: Node | None) -> str:
    """`require("./db")` -> "./db"."""
    if node is None or node.type != "call_expression":
        return ""
    if text(node.child_by_field_name("function")) != "require":
        return ""
    given = node.child_by_field_name("arguments")
    return (string_value(given.named_child(0)) or "") if given is not None else ""
