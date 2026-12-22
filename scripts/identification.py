"""Source-grounded bird notes. No user uploads or media are sent to the model."""

from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
from urllib.parse import urlsplit

from sources import BASE, RUNTIME, write
from ebird import taxonomy

PRIVATE = BASE / ".local"
CANCEL = threading.Event()
STATUS = dict(running=False, message="", id="", total=0, done=0, saved=0, failed=0)
DEFAULT_URL = "https://api.openai.com/v1"


class ProviderError(ValueError):
    """Only fixed, safe messages from this class may be displayed."""


class MissingEvidence(Exception):
    pass


def configuration():
    path = PRIVATE / "id-provider.json"
    return json.loads(path.read_bytes()) if path.exists() else {"provider": "codex"}


def public_settings():
    c = configuration()
    return dict(
        provider=c["provider"],
        base=c.get("base", DEFAULT_URL),
        model=c.get("model", ""),
        hasKey=bool(c.get("key")),
    )


def endpoint(base):
    try:
        p = urlsplit(base)
        _ = p.port
        local = p.hostname in ("localhost", "127.0.0.1", "::1")
        if (
            not p.hostname
            or not (p.scheme == "https" or (local and p.scheme == "http"))
            or not re.fullmatch(r"[A-Za-z0-9:/._~%+\[\]-]{1,512}", base)
            or "%" in p.netloc
            or "/../" in base
        ):
            raise ValueError
    except ValueError:
        raise ProviderError("请填 HTTPS Base URL，本机服务也可用 http://127.0.0.1:端口/v1。")
    return base if base.endswith("/chat/completions") else base + "/chat/completions"


def configure(d):
    if STATUS["running"]:
        raise ProviderError("请先停止生成辨识要点。")
    path = PRIVATE / "id-provider.json"
    if d.get("forget") is True:
        path.unlink(missing_ok=True)
        return public_settings()
    c = configuration()
    provider = d.get("provider")
    if provider == "api":
        base = str(d.get("base", "")).strip().rstrip("/")
        endpoint(base)
        model = str(d.get("model", "")).strip()
        if not model or len(model) > 160 or not model.isprintable():
            raise ProviderError("请填写模型名称。")
        key = str(d.get("key") or "").strip()
        if not key and c.get("base") == base:
            key = c.get("key", "")
        if not re.fullmatch(r"[!-~]{1,1024}", key) or '"' in key or "\\" in key:
            raise ProviderError("请输入 API Key，更换地址时需重新填写。")
        c.update(base=base, model=model, key=key)
    elif provider != "codex":
        raise ProviderError("请选择本机 Codex 或 OpenAI 兼容 API。")
    c["provider"] = provider
    with tempfile.NamedTemporaryFile(dir=PRIVATE, delete=False) as fp:
        fp.write(json.dumps(c).encode())
    os.replace(fp.name, path)
    return public_settings()


def cli_env():
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("OPENAI_", "CODEX_", "XENO_CANTO_")) or k == "CODEX_HOME"
    }
    if os.name != "nt":
        env["PATH"] = (
            env.get("PATH", "") + ":/opt/homebrew/bin:/usr/local/bin:" + str(Path.home() / ".local/bin")
        )
    return env


def codex_cli():
    env = cli_env()
    candidates = [shutil.which("codex", path=env.get("PATH"))]
    if os.name == "nt":
        candidates.append(Path(os.getenv("APPDATA", "")) / "npm/codex.cmd")
    else:
        candidates[:0] = [
            Path(
                "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"
            ),
            Path("/Applications/Codex.app/Contents/Resources/codex"),
        ]
    for exe in candidates:
        if not exe or not Path(exe).is_file():
            continue
        try:
            status = subprocess.run(
                [str(exe), "login", "status"],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=6,
                **RUNTIME,
            )
            if status.returncode == 0 and b"logged in using chatgpt" in status.stdout.lower():
                return str(exe)
        except (OSError, subprocess.TimeoutExpired):
            continue
    raise ProviderError("未找到已用 ChatGPT 登录的 Codex CLI。请先安装并运行 codex login，或选择 API。")


def run_command(args, content, timeout, **kwargs):
    if CANCEL.is_set():
        raise InterruptedError
    deadline = time.monotonic() + timeout
    with subprocess.Popen(
        args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **kwargs, **RUNTIME
    ) as proc:
        pending = content.encode()
        while True:
            try:
                out, _ = proc.communicate(pending, timeout=0.25)
                return proc.returncode, out
            except subprocess.TimeoutExpired:
                pending = None
                if CANCEL.is_set() or time.monotonic() > deadline:
                    proc.kill()
                    proc.communicate()
                    if CANCEL.is_set():
                        raise InterruptedError
                    raise TimeoutError


def http(url, config=None, payload=None):
    # Keep auth headers off the process list. Reject redirects rather than forwarding a key.
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "response"
        args = [
            "curl",
            "-q",
            "--silent",
            "--compressed",
            "--globoff",
            "--max-filesize",
            "2000000",
            "--connect-timeout",
            "10",
            "--max-time",
            "100" if config else "18",
            "--output",
            str(out),
            "--write-out",
            "%{http_code}",
            "--config",
            "-",
            url,
        ]
        headers = ""
        if config:
            data = Path(folder) / "request"
            data.write_bytes(json.dumps(payload, ensure_ascii=False).encode())
            args += ["-H", "Content-Type: application/json", "--data-binary", "@" + str(data)]
            headers = 'header = "Authorization: Bearer ' + config["key"] + '"\n'
        code, status = run_command(args, headers, 105 if config else 22)
        if code or status != b"200":
            if not config:
                raise MissingEvidence
            if status in (b"401", b"403"):
                raise ProviderError("API 鉴权失败，请检查密钥和模型权限。")
            if status == b"429":
                raise ProviderError("API 限流或额度不足，请稍后重试。")
            raise ProviderError("API 请求失败，请检查网络、Base URL 和模型名称。")
        return out.read_bytes().decode("utf-8", "replace")


class SpeciesPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            d = dict(attrs)
            self.meta[d.get("property") or d.get("name")] = d.get("content") or ""


def evidence(code):
    if not re.fullmatch("[a-z0-9]{3,24}", code):
        raise MissingEvidence
    url = "https://ebird.org/species/" + code
    page = SpeciesPage()
    page.feed(http(url))
    meta = page.meta
    summary = " ".join((meta.get("og:description") or meta.get("description", "")).split())
    if meta.get("og:url", "").rstrip("/") != url or not 40 <= len(summary) <= 4500:
        raise MissingEvidence
    return [{"id": 1, "url": url, "text": summary}]


def instructions():
    path = BASE / "data/bird-id-notes.md"
    if not path.exists():
        path = Path(__file__).resolve().parents[1] / "skills/bird-id-notes/SKILL.md"
    return path.read_text(encoding="utf-8").split("\n---\n", 1)[-1].strip()


def ask(config, task):
    system = instructions()
    user = json.dumps(task, ensure_ascii=False)
    if config["provider"] == "codex":
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "result.json"
            args = [
                config["cli"],
                "exec",
                "--ephemeral",
                "--ignore-user-config",
                "--skip-git-repo-check",
                "--sandbox",
                "read-only",
                "--disable",
                "shell_tool",
                "--disable",
                "apps",
                "-c",
                'web_search="disabled"',
                "--output-last-message",
                str(dest),
                "-",
            ]
            rc, _ = run_command(args, system + "\n\n" + user, 150, cwd=folder, env=cli_env())
            if rc or not dest.is_file():
                raise ProviderError("Codex 调用失败，请检查 CLI 版本、网络、登录状态和订阅额度。")
            return dest.read_text(encoding="utf-8")
    body = {
        "model": config["model"],
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    result = http(endpoint(config["base"]), config, body)
    try:
        return json.loads(result)["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise ProviderError("API 未返回 Chat Completions 格式的结果。")


def parse_result(raw, refs):
    if not isinstance(raw, str) or len(raw) > 4000:
        raise MissingEvidence
    try:
        result = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip()))
    except ValueError:
        raise MissingEvidence
    if not isinstance(result, dict):
        raise MissingEvidence
    indices = result.get("sources")
    urls = {ref["id"]: ref["url"] for ref in refs}
    if (
        not isinstance(indices, list)
        or not indices
        or any(type(i) is not int or i not in urls for i in indices)
    ):
        raise MissingEvidence
    notes = []
    for field, limit in (("identification", 90), ("comparison", 70), ("habitat", 50)):
        value = result.get(field, "")
        if not isinstance(value, str) or len(value) > limit or re.search(r"https?://|[<>]", value, re.I):
            raise MissingEvidence
        notes.append(" ".join(value.split()))
    if not re.search("[一-鿿]", notes[0]):
        raise MissingEvidence
    return notes + [urls[i] for i in dict.fromkeys(indices)]


def start(library, course_id, publish, only=""):
    if STATUS["running"]:
        raise ProviderError("已有辨识任务正在进行。")
    course = next((c for c in library["courses"] if c["id"] == course_id), None)
    if not course or (only and not any(b["sci"] == only for b in course["birds"])):
        raise ProviderError("请选择有效的行程和鸟种。")
    targets = [
        b["sci"]
        for b in course["birds"]
        if (not only or b["sci"] == only) and not library["details"][b["sci"]]["notes"]
    ]
    CANCEL.clear()
    STATUS.update(
        running=bool(targets),
        stopping=False,
        id=course_id,
        total=len(targets),
        done=0,
        saved=0,
        failed=0,
        current="",
        message="" if targets else "已有全部辨识要点。",
    )
    if targets:
        threading.Thread(target=generate, args=(targets, publish), daemon=True).start()
    return STATUS.copy()


def stop():
    if STATUS["running"]:
        STATUS["stopping"] = True
        CANCEL.set()
    return STATUS.copy()


def generate(targets, publish):
    from build import generated_notes

    message = ""
    try:
        config = configuration()
        if config["provider"] == "codex":
            config["cli"] = codex_cli()
        index = {r["sciName"]: r for r in taxonomy() if r.get("category") == "species"}
        notes = generated_notes()
        last = 0
        for sci in targets:
            taxon = index.get(sci)
            STATUS["current"] = taxon["comName"] if taxon else sci
            if CANCEL.wait(max(0, last + 1.2 - time.monotonic())):
                break
            last = time.monotonic()
            try:
                if not taxon:
                    raise MissingEvidence
                refs = evidence(taxon["speciesCode"])
                response = ask(config, dict(name=taxon["comName"], sci=sci, evidence=refs))
                result = parse_result(response, refs)
                if CANCEL.is_set():
                    break
                notes[sci] = result
                write(PRIVATE / "id-notes.json", notes)
                publish()
                STATUS["saved"] += 1
            except MissingEvidence:
                STATUS["failed"] += 1
            STATUS["done"] += 1
        if STATUS["failed"]:
            message = f"{STATUS['failed']} 种资料不足或返回格式有误。"
    except InterruptedError:
        message = "已停止。"
    except ProviderError as exc:
        message = str(exc)
    except TimeoutError:
        message = "生成超时，请稍后重试。"
    except Exception:
        message = "生成中断，请检查网络或本机存储。"
    finally:
        if CANCEL.is_set():
            message = "已停止。"
        STATUS.update(
            running=False,
            stopping=False,
            current="",
            message=f"已新增 {STATUS['saved']} 种辨识要点。" + message,
        )
