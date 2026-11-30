"""
Turso Cloud Database Adapter for SquareFeet CRM.
Provides a standard DB-API 2.0 compatible Connection & Cursor interface
connecting to Turso Cloud (LibSQL) over the HTTP Pipeline API.
Allows transparent drop-in compatibility with existing SQLite queries.
"""
import urllib.request
import urllib.error
import json
import os
from typing import Any, List, Optional, Sequence, Dict

class TursoRow(dict):
    """Row object that supports both dictionary-key and numeric-index access."""
    def __init__(self, cols: List[str], values: List[Any]):
        self._cols = cols
        self._values = values
        data = {cols[i]: values[i] for i in range(len(cols))}
        super().__init__(data)

    def __getitem__(self, item):
        if isinstance(item, int):
            return self._values[item]
        return super().__getitem__(item)

    def get(self, key, default=None):
        if isinstance(key, int):
            if 0 <= key < len(self._values):
                return self._values[key]
            return default
        return super().get(key, default)

def to_hrana_arg(val: Any) -> Dict[str, Any]:
    if val is None:
        return {"type": "null"}
    if isinstance(val, bool):
        return {"type": "integer", "value": "1" if val else "0"}
    if isinstance(val, int):
        return {"type": "integer", "value": str(val)}
    if isinstance(val, float):
        return {"type": "float", "value": val}
    return {"type": "text", "value": str(val)}

def from_hrana_val(col_val: Dict[str, Any]) -> Any:
    if not col_val or not isinstance(col_val, dict):
        return None
    vtype = col_val.get("type")
    val = col_val.get("value")
    if vtype == "null" or val is None:
        return None
    if vtype == "integer":
        try:
            return int(val)
        except (ValueError, TypeError):
            return val
    if vtype == "float":
        try:
            return float(val)
        except (ValueError, TypeError):
            return val
    return val

class TursoCursor:
    def __init__(self, connection: "TursoConnection"):
        self.connection = connection
        self.description = None
        self._rows = []
        self._index = 0
        self.lastrowid = None
        self.rowcount = -1

    def execute(self, sql: str, params: Optional[Sequence[Any]] = None) -> "TursoCursor":
        sql_clean = sql.strip().rstrip(";")
        if not sql_clean:
            return self

        # Ignore SQLite-only PRAGMA calls on Turso
        if sql_clean.upper().startswith("PRAGMA "):
            self.rowcount = 0
            self._rows = []
            return self

        args = [to_hrana_arg(p) for p in params] if params else []
        stmt = {"sql": sql_clean, "args": args}
        res = self.connection.execute_pipeline([stmt])
        
        result_payload = res[0]
        cols = [c["name"] for c in result_payload.get("cols", [])]
        self.description = tuple((c, None, None, None, None, None, None) for c in cols)
        self.lastrowid = result_payload.get("last_insert_rowid")
        self.rowcount = result_payload.get("affected_row_count", 0)

        raw_rows = result_payload.get("rows", [])
        self._rows = []
        for r in raw_rows:
            parsed_vals = [from_hrana_val(cell) for cell in r]
            self._rows.append(TursoRow(cols, parsed_vals))
        
        self._index = 0
        return self

    def executemany(self, sql: str, seq_of_parameters: Sequence[Sequence[Any]]) -> "TursoCursor":
        total_affected = 0
        for params in seq_of_parameters:
            self.execute(sql, params)
            total_affected += max(0, self.rowcount)
        self.rowcount = total_affected
        return self

    def fetchone(self) -> Optional[TursoRow]:
        if self._index < len(self._rows):
            row = self._rows[self._index]
            self._index += 1
            return row
        return None

    def fetchall(self) -> List[TursoRow]:
        if self._index < len(self._rows):
            rows = self._rows[self._index:]
            self._index = len(self._rows)
            return rows
        return []

    def close(self):
        self._rows = []
        self._index = 0

class TursoConnection:
    def __init__(self, url: str, token: str):
        # Convert libsql:// or http:// into standard https:// endpoint
        clean_url = url.strip().replace("libsql://", "https://")
        if not clean_url.startswith("http"):
            clean_url = f"https://{clean_url}"
        clean_url = clean_url.rstrip("/")
        if not clean_url.endswith("/v2/pipeline"):
            clean_url = f"{clean_url}/v2/pipeline"
        
        self.pipeline_url = clean_url
        self.token = token.strip()
        self.row_factory = None

    def cursor(self) -> TursoCursor:
        return TursoCursor(self)

    def execute_pipeline(self, stmts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        requests = [{"type": "execute", "stmt": s} for s in stmts]
        payload = json.dumps({"requests": requests}).encode("utf-8")
        req = urllib.request.Request(
            self.pipeline_url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.token}"
            }
        )
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode())
                results = []
                for item in data.get("results", []):
                    if item.get("type") == "error":
                        err_msg = item.get("error", {}).get("message", "Turso execute error")
                        raise RuntimeError(f"Turso Error: {err_msg}")
                    results.append(item.get("response", {}).get("result", {}))
                return results
        except urllib.error.HTTPError as he:
            err_body = he.read().decode()
            raise RuntimeError(f"Turso HTTP {he.code}: {err_body}")

    def executescript(self, script: str):
        cur = self.cursor()
        stmts = [s.strip() for s in script.split(";") if s.strip()]
        for stmt in stmts:
            cur.execute(stmt)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass

def connect_turso(url: str, token: str) -> TursoConnection:
    return TursoConnection(url, token)
