"""Restricted Python signal functions. Only market history and numeric parameters are exposed."""

import ast
from workbench import store

DIR = store.ROOT / "strategy" / "strategies"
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


def strategies():
    return [
        dict(id=p.stem, code=p.read_text(), version=store.fingerprint(p.read_bytes()))
        for p in sorted(DIR.glob("*.py"))
    ]


def put(key, code):
    compile_signal(code)
    store.atomic(DIR / (store.slug(key) + ".py"), code.encode())
    return {"id": key, "code": code, "version": store.fingerprint(code.encode())}
