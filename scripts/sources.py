"""Fetch public observation and recording metadata. Never write the XC key to URL logs."""

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
import sys, json, subprocess, time, re, threading, os

BASE = Path(os.environ.get("YUXI_HOME") or Path(__file__).resolve().parents[1])
RUNTIME = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
CACHE = BASE / ".local" / "catalog"
MEDIA = BASE / "public" / "media"
CACHE.mkdir(exist_ok=True, parents=True)
MEDIA.mkdir(exist_ok=True, parents=True)


def key():
    local = CACHE.parent / "xc-key"
    if local.is_file():
        return local.read_text(encoding="utf-8").strip()
    env = BASE / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("XENO_CANTO_API_KEY="):
                return line.split("=", 1)[1].strip().strip("'\"")
    return os.getenv("XENO_CANTO_API_KEY", "")


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    tmp.replace(path)


def slug(sci):
    return re.sub("[^a-zA-Z0-9]+", "-", sci).strip("-").lower()


def ordered(rows):
    def ranking(row):
        rates = [row.get(i) for i in ("jan", "dec") if row.get(i) is not None]
        return (row.get("rate", sum(rates) / len(rates) if rates else -1), row.get("count", 0))

    return sorted(rows, key=ranking, reverse=True)


def birds():
    return ordered(json.loads((BASE / "data/hainan.json").read_text()))


STOP = threading.Event()
gates = {k: threading.Lock() for k in ("in", "xc")}
last = {"in": 0, "xc": 0}


def fetch(url, path, service=None, timeout=80):
    # Metadata requests retain their per-provider spacing, even with parallel media.
    if service:
        with gates[service]:
            interval = 1.15 if service == "in" else 1.4
            if STOP.wait(max(0, last[service] + interval - time.monotonic())):
                raise InterruptedError()
            last[service] = time.monotonic()
    if STOP.is_set():
        raise InterruptedError()
    if not re.fullmatch(r'https://[^\s"\\]+', url):
        raise ValueError("无效的素材地址")
    args = [
        "curl",
        "-q",
        "-fLsS",
        "--compressed",
        "--proto",
        "=https",
        "--max-filesize",
        "16000000",
        "--connect-timeout",
        "12",
        "--speed-limit",
        "600",
        "--speed-time",
        "15",
        "--max-time",
        str(timeout),
        "-o",
        str(path),
        "-w",
        "%{http_code}",
        "-K",
        "-",
    ]
    # Keep credentials off the command line and interrupt slow transfers on Stop.
    with subprocess.Popen(
        args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, **RUNTIME
    ) as proc:
        pending = 'url = "' + url + '"\n'
        while True:
            try:
                status, _ = proc.communicate(input=pending, timeout=0.25)
                break
            except subprocess.TimeoutExpired:
                pending = None
                if STOP.is_set():
                    proc.kill()
                    proc.communicate()
                    raise InterruptedError()
        if proc.returncode:
            error = TimeoutError if proc.returncode == 28 else IOError
            raise error(f"curl {proc.returncode} HTTP {status[:3]}")


def lookup(service, sci, suffix="", **params):
    path = CACHE / (service + "-" + slug(sci) + suffix + ".json")
    if path.exists():
        rows = json.loads(path.read_text())
        if rows or time.time() - path.stat().st_mtime < 86400:
            return rows
    if service == "in":
        query = dict(
            taxon_name=sci,
            photos="true",
            quality_grade="research",
            order_by="votes",
            per_page=60,
            photo_license="cc0,cc-by,cc-by-sa,cc-by-nc,cc-by-nc-sa,cc-by-nd,cc-by-nc-nd",
            fields="id,taxon.name,photos.url,photos.license_code,photos.attribution,photos.original_dimensions.width,photos.original_dimensions.height,annotations.controlled_value_id,annotations.vote_score,place_guess,quality_grade,faves_count",
        )
        url = "https://api.inaturalist.org/v2/observations?"
        field = "results"
    else:
        if not key():
            return []
        g, s = sci.split()[:2]
        query = dict(query=f"gen:{g} sp:{s}", key=key())
        url = "https://xeno-canto.org/api/3/recordings?"
        field = "recordings"
    query.update(params)
    tmp = path.with_suffix(".partial")
    for attempt in range(2):
        try:
            fetch(url + urlencode(query), tmp, service, timeout=30)
            data = json.loads(tmp.read_text())
            if field not in data:
                raise ValueError("unexpected response")
            matches = data[field]
            if service == "xc":
                matches = [
                    {
                        k: r.get(k)
                        for k in "id gen sp en rec cnt loc type file-name lic q length also status stage".split()
                    }
                    for r in matches
                    if r.get("grp") == "birds"
                ]
            write(path, matches)
            print(service, sci, suffix, len(matches), flush=True)
            return matches
        except (OSError, ValueError) as e:
            if STOP.is_set():
                raise InterruptedError()
            print("Retry", service, sci, str(e)[:50], flush=True)
            if attempt:
                raise IOError("素材来源暂时无法连接") from e
            if STOP.wait(2):
                raise InterruptedError()
        finally:
            tmp.unlink(missing_ok=True)
    return []


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as photos, ThreadPoolExecutor(5) as audio:
        for b in birds():
            photos.submit(lookup, "in", b["sci"])
            audio.submit(lookup, "xc", b["sci"])
