"""Local coding evaluation. The Docker CLI is the sole submission execution path."""
import ast
from collections.abc import Callable
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import tempfile
import time
from threading import Event
from uuid import uuid4

IMAGE = "python@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76"
SETUP = ("Local execution unavailable. Start Docker Desktop with Linux containers, "
         "the default seccomp profile and CPU, memory, swap and PID limits enabled. "
         "Install the runtime once with docker pull " + IMAGE)
MAX_BYTES = 65536

# Constant container entrypoint. The host never evaluates this program or the submission.
WORKER = r"""
import sys, json, math, io, contextlib, resource, signal
def cpu_limit(*_):
    raise TimeoutError("CPU timeout")
signal.signal(signal.SIGXCPU, cpu_limit)
resource.setrlimit(resource.RLIMIT_AS, (120 << 20, 120 << 20))
class Output(io.StringIO):
    def write(self, text):
        if self.tell() + len(text) > 8192:
            raise ValueError("Printed output exceeds 8192 characters")
        return super().write(text)

def normalize(value, depth=0):
    if depth > 64:
        raise ValueError("Return value too deeply nested")
    if type(value) in (list, tuple):
        return [normalize(v, depth+1) for v in value]
    if type(value) is dict and all(type(k) is str for k in value):
        return {k:normalize(v, depth+1) for k,v in value.items()}
    if value is None or type(value) in (str, int, bool) or (type(value) is float and math.isfinite(value)):
        return value
    raise TypeError("Unsupported return value. Use finite JSON values or tuples and string keys.")

source, name, arguments = json.load(sys.stdin)
print("ready", flush=True)
out = Output()
try:
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        ns = {"__name__": "submission"}
        exec(compile(source, "<submission>", "exec"), ns)
        fn = ns.get(name)
        if not callable(fn):
            raise NameError("Missing expected function " + name)
        actual = normalize(fn(**arguments))
        result = json.dumps([actual, out.getvalue(), ""], allow_nan=False)
except BaseException as exc:
    lines = []
    tb = exc.__traceback__
    while tb:
        if tb.tb_frame.f_code.co_filename == "<submission>":
            lines.append(str(tb.tb_lineno))
        tb = tb.tb_next
    if isinstance(exc, SyntaxError) and exc.lineno:
        lines.append(str(exc.lineno))
    location = " (line " + " → ".join(lines[-5:]) + ")" if lines else ""
    message = "Memory limit exceeded" if isinstance(exc, MemoryError) else str(exc)[:500]
    result = json.dumps([None, out.getvalue(), type(exc).__name__ + location + ": " + message])
print(result)
"""


@dataclass
class Result:
    number: int
    arguments: dict
    expected: object
    actual: object = None
    stdout: str = ""
    error: str = ""
    duration: float = 0
    passed: bool | None = None
    failure: str = ""

    @property
    def verdict(self) -> str:
        if self.failure:
            return self.failure
        if self.error:
            kind = self.error.split(":", 1)[0].split(" ", 1)[0]
            if kind in ("SyntaxError", "IndentationError", "TabError"):
                return "Syntax Error"
            if kind == "MemoryError":
                return "Memory Limit Exceeded"
            if self.error.startswith("TimeoutError") and self.error.endswith(": CPU timeout"):
                return "Time Limit Exceeded"
            return "Runtime Error"
        if self.passed is None:
            return "Evaluation Unavailable"
        return "Accepted" if self.passed else "Wrong Answer"



def equivalent(a: object, b: object) -> bool:
    if type(a) in (int, float) and type(b) in (int, float):
        if type(a) is type(b) is int:
            return a == b
        try:
            return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)
        except OverflowError:
            return False
    if isinstance(a, (tuple, list)) and isinstance(b, (tuple, list)):
        return len(a) == len(b) and all(equivalent(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(equivalent(a[k], b[k]) for k in a)
    return type(a) is type(b) and a == b


class RunError(Exception):
    """Unclassified failures belong to the evaluator, never to the learner."""

    def __init__(self, message: str, verdict: str = "Evaluation Unavailable"):
        super().__init__(message)
        self.verdict = verdict


def function_name(starter: str) -> str:
    if len(starter) <= MAX_BYTES:
        try:
            functions = [node.name for node in ast.parse(starter).body if isinstance(node, ast.FunctionDef)]
            if len(functions) == 1:
                return functions[0]
        except (SyntaxError, ValueError, RecursionError, OverflowError):
            pass
    raise RunError("Save starter code with exactly one top-level Python function in Question Bank.")


def local_cli(config: str) -> list[str]:
    docker = shutil.which("docker")
    sockets = [Path.home() / ".docker/run/docker.sock", Path("/var/run/docker.sock")]
    socket = next((p for p in sockets if p.is_socket()), None)
    if not docker or not socket:
        raise RunError(SETUP)
    cli = [docker, "--config", config, "--host", "unix://" + str(socket)]
    probe = "{{.OSType}} {{.MemoryLimit}} {{.SwapLimit}} {{.PidsLimit}} {{.CPUCfsQuota}} {{json .SecurityOptions}}"
    info = subprocess.run([*cli, "info", "--format", probe], env={}, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=5, check=True).stdout
    if not info.startswith(b"linux true true true true ") or b'name=seccomp,profile=builtin"' not in info:
        raise RunError(SETUP)
    return cli


def available() -> bool:
    try:
        with tempfile.TemporaryDirectory() as config:
            cli = local_cli(config)
            subprocess.run([*cli, "image", "inspect", IMAGE], env={}, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=4, check=True)
        return True
    except (OSError, RunError, subprocess.SubprocessError):
        return False


def exchange(cli: list[str], payload: bytes) -> bytes:
    """Bound both directions, including direct writes bypassing Python stdout."""
    name = "interview-debug-" + uuid4().hex
    cmd = [*cli, "run", "--pull=never", "--rm", "-i", "--name", name, "--network=none",
           "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user=65534:65534",
           "--pids-limit=1", "--cpus=1", "--memory=128m", "--memory-swap=128m", "--ipc=none",
           "--ulimit=cpu=3:4", "--ulimit=nofile=32:32",
           "--ulimit=core=0", "--log-driver=none", IMAGE, "python", "-ISB", "-c", WORKER]
    deadline = time.monotonic() + 7
    output = bytearray()

    def timeout() -> RunError:
        if not output.startswith(b"ready\n"):
            return RunError(SETUP)
        return RunError("Execution timeout.", "Time Limit Exceeded")

    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          env={}, bufsize=0) as proc, selectors.DefaultSelector() as io:
        assert proc.stdin and proc.stdout
        try:
            io.register(proc.stdin, selectors.EVENT_WRITE)
            io.register(proc.stdout, selectors.EVENT_READ)
            os.set_blocking(proc.stdin.fileno(), False)
            while io.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise timeout()
                for key, _ in io.select(remaining):
                    if key.fileobj is proc.stdin:
                        try:
                            payload = payload[os.write(key.fd, payload):]
                        except BlockingIOError:
                            continue
                        except BrokenPipeError:
                            payload = b""
                        if not payload:
                            io.unregister(key.fd)
                            proc.stdin.close()
                    else:
                        block = os.read(key.fd, 8192)
                        if not block:
                            io.unregister(key.fd)
                        output.extend(block)
                        if len(output) > MAX_BYTES:
                            raise RunError("Output exceeds 64 KiB.", "Runtime Error")
            try:
                code = proc.wait(timeout=max(0.1, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                raise timeout() from None
        finally:
            if proc.poll() is None:
                proc.kill()
                subprocess.run([*cli, "rm", "-f", name], env={}, capture_output=True, timeout=5)
    if code == 137:
        raise RunError("CPU timeout or memory limit exceeded.")
    if code == 152:
        raise RunError("Execution timeout (CPU limit).", "Time Limit Exceeded")
    if code in (125, 126, 127):
        raise RunError(SETUP)
    if code:
        raise RunError("Submission stopped without a result.")
    if not output.startswith(b"ready\n"):
        raise RunError(SETUP)
    return bytes(output[6:])


def decode(raw: bytes) -> tuple[object, str, str]:
    try:
        data = json.loads(raw.decode("utf-8"))
        json.dumps(data, allow_nan=False, ensure_ascii=False).encode()
        if isinstance(data, list) and len(data) == 3 and all(isinstance(s, str) for s in data[1:]):
            return data[0], data[1][:8192], data[2].strip()[:1000]
    except (ValueError, RecursionError, OverflowError):
        pass
    raise RunError("Invalid or unsupported output from submission.")


def run_cases(starter: str, source: str, cases: list[tuple], custom: bool = False,
              cancelled: Event | None = None, progress: Callable[[int], None] | None = None) -> list[Result]:
    name = function_name(starter)
    results = []
    try:
        with tempfile.TemporaryDirectory() as config:
            cli = local_cli(config)
            for number, (arguments, expected) in enumerate(cases, 1):
                if cancelled is not None and cancelled.is_set():
                    break
                result = Result(number, arguments, expected)
                start = time.monotonic()
                try:
                    payload = json.dumps([source, name, arguments], allow_nan=False).encode()
                    if len(payload) > 4 * MAX_BYTES:
                        raise RunError("Code and input exceed 256 KiB.")
                    result.actual, result.stdout, result.error = decode(exchange(cli, payload))
                    if not result.error and not custom:
                        result.passed = equivalent(result.actual, expected)
                except RunError as exc:
                    if str(exc) == SETUP:
                        raise
                    result.error = str(exc)
                    result.failure = exc.verdict
                except (RecursionError, ValueError, OverflowError):
                    result.error = "Unsupported input or output structure."
                    result.failure = "Evaluation Unavailable"
                result.duration = time.monotonic() - start
                results.append(result)
                if progress:
                    progress(number)
    except (OSError, subprocess.SubprocessError):
        raise RunError(SETUP) from None
    return results
