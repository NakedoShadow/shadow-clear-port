#!/usr/bin/env python3
"""
ShadowClearPort — Kill duplicate processes hogging a TCP port.

A lightweight singleton guard that detects and kills processes
listening on a given port. Works on Windows, Linux, and macOS.

Usage:
    python shadow_clear_port.py 8666
    python shadow_clear_port.py 8666 --dry-run
    python shadow_clear_port.py 8666 --protect <my_pid>

As a library:
    from shadow_clear_port import clear_port
    clear_port(8666)

Created by Shadows Company — nakedo.ai
"""

import argparse
import os
import platform
import socket
import subprocess
import sys
import time

__version__ = "1.0.0"
__author__ = "Shadows Company"

SYSTEM = platform.system()


def is_port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    """Check if a TCP port is currently in use."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(1)
    try:
        return sock.connect_ex((host, port)) == 0
    finally:
        sock.close()


def find_pids_on_port(port: int) -> list[dict]:
    """Find all PIDs listening on a given port. Returns list of {pid, name, cmd}."""
    results = []

    if SYSTEM == "Windows":
        try:
            out = subprocess.check_output(
                f'netstat -ano | findstr ":{port}"',
                shell=True, text=True, stderr=subprocess.DEVNULL,
            )
            seen_pids = set()
            for line in out.strip().split("\n"):
                parts = line.split()
                if len(parts) >= 5 and "LISTENING" in line:
                    pid = parts[-1]
                    if pid.isdigit() and pid not in seen_pids:
                        seen_pids.add(pid)
                        name, cmd = _get_process_info_win(pid)
                        results.append({"pid": int(pid), "name": name, "cmd": cmd})
        except subprocess.CalledProcessError:
            pass

    elif SYSTEM in ("Linux", "Darwin"):
        try:
            if SYSTEM == "Linux":
                out = subprocess.check_output(
                    f"ss -tlnp sport = :{port}",
                    shell=True, text=True, stderr=subprocess.DEVNULL,
                )
                for line in out.strip().split("\n")[1:]:
                    # Extract pid from users:(("python",pid=1234,fd=5))
                    if "pid=" in line:
                        for part in line.split(","):
                            if part.startswith("pid="):
                                pid = part.split("=")[1].rstrip(")")
                                if pid.isdigit():
                                    results.append({"pid": int(pid), "name": "", "cmd": ""})
            else:
                # macOS
                out = subprocess.check_output(
                    f"lsof -ti :{port}",
                    shell=True, text=True, stderr=subprocess.DEVNULL,
                )
                for pid in out.strip().split("\n"):
                    if pid.isdigit():
                        results.append({"pid": int(pid), "name": "", "cmd": ""})
        except subprocess.CalledProcessError:
            pass

    return results


def _get_process_info_win(pid: str) -> tuple[str, str]:
    """Get process name and command line on Windows."""
    try:
        out = subprocess.check_output(
            f'wmic process where "ProcessId={pid}" get Name,CommandLine /format:list',
            shell=True, text=True, stderr=subprocess.DEVNULL,
        )
        name = ""
        cmd = ""
        for line in out.strip().split("\n"):
            line = line.strip()
            if line.startswith("CommandLine="):
                cmd = line[12:]
            elif line.startswith("Name="):
                name = line[5:]
        return name, cmd
    except Exception:
        return "unknown", ""


def kill_pid(pid: int) -> bool:
    """Kill a process by PID. Returns True if successful."""
    try:
        if SYSTEM == "Windows":
            subprocess.run(
                f"taskkill /PID {pid} /F",
                shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        else:
            os.kill(pid, 9)
        return True
    except Exception:
        return False


def clear_port(
    port: int,
    protect_pid: int | None = None,
    dry_run: bool = False,
    wait: float = 1.0,
    verbose: bool = True,
) -> dict:
    """
    Clear all processes listening on a TCP port.

    Args:
        port: TCP port to clear.
        protect_pid: PID to protect (won't be killed). Defaults to current process.
        dry_run: If True, only report what would be killed.
        wait: Seconds to wait after killing for port release.
        verbose: Print status messages.

    Returns:
        {ok, port, killed, protected, errors, was_in_use}
    """
    if protect_pid is None:
        protect_pid = os.getpid()

    result = {
        "ok": True,
        "port": port,
        "killed": [],
        "protected": [],
        "errors": [],
        "was_in_use": False,
    }

    if not is_port_in_use(port):
        if verbose:
            print(f"  [ShadowClearPort] Port {port} is free.")
        return result

    result["was_in_use"] = True
    pids = find_pids_on_port(port)

    if verbose:
        print(f"  [ShadowClearPort] Port {port} occupied by {len(pids)} process(es)")

    for proc in pids:
        pid = proc["pid"]

        if pid == protect_pid:
            result["protected"].append(pid)
            if verbose:
                print(f"  [ShadowClearPort] Protected PID {pid} (self)")
            continue

        if dry_run:
            if verbose:
                print(f"  [ShadowClearPort] Would kill PID {pid} ({proc['name'] or '?'})")
            result["killed"].append(pid)
            continue

        success = kill_pid(pid)
        if success:
            result["killed"].append(pid)
            if verbose:
                print(f"  [ShadowClearPort] Killed PID {pid} ({proc['name'] or '?'})")
        else:
            result["errors"].append(pid)
            result["ok"] = False
            if verbose:
                print(f"  [ShadowClearPort] FAILED to kill PID {pid}")

    if result["killed"] and not dry_run and wait > 0:
        time.sleep(wait)

    # Verify
    if not dry_run and is_port_in_use(port):
        if verbose:
            print(f"  [ShadowClearPort] WARNING: Port {port} still in use after cleanup")
        result["ok"] = False
    elif not dry_run and result["killed"]:
        if verbose:
            print(f"  [ShadowClearPort] Port {port} cleared.")

    return result


def main():
    parser = argparse.ArgumentParser(
        prog="shadow-clear-port",
        description="ShadowClearPort — Kill duplicate processes on a TCP port",
        epilog="Shadows Company — nakedo.ai",
    )
    parser.add_argument("port", type=int, help="TCP port to clear")
    parser.add_argument("--dry-run", action="store_true", help="Report without killing")
    parser.add_argument("--protect", type=int, default=None, help="PID to protect from killing")
    parser.add_argument("--wait", type=float, default=1.0, help="Seconds to wait after kill (default: 1.0)")
    parser.add_argument("--quiet", action="store_true", help="Suppress output")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    args = parser.parse_args()

    if args.port < 1 or args.port > 65535:
        print("Error: port must be 1-65535", file=sys.stderr)
        sys.exit(1)

    result = clear_port(
        port=args.port,
        protect_pid=args.protect,
        dry_run=args.dry_run,
        wait=args.wait,
        verbose=not args.quiet,
    )

    if not result["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
