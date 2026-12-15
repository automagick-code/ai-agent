"""Reads one Python file: its functions and classes, what each one calls or passes on, and web addresses."""
from __future__ import annotations

import ast
import builtins

BUILTIN = set(dir(builtins)) | {"self", "cls"}


def dotted(node) -> str:
    """a.b.c or Foo().bar as text; "" for anything else."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        left = dotted(node.value)
        return f"{left}.{node.attr}" if left else ""
    if isinstance(node, ast.Call):
        left = dotted(node.func)
        return f"{left}()" if left else ""
    return ""


def _address(node) -> str:
    """A web address like /api/state written as plain text."""
    text = node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else ""
    ok = text.startswith("/") and 1 < len(text) < 120 and " " not in text and "\\" not in text and "//" not in text
    return text.split("?")[0] if ok and text[1:2].isalpha() else ""


def _type(node) -> str:
    """The class a note like `x: Foo`, `x: Foo | None` or `x: "Foo"` names."""
    if isinstance(node, ast.BinOp):
        return _type(node.left) or _type(node.right)
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value if node.value.replace(".", "").isidentifier() else ""
    return dotted(node) if node is not None else ""


class _Reader(ast.NodeVisitor):
    def __init__(self) -> None:
        self.defs, self.uses, self.imports, self.routes, self.urls = [], [], {}, [], []
        self.types: dict[str, dict] = {}
        self.gets: dict[str, dict] = {}      # scope -> {variable: [[what it is set from, place in a group or None, line]]}
        self.words: list = []                # quoted names: [text, scope, line, is it compared with something]
        self.stack: list[dict] = []          # the functions and classes we are inside

    @property
    def here(self) -> str:
        return self.stack[-1]["q"] if self.stack else ""

    def _class(self) -> str:
        return next((d["q"] for d in reversed(self.stack) if d["kind"] == "class"), "")

    def _open(self, node, kind: str, args: str = "", params=()) -> dict:
        doc = (ast.get_docstring(node) or "").strip().split("\n")[0][:140]
        made = {"q": f"{self.here}.{node.name}".lstrip("."), "name": node.name, "kind": kind, "line": node.lineno,
                "end": node.end_lineno or node.lineno, "args": args, "doc": doc, "params": list(params), "locals": [],
                "gives": [],
                "in_class": bool(self.stack) and self.stack[-1]["kind"] == "class"}
        self.defs.append(made)
        return made

    def _function(self, node) -> None:
        for extra in node.decorator_list + node.args.defaults + [d for d in node.args.kw_defaults if d]:
            self.visit(extra)
        a = node.args
        every = a.posonlyargs + a.args + a.kwonlyargs + [x for x in (a.vararg, a.kwarg) if x]
        made = self._open(node, "function", ", ".join(x.arg for x in every), [x.arg for x in every])
        made["returns"] = _type(node.returns)
        for x in every:
            if x.annotation is not None and _type(x.annotation):
                self.types.setdefault(made["q"], {})[x.arg] = _type(x.annotation)
        for d in node.decorator_list:
            if isinstance(d, ast.Call):
                self.routes += [[_address(x), made["q"], node.lineno] for x in d.args[:1] if _address(x)]
        self.stack.append(made)
        for child in node.body:
            self.visit(child)
        self.stack.pop()

    visit_FunctionDef = visit_AsyncFunctionDef = _function

    def visit_ClassDef(self, node) -> None:
        for extra in node.decorator_list + node.bases:
            self.visit(extra)
        made = self._open(node, "class")
        made["bases"] = [dotted(b) for b in node.bases if dotted(b)]
        self.stack.append(made)
        for child in node.body:
            self.visit(child)
        self.stack.pop()

    def visit_Import(self, node) -> None:
        for a in node.names:
            self.imports[a.asname or a.name] = [a.name, ""]

    def visit_ImportFrom(self, node) -> None:
        for a in node.names:
            self.imports[a.asname or a.name] = ["." * node.level + (node.module or ""), a.name]

    def _use(self, kind: str, expr: str, line: int, args=()) -> None:
        if expr.split(".")[0].rstrip("()") not in BUILTIN or expr.startswith(("self.", "cls.")):
            self.uses.append([self.here, kind, expr, line, list(args)])

    def visit_Call(self, node) -> None:
        expr = dotted(node.func)
        passed = [[i, dotted(a)] for i, a in enumerate(node.args) if isinstance(a, (ast.Name, ast.Attribute)) and dotted(a)]
        passed += [[k.arg, dotted(k.value)] for k in node.keywords
                   if k.arg and isinstance(k.value, (ast.Name, ast.Attribute)) and dotted(k.value)]
        if expr:
            self._use("call", expr, node.lineno, passed)
            where = next((_address(a) for a in node.args if _address(a)), "")
            if where:
                self.routes += [[where, e, node.lineno] for _i, e in passed]
            inner = node.func
            while isinstance(inner, ast.Attribute):
                inner = inner.value
            if isinstance(inner, ast.Call):          # Foo(x).bar(): Foo(x) is a call too
                self.visit(inner)
        else:
            self.visit(node.func)
        for a in node.args:
            self.visit(a)
        for k in node.keywords:
            self.visit(k.value)

    def _plain(self, node) -> None:
        expr = dotted(node)
        if isinstance(node.ctx, ast.Load) and expr and "(" not in expr:
            self._use("ref", expr, node.lineno)
        else:
            if isinstance(node, ast.Name) and self.stack and not isinstance(node.ctx, ast.Load):
                self.stack[-1]["locals"].append(node.id)
            self.generic_visit(node)

    visit_Name = visit_Attribute = _plain

    def visit_Return(self, node) -> None:
        """Remember functions that are given back: return run, return a, run, return lambda: ..."""
        if node.value is not None and self.stack:
            group = isinstance(node.value, ast.Tuple)
            found = ["<lambda>" if isinstance(v, ast.Lambda) else dotted(v) for v in (node.value.elts if group else [node.value])]
            if any(found):
                self.stack[-1]["gives"].append(found if group else found[0])
            self.generic_visit(node)

    def visit_Compare(self, node) -> None:
        sides = [node.left, *node.comparators]
        sides += [e for s in sides if isinstance(s, (ast.Tuple, ast.List, ast.Set)) for e in s.elts]
        for s in sides:
            self._word(s, True)
        self.generic_visit(node)

    def _word(self, node, compared: bool) -> None:
        text = node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else ""
        if 2 < len(text) < 40 and text.replace("-", "_").isidentifier():
            at = [text, self.here, node.lineno]
            if at + [True] not in self.words and at + [compared] not in self.words:
                self.words.append(at + [compared])

    def visit_Constant(self, node) -> None:
        self._word(node, False)
        if _address(node):
            self.urls.append([_address(node), self.here, node.lineno])

    def visit_Dict(self, node) -> None:
        for key, value in zip(node.keys, node.values):
            parts = key.elts if isinstance(key, ast.Tuple) else [key]
            where = next((_address(p) for p in parts if p is not None and _address(p)), "")
            if where and dotted(value):
                self.routes.append([where, dotted(value), value.lineno])
                self.visit(value)
            else:
                self.generic_visit(ast.Dict(keys=[key], values=[value]))

    def _known(self, target, value) -> None:
        """x = Foo() tells us x is a Foo."""
        name, made = dotted(target), value if isinstance(value, str) else dotted(value)
        if name and made and (isinstance(value, str) or isinstance(value, ast.Call)):
            where = self._class() if name.startswith("self.") else self.here
            self.types.setdefault(where, {}).setdefault(name, made)

    def _set(self, target, value) -> None:
        """x = make(), a, b = make(), x = other, x = lambda: ...  (functions kept in variables)"""
        if isinstance(value, ast.IfExp):
            self._set(target, value.body)
            self._set(target, value.orelse)
            return
        group = isinstance(target, ast.Tuple)
        if group and isinstance(value, ast.Tuple) and len(value.elts) == len(target.elts):
            for t, v in zip(target.elts, value.elts):
                self._set(t, v)
            return
        source = "<lambda>" if isinstance(value, ast.Lambda) else dotted(value)
        for n, t in enumerate(target.elts if group else [target]):
            name = dotted(t)
            if source and name and "(" not in name:
                self.gets.setdefault(self.here, {}).setdefault(name, []).append([source, n if group else None, target.lineno])

    def visit_Assign(self, node) -> None:
        for t in node.targets:
            self._known(t, node.value)
            self._set(t, node.value)
        self.generic_visit(node)

    def visit_AnnAssign(self, node) -> None:
        self._known(node.target, _type(node.annotation))
        self.generic_visit(node)

    def visit_withitem(self, node) -> None:
        if node.optional_vars is not None:
            self._known(node.optional_vars, node.context_expr)
        self.generic_visit(node)


def parse(text: str) -> dict:
    tree = ast.parse(text)
    r = _Reader()
    for node in tree.body:
        r.visit(node)
    for d in r.defs:
        d["locals"] = sorted(set(d["locals"]) - set(d["params"]))
    top = {d["name"] for d in r.defs if "." not in d["q"]} | set(r.imports)
    inner = {d["name"] for d in r.defs}
    keep = [u for u in r.uses if u[1] == "call" or u[2].split(".")[0] in top | inner | {"self", "cls"}]
    return {"lang": "py", "doc": (ast.get_docstring(tree) or "").strip().split("\n")[0][:160], "defs": r.defs,
            "uses": keep, "imports": r.imports, "types": r.types, "routes": r.routes, "urls": r.urls,
            "gets": r.gets, "words": r.words}
