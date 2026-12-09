"""Forma simples de JSON Schema para os provedores de IA. Sem I/O."""

from typing import Any

from pydantic import ValidationError

_NULL_SCHEMA = {"type": "null"}
_DROPPED_KEYWORDS = {"$defs", "title", "default"}


def simplify_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Schema sem `$ref` e sem `null`: campos opcionais são omitidos em vez de nulos.

    Provedores aceitam só um subconjunto de JSON Schema e recusam schemas complexos;
    a validação completa é a do Pydantic.
    """
    simplified: dict[str, Any] = _simplify(schema, schema.get("$defs", {}))
    return simplified


def _simplify(node: Any, defs: dict[str, Any]) -> Any:
    if isinstance(node, list):
        return [_simplify(item, defs) for item in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        return _simplify(defs[node["$ref"].rsplit("/", 1)[-1]], defs)
    out: dict[str, Any] = {}
    for key, value in node.items():
        if key in _DROPPED_KEYWORDS:
            continue
        if key == "properties":
            out[key] = {name: _simplify(prop, defs) for name, prop in value.items()}
        else:
            out[key] = _simplify(value, defs)
    any_of = out.pop("anyOf", None)
    if any_of is not None:
        branches = [b for b in any_of if b != _NULL_SCHEMA]
        if len(branches) == 1:
            return {**branches[0], **out}
        out["anyOf"] = branches
    return out


def format_validation_errors(error: ValidationError) -> str:
    """Mensagem em inglês, devolvida à IA na chamada de correção."""
    parts = []
    for err in error.errors(include_url=False):
        loc = ".".join(str(p) for p in err["loc"]) or "response"
        parts.append(f"{loc}: {err['msg']}")
    return "; ".join(parts)
