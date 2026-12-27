"""Lightweight stdlib JSON-RPC 2.0 MCP stdio client configured via mcp_servers.json."""
import json, logging, os, subprocess, threading

def _config_path():
    return (os.getenv("MCP_CONFIG") or "mcp_servers.json").strip()

def load_config(path=None):
    cfg_path = path or _config_path()
    if not os.path.exists(cfg_path):
        return {}
    with open(cfg_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    servers = data.get("servers", data) if isinstance(data, dict) else {}
    return servers if isinstance(servers, dict) else {}

class _StdioServer:
    def __init__(self, name, spec):
        self.name = name
        self.spec = spec
        self.proc = None
        self._id = 0
        self._lock = threading.Lock()
        self.readonly = set(spec.get("readonly_tools") or [])

    def _ensure(self):
        if self.proc and self.proc.poll() is None:
            return
        cmd = [self.spec["command"], *(self.spec.get("args") or [])]
        env = {**os.environ, **(self.spec.get("env") or {})}
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.proc = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,  # an unread pipe can fill and freeze the server
            text=True, encoding="utf-8", env=env, creationflags=flags,
        )
        self._rpc("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "DeskPilot", "version": "5.0"},
        })
        self._notify("notifications/initialized", {})

    def _notify(self, method, params):
        line = json.dumps({"jsonrpc": "2.0", "method": method, "params": params}) + "\n"
        self.proc.stdin.write(line)
        self.proc.stdin.flush()

    def _rpc(self, method, params, timeout=20):
        self._id += 1
        req_id = self._id
        line = json.dumps({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params}) + "\n"
        self.proc.stdin.write(line)
        self.proc.stdin.flush()
        result_box, stdout = [], self.proc.stdout
        def reader():
            while True:
                raw = stdout.readline()
                if not raw:
                    break
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                if msg.get("id") == req_id:
                    result_box.append(msg)
                    break
        t = threading.Thread(target=reader, daemon=True)
        t.start()
        t.join(timeout)
        if not result_box:
            self.close()  # drop the stuck server so the next call starts clean
            raise TimeoutError(f"MCP server '{self.name}' timed out on {method}")
        msg = result_box[0]
        if "error" in msg:
            raise RuntimeError(f"MCP error: {msg['error']}")
        return msg.get("result") or {}

    def list_tools(self):
        with self._lock:
            self._ensure()
            res = self._rpc("tools/list", {})
            return res.get("tools") or []

    def call_tool(self, tool, args):
        with self._lock:
            self._ensure()
            res = self._rpc("tools/call", {"name": tool, "arguments": args or {}})
            content = res.get("content") or []
            parts = [c.get("text", "") if isinstance(c, dict) else str(c) for c in content]
            return "\n".join(p for p in parts if p) or json.dumps(res)[:2000]

    def close(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=2)
            except Exception:
                self.proc.kill()
        self.proc = None

def describe_tool(tool):
    schema = tool.get("inputSchema") or {}
    required = set(schema.get("required") or [])
    args = ", ".join(f"{k}{'*' if k in required else ''}:{v.get('type', 'any') if isinstance(v, dict) else 'any'}"
                     for k, v in (schema.get("properties") or {}).items())
    return f"{tool.get('name', '?')}({args})"

class Manager:
    def __init__(self):
        self._servers = {}

    def _get(self, name):
        specs = load_config()
        if name not in specs:
            raise ValueError(f"MCP server '{name}' not configured in {_config_path()}")
        if name not in self._servers:
            self._servers[name] = _StdioServer(name, specs[name])
        return self._servers[name]

    def list_all(self):
        specs = load_config()
        if not specs:
            return "No MCP servers configured. Add mcp_servers.json to enable MCP tools."
        lines = []
        for name in specs:
            try:
                tools = self._get(name).list_tools()
                names = "; ".join(describe_tool(t) for t in tools[:25])
                lines.append(f"{name}: {names or '(no tools)'}")
            except Exception as e:
                lines.append(f"{name}: failed ({e})")
        return ("(* = required argument)\n" + "\n".join(lines))[:4000]

    def is_readonly(self, server, tool):
        specs = load_config()
        ro = specs.get(server, {}).get("readonly_tools") or []
        return tool in ro

    def call(self, server, tool, args):
        return self._get(server).call_tool(tool, args)

    def close_all(self):
        for srv in list(self._servers.values()):
            try:
                srv.close()
            except Exception as e:
                logging.debug("MCP close error: %s", e)
        self._servers.clear()

manager = Manager()
