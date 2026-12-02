"""
Turso Cloud Database Adapter for SquareFeet CRM.
Provides a standard DB-API 2.0 compatible Connection & Cursor interface
connecting to Turso Cloud (LibSQL) over the HTTP Pipeline API with
persistent HTTPS Keep-Alive connection pooling and statement batching.
"""
import http.client
import json
import queue
import ssl
import threading
import urllib.parse
from typing import Any, Dict, List, Optional, Sequence, Tuple


class _HTTPSPool:
    """Thread-safe persistent HTTPS Keep-Alive connection pool for Turso."""
    def __init__(self, host: str, port: int = 443, max_size: int = 12):
        self.host = host
        self.port = port
        self._pool: queue.LifoQueue = queue.LifoQueue(maxsize=max_size)
        self._ssl_ctx = ssl.create_default_context()

    def acquire(self) -> Tuple[http.client.HTTPSConnection, bool]:
        try:
            conn = self._pool.get_nowait()
            return conn, True
        except queue.Empty:
            conn = http.client.HTTPSConnection(
                self.host, self.port, timeout=20, context=self._ssl_ctx
            )
            return conn, False

    def release(self, conn: http.client.HTTPSConnection) -> None:
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            try:
                conn.close()
            except Exception:
                pass


_POOLS_LOCK = threading.Lock()
_POOLS: Dict[Tuple[str, int], _HTTPSPool] = {}


def _get_pool(host: str, port: int = 443) -> _HTTPSPool:
    key = (host, port)
    pool = _POOLS.get(key)
    if pool is None:
        with _POOLS_LOCK:
            pool = _POOLS.get(key)
            if pool is None:
                pool = _HTTPSPool(host, port)
                _POOLS[key] = pool
    return pool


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


def _parse_result_rows(result_payload: Dict[str, Any]) -> Tuple[List[str], List[TursoRow]]:
    cols = [c["name"] for c in result_payload.get("cols", [])]
    rows: List[TursoRow] = []
    for r in result_payload.get("rows", []):
        parsed_vals = [from_hrana_val(cell) for cell in r]
        rows.append(TursoRow(cols, parsed_vals))
    return cols, rows


class TursoCursor:
    def __init__(self, connection: "TursoConnection"):
        self.connection = connection
        self.description = None
        self._rows: List[TursoRow] = []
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
        cols, self._rows = _parse_result_rows(result_payload)
        self.description = tuple((c, None, None, None, None, None, None) for c in cols)
        self.lastrowid = result_payload.get("last_insert_rowid")
        self.rowcount = result_payload.get("affected_row_count", 0)
        self._index = 0
        return self

    def executemany(self, sql: str, seq_of_parameters: Sequence[Sequence[Any]]) -> "TursoCursor":
        sql_clean = sql.strip().rstrip(";")
        if not sql_clean or not seq_of_parameters:
            self.rowcount = 0
            return self

        stmts = [
            {"sql": sql_clean, "args": [to_hrana_arg(p) for p in params]}
            for params in seq_of_parameters
        ]
        results = self.connection.execute_pipeline(stmts)
        self.rowcount = sum(max(0, r.get("affected_row_count", 0)) for r in results)
        if results:
            self.lastrowid = results[-1].get("last_insert_rowid")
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
        clean_url = url.strip().replace("libsql://", "https://")
        if not clean_url.startswith("http"):
            clean_url = f"https://{clean_url}"
        clean_url = clean_url.rstrip("/")
        if not clean_url.endswith("/v2/pipeline"):
            clean_url = f"{clean_url}/v2/pipeline"

        parsed = urllib.parse.urlparse(clean_url)
        self.pipeline_url = clean_url
        self.host = parsed.hostname or ""
        self.port = parsed.port or 443
        self.path = parsed.path or "/v2/pipeline"
        self.token = token.strip()
        self.row_factory = None
        self._pool = _get_pool(self.host, self.port)

    def cursor(self) -> TursoCursor:
        return TursoCursor(self)

    def execute_pipeline(self, stmts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if not stmts:
            return []
        requests = [{"type": "execute", "stmt": s} for s in stmts]
        requests.append({"type": "close"})
        payload = json.dumps({"requests": requests}).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.token}",
            "Connection": "keep-alive",
        }

        last_err: Optional[Exception] = None
        for attempt in range(2):
            conn, reused = self._pool.acquire()
            try:
                conn.request("POST", self.path, body=payload, headers=headers)
                resp = conn.getresponse()
                raw_body = resp.read().decode("utf-8", errors="replace")
                status = resp.status
                # Return healthy connection to pool if server keeps it alive
                conn_hdr = (resp.getheader("Connection") or "").lower()
                if conn_hdr != "close":
                    self._pool.release(conn)
                else:
                    conn.close()

                if status >= 400:
                    raise RuntimeError(f"Turso HTTP {status}: {raw_body}")

                data = json.loads(raw_body)
                results = []
                # Skip trailing {"type": "close"} result
                for item in data.get("results", [])[:len(stmts)]:
                    if item.get("type") == "error":
                        err_msg = item.get("error", {}).get("message", "Turso execute error")
                        raise RuntimeError(f"Turso Error: {err_msg}")
                    results.append(item.get("response", {}).get("result", {}))
                return results
            except (http.client.HTTPException, OSError, ssl.SSLError) as transport_err:
                try:
                    conn.close()
                except Exception:
                    pass
                last_err = transport_err
                if attempt == 0 and reused:
                    continue
                raise
        raise last_err  # pragma: no cover

    def execute_batch(self, queries: Sequence[Tuple[str, Optional[Sequence[Any]]]]) -> List[List[TursoRow]]:
        """Execute multiple SQL statements in a single HTTP pipeline roundtrip."""
        stmts = []
        for sql, params in queries:
            sql_clean = sql.strip().rstrip(";")
            if not sql_clean or sql_clean.upper().startswith("PRAGMA "):
                continue
            args = [to_hrana_arg(p) for p in params] if params else []
            stmts.append({"sql": sql_clean, "args": args})

        if not stmts:
            return []
        raw_results = self.execute_pipeline(stmts)
        return [_parse_result_rows(res)[1] for res in raw_results]

    def executescript(self, script: str):
        stmts = [s.strip() for s in script.split(";") if s.strip()]
        if not stmts:
            return
        # Ignore SQLite PRAGMA statements
        batch = [
            {"sql": s, "args": []}
            for s in stmts
            if not s.upper().startswith("PRAGMA ")
        ]
        if batch:
            self.execute_pipeline(batch)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


def connect_turso(url: str, token: str) -> TursoConnection:
    return TursoConnection(url, token)
