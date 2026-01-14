from __future__ import annotations
import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
from ..config import EDGConfig

BOTO3_METHOD_MAP: Dict[str, Tuple[str, str]] = {
    "put_item": ("dynamodb", "write"),
    "update_item": ("dynamodb", "write"),
    "delete_item": ("dynamodb", "write"),
    "get_item": ("dynamodb", "read"),
    "query": ("dynamodb", "read"),
    "scan": ("dynamodb", "read"),
    "put_object": ("s3", "write"),
    "upload_file": ("s3", "write"),
    "get_object": ("s3", "read"),
    "download_file": ("s3", "read"),
    "send_message": ("sqs", "emit"),
    "send_message_batch": ("sqs", "emit"),
    "publish": ("sns", "emit"),
    "put_events": ("eventbridge", "emit"),
    "invoke": ("lambda", "invoke"),
    "start_execution": ("stepfunctions", "invoke"),
}

@dataclass
class Access:
    file: str
    lineno: int
    col: int
    callee: str
    resource_type: str
    op_kind: str
    resource_id_hint: Optional[str] = None
    args_repr: str = ""

@dataclass
class SourceSink:
    file: str
    lineno: int
    kind: str
    detail: str

@dataclass
class HandlerAnalysis:
    handler_name: str
    sources: List[SourceSink] = field(default_factory=list)
    sinks: List[SourceSink] = field(default_factory=list)
    accesses: List[Access] = field(default_factory=list)

class _Visitor(ast.NodeVisitor):
    def __init__(self, cfg: EDGConfig, file_path: Path) -> None:
        self.cfg = cfg
        self.file_path = file_path
        self.accesses: List[Access] = []
        self.srcsnk: List[SourceSink] = []

    def _full_name(self, node: ast.AST) -> str:
        parts = []
        while isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value
        if isinstance(node, ast.Name):
            parts.append(node.id)
        parts.reverse()
        return ".".join(parts)

    def _unparse(self, node: ast.AST) -> str:
        try:
            return ast.unparse(node)
        except Exception:
            return node.__class__.__name__

    def visit_Subscript(self, node: ast.Subscript) -> Any:
        if isinstance(node.value, ast.Name) and node.value.id in self.cfg.source_vars:
            self.srcsnk.append(SourceSink(
                file=str(self.file_path),
                lineno=getattr(node, "lineno", 0),
                kind="source",
                detail=f"event-field access: {node.value.id}[...]"
            ))
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> Any:
        func_name = self._full_name(node.func)

        if func_name in self.cfg.sink_funcs or func_name in ["eval", "exec"]:
            self.srcsnk.append(SourceSink(
                file=str(self.file_path),
                lineno=getattr(node, "lineno", 0),
                kind="sink",
                detail=f"call: {func_name}"
            ))

        if isinstance(node.func, ast.Attribute):
            method = node.func.attr
            if method in BOTO3_METHOD_MAP:
                rtype, op = BOTO3_METHOD_MAP[method]
                hint = None
                if node.args:
                    hint = self._unparse(node.args[0])
                for kw in node.keywords or []:
                    if kw.arg in ["QueueUrl", "TopicArn", "Bucket", "FunctionName", "stateMachineArn", "TableName"]:
                        hint = self._unparse(kw.value)
                self.accesses.append(Access(
                    file=str(self.file_path),
                    lineno=getattr(node, "lineno", 0),
                    col=getattr(node, "col_offset", 0),
                    callee=func_name,
                    resource_type=rtype,
                    op_kind=op,
                    resource_id_hint=hint,
                    args_repr=", ".join([self._unparse(a) for a in node.args])
                ))
        self.generic_visit(node)

def analyze_python_handler(handler_name: str, src_root: Path, cfg: EDGConfig) -> HandlerAnalysis:
    ha = HandlerAnalysis(handler_name=handler_name)
    for f in list(src_root.rglob("*.py"))[: cfg.max_files]:
        try:
            tree = ast.parse(f.read_text(encoding="utf-8"), filename=str(f))
        except Exception:
            continue
        v = _Visitor(cfg, f)
        v.visit(tree)
        for ss in v.srcsnk:
            (ha.sources if ss.kind == "source" else ha.sinks).append(ss)
        ha.accesses.extend(v.accesses)
    return ha
