import json
from pathlib import Path
from typing import Any

from grid_pipeline.client import GridClient, GridError
from grid_pipeline.spec import STATE_SPEC

TYPE_REF = (
    "fragment TypeRef on __Type { kind name ofType { kind name ofType { "
    "kind name ofType { kind name ofType { kind name } } } } }"
)
INTROSPECTION_QUERY = (
    "query { __schema { queryType { name } types { name kind possibleTypes { name } "
    "fields { name args { name type { ...TypeRef } } type { ...TypeRef } } } } } " + TYPE_REF
)


class SchemaQueryBuilder:
    """Build the `seriesState` GraphQL query by introspecting the GRID schema."""

    def __init__(self, client: GridClient, schema_path: Path, auto_depth: int = 3):
        self.client = client
        self.schema_path = schema_path
        self.auto_depth = auto_depth
        self.types: dict[str, Any] = {}
        self.query_type_name: str = ""

    def load_schema(self) -> None:
        data = self.client.query_state(INTROSPECTION_QUERY, {})
        self.schema_path.parent.mkdir(parents=True, exist_ok=True)
        self.schema_path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
        self.types = {t["name"]: t for t in data["__schema"]["types"]}
        self.query_type_name = data["__schema"]["queryType"]["name"]

    @staticmethod
    def _unwrap(t: dict[str, Any]) -> dict[str, Any]:
        while t["kind"] in ("NON_NULL", "LIST"):
            t = t["ofType"]
        return t

    def _type_str(self, t: dict[str, Any]) -> str:
        if t["kind"] == "NON_NULL":
            return f"{self._type_str(t['ofType'])}!"
        if t["kind"] == "LIST":
            return f"[{self._type_str(t['ofType'])}]"
        return t["name"]

    def _concrete_types(self, named: dict[str, Any]) -> tuple[list[str], bool]:
        if named["kind"] == "OBJECT":
            return [named["name"]], False
        possible = [p["name"] for p in (self.types[named["name"]].get("possibleTypes") or [])]
        lol = [p for p in possible if "lol" in p.lower()]
        return (lol or possible), True

    @staticmethod
    def _has_required_args(field: dict[str, Any]) -> bool:
        return any(a["type"]["kind"] == "NON_NULL" for a in field["args"])

    def _auto_selection(self, type_name: str, depth: int, path: tuple[str, ...] = ()) -> str:
        parts = []
        for f in self.types[type_name].get("fields") or []:
            if self._has_required_args(f):
                continue
            named = self._unwrap(f["type"])
            if named["kind"] in ("SCALAR", "ENUM"):
                parts.append(f["name"])
            elif (
                named["kind"] in ("OBJECT", "INTERFACE", "UNION")
                and depth > 1
                and named["name"] != type_name
                and named["name"] not in path
            ):
                inner = self._composite_selection(named, True, [], "", depth - 1, path + (type_name,))
                if inner:
                    parts.append(f"{f['name']} {{ {inner} }}")
        return " ".join(parts)

    def _spec_selection(
        self,
        type_name: str,
        spec: dict[str, Any],
        missing: list[str],
        path: str,
        depth: int,
    ) -> str:
        fields = {f["name"]: f for f in self.types[type_name].get("fields") or []}
        parts = []
        for key, sub in spec.items():
            here = f"{path}.{key}" if path else key
            f = fields.get(key)
            if f is None:
                missing.append(here)
                continue
            if self._has_required_args(f):
                missing.append(f"{here} (required arguments)")
                continue
            named = self._unwrap(f["type"])
            if named["kind"] in ("SCALAR", "ENUM"):
                parts.append(key)
            else:
                inner = self._composite_selection(named, sub, missing, here, depth, (type_name,))
                if inner:
                    parts.append(f"{key} {{ {inner} }}")
                else:
                    missing.append(f"{here} (type with no usable field)")
        return " ".join(parts)

    def _composite_selection(
        self,
        named: dict[str, Any],
        sub: dict[str, Any] | bool,
        missing: list[str],
        path: str,
        depth: int,
        tpath: tuple[str, ...] = (),
    ) -> str:
        concretes, abstract = self._concrete_types(named)
        chunks = []
        for ct in concretes:
            sel = (
                self._spec_selection(ct, sub, missing, path, depth)
                if isinstance(sub, dict)
                else self._auto_selection(ct, depth if depth > 1 else self.auto_depth, tpath)
            )
            if sel:
                chunks.append(f"... on {ct} {{ {sel} }}" if abstract else sel)
        return " ".join(chunks)

    def build_state_query(self, spec: dict[str, Any] = STATE_SPEC) -> tuple[str, str, list[str]]:
        if not self.types:
            self.load_schema()
        qfields = self.types[self.query_type_name]["fields"]
        field = next((f for f in qfields if f["name"] == "seriesState"), None)
        if field is None:
            raise GridError(f"No 'seriesState' field in the schema (see {self.schema_path}).")

        arg = next((a for a in field["args"] if a["name"] == "id"), field["args"][0])
        missing: list[str] = []
        named = self._unwrap(field["type"])
        selection = self._composite_selection(named, spec, missing, "", self.auto_depth)
        query = (
            f"query S(${arg['name']}: {self._type_str(arg['type'])}) "
            f"{{ seriesState({arg['name']}: ${arg['name']}) {{ {selection} }} }}"
        )
        return query, arg["name"], missing
