# ShadowClearPort

Kill duplicate processes hogging a TCP port. Singleton guard for servers.

Ever launched a server twice and got `Address already in use`? ShadowClearPort finds and kills the zombie process so your new instance starts clean.

## Install

```bash
pip install shadow-clear-port
```

## CLI Usage

```bash
# Kill whatever is on port 8666
shadow-clear-port 8666

# Check without killing
shadow-clear-port 8666 --dry-run

# Protect a specific PID
shadow-clear-port 8666 --protect 12345

# Silent mode
shadow-clear-port 8666 --quiet
```

## Library Usage

```python
from shadow_clear_port import clear_port, is_port_in_use, find_pids_on_port

# Quick clear
clear_port(8666)

# Check first
if is_port_in_use(8666):
    pids = find_pids_on_port(8666)
    print(f"Found {len(pids)} process(es) on port 8666")
    clear_port(8666)

# Dry run
result = clear_port(8666, dry_run=True)
print(result)
# {"ok": True, "port": 8666, "killed": [1234], "protected": [], ...}

# Protect current process (useful in server startup)
import os
clear_port(8666, protect_pid=os.getpid())
```

## Server Startup Pattern

```python
from shadow_clear_port import clear_port

PORT = 8666

def main():
    # Kill any zombie instance before binding
    clear_port(PORT)

    server = HTTPServer(("0.0.0.0", PORT), MyHandler)
    server.serve_forever()
```

## API

### `clear_port(port, protect_pid=None, dry_run=False, wait=1.0, verbose=True)`
Clear all processes listening on a TCP port. Returns a dict with results.

### `is_port_in_use(port, host="127.0.0.1")`
Check if a TCP port is currently in use. Returns bool.

### `find_pids_on_port(port)`
Find all PIDs listening on a given port. Returns `list[{pid, name, cmd}]`.

### `kill_pid(pid)`
Kill a process by PID. Returns bool.

## Platform Support

| Platform | Detection | Kill |
|----------|-----------|------|
| Windows  | `netstat -ano` + `wmic` | `taskkill /F` |
| Linux    | `ss -tlnp` | `os.kill(SIGKILL)` |
| macOS    | `lsof -ti` | `os.kill(SIGKILL)` |

## License

MIT — Shadows Company / nakedo.ai
