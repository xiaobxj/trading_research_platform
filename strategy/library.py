"""Restricted Python signal functions. Only market history and numeric parameters are exposed."""

import ast
import json
import math
import os
from pprint import pformat
from threading import Lock

from workbench import store

DIR = store.ROOT / "strategy" / "strategies"
WRITE_LOCK = Lock()
BUILTINS = {
    f.__name__: f
    for f in (
        abs,
        all,
        any,
        bool,
        enumerate,
        float,
        int,
        len,
        max,
        min,
        range,
        round,
        sum,
        zip,
    )
}
NODES = (
    ast.Module,
    ast.FunctionDef,
    ast.arguments,
    ast.arg,
    ast.Return,
    ast.If,
    ast.IfExp,
    ast.Assign,
    ast.AugAssign,
    ast.For,
    ast.Break,
    ast.Continue,
    ast.Pass,
    ast.Constant,
    ast.Name,
    ast.Load,
    ast.Store,
    ast.Subscript,
    ast.Slice,
    ast.List,
    ast.Tuple,
    ast.Dict,
    ast.ListComp,
    ast.GeneratorExp,
    ast.comprehension,
    ast.BinOp,
    ast.UnaryOp,
    ast.BoolOp,
    ast.Compare,
    ast.Call,
    ast.Attribute,
    ast.keyword,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.USub,
    ast.UAdd,
    ast.Not,
    ast.And,
    ast.Or,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.Eq,
    ast.NotEq,
    ast.In,
    ast.NotIn,
)


def compile_signal(code):
    if len(code) > 32000:
        raise ValueError("策略过长")
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        raise ValueError(f"策略语法错误，第 {e.lineno} 行：{e.msg}") from e
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        raise ValueError("策略须定义单一函数 target(bars, position, params)")
    fn = tree.body[0]
    if (
        fn.name != "target"
        or [a.arg for a in fn.args.args] != ["bars", "position", "params"]
        or fn.decorator_list
        or any(a.annotation for a in fn.args.args)
        or fn.args.defaults
        or fn.args.kw_defaults
        or fn.args.vararg
        or fn.args.kwarg
        or fn.args.posonlyargs
        or fn.returns
    ):
        raise ValueError("函数签名须为 target(bars, position, params)")
    for n in ast.walk(tree):
        if (
            not isinstance(n, NODES)
            or isinstance(n, ast.FunctionDef)
            and n is not fn
            or isinstance(n, ast.Attribute)
            and n.attr != "get"
            or isinstance(n, ast.Name)
            and n.id.startswith("_")
            or isinstance(n, ast.Call)
            and not (
                isinstance(n.func, ast.Name)
                and n.func.id in BUILTINS
                or isinstance(n.func, ast.Attribute)
                and n.func.attr == "get"
            )
            or isinstance(n, ast.Subscript)
            and isinstance(n.ctx, ast.Store)
        ):
            raise ValueError("不支持的策略表达式：" + type(n).__name__)
    scope = {"__builtins__": BUILTINS}
    exec(compile(tree, "<strategy>", "exec"), scope)
    return scope["target"]


def check_value(name, kind, value):
    if kind == "boolean":
        valid = type(value) is bool
    elif kind == "integer":
        valid = type(value) is int
    elif kind == "number":
        valid = type(value) in (int, float) and math.isfinite(value)
    else:
        raise ValueError(f"参数 {name} 的类型须为 integer、number 或 boolean")
    if not valid:
        label = {"integer": "整数", "number": "有限数值", "boolean": "布尔值"}[kind]
        raise ValueError(f"参数 {name} 须为{label}")


def definition(code, description=None, parameters=None):
    if not isinstance(code, str):
        raise ValueError("底层实现须为 Python 源码")
    if description is None and parameters is None:
        # Code-only files and historical reports used the source hash.
        return dict(
            code=code,
            description=None,
            parameters=None,
            version=store.fingerprint(code.encode()),
        )
    if not isinstance(description, str) or not description.strip():
        raise ValueError("请填写策略的形式化描述")
    if not isinstance(parameters, list):
        raise ValueError("参数定义须为列表，无参数时使用空列表")
    names = set()
    for param in parameters:
        if not isinstance(param, dict) or set(param) != {
            "name",
            "type",
            "default",
            "description",
        }:
            raise ValueError("每个参数须包含 name、type、default 和 description")
        name = param["name"]
        if not isinstance(name, str) or not name.strip() or name != name.strip():
            raise ValueError("请填写参数名，名称首尾不能有空白")
        if name in names:
            raise ValueError(f"重复的参数名：{name}")
        names.add(name)
        if not isinstance(param["description"], str):
            raise ValueError(f"参数 {name} 的说明须为文本")
        check_value(name, param["type"], param["default"])
    spec = dict(description=description.strip(), parameters=parameters, code=code)
    content = json.dumps(
        spec, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return {**spec, "version": store.fingerprint(content.encode())}


def resolve_params(parameters, overrides):
    if overrides is None:
        overrides = {}
    if not isinstance(overrides, dict):
        raise ValueError("策略运行参数须为对象")
    if parameters is None:
        return overrides
    values = {}
    for param in parameters:
        name = param["name"]
        value = overrides.get(name, param["default"])
        check_value(name, param["type"], value)
        values[name] = value
    unknown = overrides.keys() - values.keys()
    if unknown:
        raise ValueError("未定义的策略参数：" + "、".join(sorted(unknown)))
    return values


def source(spec):
    if spec["parameters"] is None:
        return spec["code"]
    params = pformat(spec["parameters"], sort_dicts=False)
    return f"{spec['description']!r}\n\nPARAMETERS = {params}\n\n\n{spec['code']}"


def read_strategy(path, *, for_editor=False):
    with path.open(encoding="utf-8", newline="") as f:
        lines = f.readlines()
    content = "".join(lines)
    # Read metadata as literals. Only the target function enters the executor.
    try:
        module = ast.parse(content)
    except SyntaxError:
        # Keep a manually edited code-only file accessible in the editor.
        return {"id": path.stem, **definition(content)}
    match module.body:
        case [
            ast.Expr(value=ast.Constant(value=str(description))),
            ast.Assign(targets=[ast.Name(id="PARAMETERS")], value=params) as header,
            *_,
        ]:
            remaining = lines[header.end_lineno :]
            for _ in range(2):
                if remaining and remaining[0] in ("\n", "\r\n", "\r"):
                    remaining = remaining[1:]
            code = "".join(remaining)
            try:
                spec = definition(code, description, ast.literal_eval(params))
            except (ValueError, TypeError) as error:
                if not for_editor:
                    raise
                spec = {
                    **definition(code),
                    "description": description,
                    "definition_error": f"策略定义有误，请修正文件或在编辑器中重新填写。{error}",
                }
        case _:
            spec = definition(content)
    return {"id": path.stem, **spec}


def get(key):
    return read_strategy(DIR / (store.slug(key) + ".py"))


def strategies():
    return [read_strategy(p, for_editor=True) for p in sorted(DIR.glob("*.py"))]


def put(key, code, *, create_only=False, **metadata):
    path = DIR / (store.slug(key) + ".py")
    with WRITE_LOCK:
        if metadata:
            if (
                set(metadata) != {"description", "parameters"}
                or metadata["parameters"] is None
            ):
                raise ValueError("保存策略定义时须提供形式化描述和参数列表")
        elif path.exists():
            previous = get(key)
            metadata = {k: previous[k] for k in ("description", "parameters")}
        spec = definition(code, **metadata)
        compile_signal(code)
        if create_only and os.path.lexists(path):
            # Retrying a publication after a service restart is idempotent.
            if path.is_symlink() or get(key)["version"] != spec["version"]:
                raise ValueError(f"策略 ID 已存在：{key}")
            return {"id": key, **spec}
        store.atomic(path, source(spec).encode())
    return {"id": key, **spec}


def publish_draft(key, path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("需要普通文件 strategy.py")
    spec = read_strategy(path)
    if spec["parameters"] is None:
        raise ValueError("strategy.py 须包含形式化描述、PARAMETERS 和 target 函数")
    return put(key, spec["code"], description=spec["description"],
               parameters=spec["parameters"], create_only=True)
