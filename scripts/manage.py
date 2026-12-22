"""Local workbook import and course updates. Only listens on loopback."""

import base64
import io
import uuid
import math
import warnings
import webbrowser
import shutil
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlsplit
from build import BASE, ROOT, PRIVATE, build, state, write, package
from media import key, prepare
import json
import time
import sys
import os
import threading
import zipfile
import re
import hashlib
from collections import deque
from queue import SimpleQueue
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from trips import inspect_file, prepare_trip, profile_counts, get_lists
from sources import STOP
import identification

PORT = int(os.getenv("YUXI_PORT", "8765"))
URL = f"http://127.0.0.1:{PORT}"
LOCK = threading.RLock()
JOB = dict(app="yuxi", running=False, done=0, total=0, message="", version="", ready=False, id="")
LAST_ACTIVE = time.monotonic()
DESKTOP = os.environ.get("YUXI_DESKTOP") == "1"
LIBRARY = None


def clean(v):
    return " ".join(str(v or "").split())


def read_book(raw, region):
    try:
        import openpyxl
    except ImportError:
        raise ValueError("当前 Python 缺少 openpyxl，请通过启动羽习.command 打开。")
    stream = io.BytesIO(raw)
    with zipfile.ZipFile(stream) as z:
        if sum(f.file_size for f in z.infolist()) > 64000000:
            raise ValueError("工作簿过大，请用仅含清单的表格。")
    stream.seek(0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        wb = openpyxl.load_workbook(stream, read_only=True, data_only=True, keep_links=False)
    try:
        sheet = wb.worksheets[0]
        rows = sheet.iter_rows(max_col=min(sheet.max_column or 60, 60), values_only=True)
        cols = {}
        for i, r in enumerate(rows):
            cols = {clean(v).replace(" ", "").lower(): j for j, v in enumerate(r) if v}
            if set(cols).intersection({"中文名", "鸟名", "种名", "中文名称", "鸟种"}):
                break
            if i >= 9:
                break

        def col(*names):
            return next((cols[x] for x in names if x in cols), None)

        name = col("中文名", "鸟名", "种名", "中文名称", "鸟种")
        latin = col("学名", "拉丁名", "拉丁学名", "scientificname")
        if name is None or (region and latin is None):
            raise ValueError("首张工作表中请保留“中文名”列，地区清单还需“学名”或“拉丁名”列。")
        results = []
        for i, row in enumerate(rows):
            if i >= 20000:
                raise ValueError("请检查清单，首表超过了两万行。")

            def cell(n):
                return row[n] if n is not None and n < len(row) else None

            def num(n):
                v = cell(n)
                if v is None:
                    return None
                try:
                    x = float(str(v).replace("%", "").replace(",", "").strip())
                    return x if math.isfinite(x) and x >= 0 else None
                except ValueError:
                    return None

            cn = clean(cell(name))
            parts = clean(cell(latin)).split()
            sci = " ".join(parts[:2]).capitalize()
            if not cn or cn in ("合计", "总计", "中文名"):
                continue
            if region and not re.fullmatch("[A-Z][a-z-]+ [a-z-]+", sci):
                raise ValueError(f"请检查「{cn[:25]}」这一行的拉丁学名。")
            b = {"name": cn, "sci": sci}
            if region:
                jan = num(col("ebird一月频率%", "ebird1月频率%", "1月频率", "ebird一月频率"))
                dec = num(col("ebird十二月频率%", "ebird12月频率%", "12月频率", "ebird十二月频率"))
                n1, n2 = col("1月记录次数", "一月记录次数"), col("12月记录次数", "十二月记录次数")
                count = (
                    (num(n1) or 0) + (num(n2) or 0)
                    if n1 != None or n2 != None
                    else num(col("记录数量", "记录次数", "记录数")) or 0
                )
                b.update(
                    jan=jan,
                    dec=dec,
                    count=count,
                    order=clean(cell(col("目", "目名"))),
                    family=clean(cell(col("科", "科名"))),
                )
                score = col("预习频率%")
                if score is not None:
                    rate = num(score)
                    if rate is None or not 0 < rate <= 100:
                        raise ValueError(f"请检查「{cn[:25]}」的预习频率，公式需先计算并保存。")
                    b["rate"] = rate
            results.append(b)
        if not results:
            raise ValueError("首张工作表没有可导入的鸟种。")
        return results
    finally:
        wb.close()


def update(data):
    if not data.get("area") and not data.get("seen"):
        raise ValueError("请至少选择一份清单。")
    st = state()
    current = ""
    if data.get("area"):
        name = clean(data.get("name", ""))
        if not name or len(name) > 22:
            raise ValueError("请填写 1–22 字的目的地名称。")
        rows = read_book(base64.b64decode(data["area"], validate=True), True)
        area = next((r for r in st["areas"] if r["name"] == name), None)
        if area and area.get("filtered"):
            raise ValueError("与现有行程重名，请给旧版清单换一个名称。")
        if area is None:
            area = {"name": name, "id": uuid.uuid4().hex[:12]}
            st["areas"].append(area)
        current = area["id"]
        area["rows"] = rows
    if data.get("seen"):
        st["seen"] = read_book(base64.b64decode(data["seen"], validate=True), False)
        st["profiles"] = {"center": st["seen"]}
    f = PRIVATE / "courses.json"
    if f.is_file():
        shutil.copyfile(f, PRIVATE / "courses.previous.json")
    write(f, st)
    publish()
    JOB.update(total=0, id="", message="")
    return {"id": current}


def publish():
    # Media and notes can finish concurrently. Only one writer builds library.js.
    with LOCK:
        return _publish()


def _publish():
    global LIBRARY
    data = build()
    version = hashlib.sha256(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()[:12]
    LIBRARY = {"version": version, "library": data}
    JOB["version"] = version
    return data


def settings():
    return dict(
        saved=profile_counts(),
        audio=bool(key()),
        desktop=DESKTOP,
        customKey=(PRIVATE / "xc-key").exists(),
        identification=identification.public_settings(),
    )


def audio_key(data):
    value = clean(data.get("key"))
    path = PRIVATE / "xc-key"
    if not value:
        path.unlink(missing_ok=True)
    else:
        if not re.fullmatch(r"[!-~]{4,256}", value):
            raise ValueError("请检查密钥格式。")
        with path.open("w", encoding="utf-8") as out:
            path.chmod(0o600)
            out.write(value)
    return settings()


WORKERS = {"in": 3, "xc": 2}
KINDS = {"in": "photos", "xc": "sounds"}


def refresh(work, details):
    """Each queue advances by species, dispatching both assets together."""
    first = {sci for sci, _ in work[:5]}
    waiting_for = {sci for sci, services in work[:5] if "in" in services}
    remaining = {sci: len(services) for sci, services in work}
    queues = {k: deque(s for s, tasks in work if k in tasks) for k in KINDS}
    available = {k: {sci for sci, _ in work if details[sci][kind]} for k, kind in KINDS.items()}
    pending = {}
    updates = SimpleQueue()
    dirty = False
    last_commit = time.monotonic()

    def fill(service):
        free = WORKERS[service] - sum(k == service for k, _ in pending.values())
        while free and queues[service] and not STOP.is_set():
            sci = queues[service].popleft()
            task = pools[service].submit(
                prepare,
                service,
                sci,
                False,
                limit=2,
                quick=True,
                existing=details[sci][KINDS[service]],
                transfers=transfers[service],
                notify=lambda k=service, s=sci: updates.put((k, s)),
            )
            pending[task] = (service, sci)
            free -= 1

    try:
        with (
            ThreadPoolExecutor(2 * WORKERS["in"]) as images,
            ThreadPoolExecutor(2 * WORKERS["xc"]) as clips,
            ThreadPoolExecutor(WORKERS["in"]) as photos,
            ThreadPoolExecutor(WORKERS["xc"]) as audio,
        ):
            pools = {"in": photos, "xc": audio}
            transfers = {"in": images, "xc": clips}
            for service in KINDS:
                fill(service)
            while pending:
                ready, _ = wait(pending, timeout=0.15, return_when=FIRST_COMPLETED)
                if STOP.is_set():
                    for future in pending:
                        future.cancel()
                    break
                urgent = False
                while not updates.empty():
                    service, sci = updates.get()
                    available[service].add(sci)
                    urgent |= service == "in" and sci in first
                    dirty = True
                for future in ready:
                    service, sci = pending.pop(future)
                    try:
                        result = future.result()
                        if result:
                            available[service].add(sci)
                            dirty = True
                        else:
                            JOB["missing"] += 1
                    except Exception:
                        JOB["failed"] += 1
                    if service == "in":
                        waiting_for.discard(sci)
                    JOB["processed"] += 2 - len(details[sci][KINDS[service]])
                    remaining[sci] -= 1
                    if not remaining[sci]:
                        JOB["done"] += 1
                can_enter = bool(first & available["in"]) or not waiting_for
                if dirty and (
                    urgent
                    or not pending
                    or (can_enter and not JOB["ready"])
                    or time.monotonic() - last_commit >= 1
                ):
                    publish()
                    last_commit = time.monotonic()
                    dirty = False
                if can_enter:
                    JOB["ready"] = True
                JOB.update(photos=len(available["in"]), sounds=len(available["xc"]))
                for service in KINDS:
                    fill(service)
        if dirty or STOP.is_set():
            latest = publish()
            JOB.update(
                **{
                    kind: sum(bool(latest["details"][sci][kind]) for sci, _ in work)
                    for kind in KINDS.values()
                }
            )
        if STOP.is_set():
            JOB.update(message="已停止下载，现有素材已保留。", stopped=True)
            return
        message = "素材整理完成。"
        if JOB["failed"] or JOB["missing"]:
            message += f"查询失败 {JOB['failed']} 项，暂无可用素材 {JOB['missing']} 项。"
        if not JOB["audio"]:
            message += "可在设置中添加 Xeno-canto 密钥补充鸟鸣。"
        JOB["message"] = message
    except Exception:
        JOB["message"] = "下载中断，已保留完成的素材，可以重试。"
        JOB["failed"] += 1
    finally:
        STOP.clear()
        JOB.update(running=False, ready=True, stopping=False)


def start_download(course_id=""):
    if JOB["running"]:
        raise ValueError("已有下载正在进行。")
    data = publish()
    courses = [c for c in data["courses"] if not course_id or c["id"] == course_id]
    if not courses or not any(c["birds"] for c in courses):
        raise ValueError("请先生成一份预习内容。")
    unique = dict.fromkeys(b["sci"] for c in courses for b in c["birds"])
    audio = bool(key())
    details = data["details"]
    work = []
    units = 0
    for sci in unique:
        services = []
        for service, kind in KINDS.items():
            if service == "xc" and not audio:
                continue
            count = len(details[sci][kind])
            if count < 2:
                services.append(service)
                units += 2 - count
        work.append((sci, services))
    ready = any(details[sci]["photos"] for sci, _ in work[:5])
    STOP.clear()
    JOB.update(
        running=True,
        stopping=False,
        stopped=False,
        id=course_id,
        ready=ready,
        done=sum(not services for _, services in work),
        total=len(work),
        processed=0,
        units=units,
        audio=audio,
        photos=sum(bool(details[sci]["photos"]) for sci in unique),
        sounds=sum(bool(details[sci]["sounds"]) for sci in unique),
        failed=0,
        missing=0,
        message="",
    )
    if units:
        threading.Thread(target=refresh, args=(work, details), daemon=True).start()
    else:
        JOB.update(ready=True, running=False, message="已复用本机素材。")
    return status()


def status():
    return {**JOB, "audio": bool(key()), "notes": identification.STATUS.copy()}


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript",
        ".css": "text/css",
        ".svg": "image/svg+xml",
        ".webmanifest": "application/manifest+json",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, *args):
        pass

    def list_directory(self, path):
        self.send_error(404)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        super().end_headers()

    def answer(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def recording(self, path):
        file = ROOT / path[1:]
        if not file.is_file():
            return self.send_error(404)
        size = file.stat().st_size
        start, end = 0, size - 1
        part = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if part:
            left, right = part.groups()
            if left:
                start = int(left)
                if right:
                    end = min(end, int(right))
            elif right:
                start = max(0, size - int(right))
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
        self.send_response(206 if part else 200)
        if part:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        with file.open("rb") as f:
            f.seek(start)
            try:
                self.wfile.write(f.read(end - start + 1))
            except (ConnectionResetError, BrokenPipeError):
                pass

    def do_GET(self):
        if not self.local():
            return self.send_error(403)
        path = urlsplit(self.path).path
        if re.fullmatch(r"/media/xc-\d+\.mp3", path):
            return self.recording(path)
        global LAST_ACTIVE
        LAST_ACTIVE = time.monotonic()
        if path == "/api/status":
            return self.answer(status())
        if path == "/api/settings":
            return self.answer(settings())
        if path == "/api/library":
            if LIBRARY is None:
                with LOCK:
                    publish()
            return self.answer(LIBRARY)
        if path == "/api/pack":
            with LOCK:
                if JOB["running"]:
                    return self.send_error(409, "Download in progress")
                package()
                p = BASE / "dist" / "羽习-离线版.zip"
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", "attachment; filename=yuxi-offline.zip")
                self.send_header("Content-Length", str(p.stat().st_size))
                self.end_headers()
                with p.open("rb") as stream:
                    shutil.copyfileobj(stream, self.wfile)
            return
        super().do_GET()

    def do_POST(self):
        if (
            not self.local()
            or self.headers.get("Origin") != "http://" + self.headers["Host"]
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send_error(403)
        size = int(self.headers.get("Content-Length", "0"))
        if size < 0 or size > 34 * 1024**2:
            return self.answer({"error": "清单过大"}, 413)
        try:
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("数据格式错误。")
            if self.path == "/api/stop":
                if JOB["running"]:
                    JOB["stopping"] = True
                    STOP.set()
                return self.answer(status())
            if self.path == "/api/notes/check":
                identification.codex_cli()
                return self.answer({"ok": True})
            if self.path == "/api/inspect":
                return self.answer(inspect_file(data))
            if self.path == "/api/counts":
                from ebird import TAX_FILE, taxonomy

                taxa = taxonomy() if TAX_FILE.exists() or (BASE / "data/names.json").is_file() else []
                return self.answer(get_lists(data, state(), taxa)[2])
            if self.path == "/api/preview":
                with LOCK:
                    result = prepare_trip(data)
                return self.answer(result)
            with LOCK:
                if self.path == "/api/notes/settings":
                    return self.answer(identification.configure(data))
                if self.path == "/api/notes/stop":
                    return self.answer(identification.stop())
                if self.path == "/api/notes/start":
                    library = LIBRARY["library"] if LIBRARY else publish()
                    return self.answer(
                        identification.start(library, data.get("id"), publish, data.get("sci", ""))
                    )
                if JOB["running"]:
                    raise ValueError("请等待本次素材下载完成。")
                if identification.STATUS["running"] and self.path in ("/api/quit", "/api/import"):
                    raise ValueError("请先停止生成辨识要点。")
                if self.path == "/api/import":
                    return self.answer(update(data))
                if self.path == "/api/fetch":
                    return self.answer(start_download(data.get("id", "")))
                if self.path == "/api/settings":
                    return self.answer(audio_key(data))
                if self.path == "/api/generate":
                    with_notes = data.get("withNotes") is True
                    if identification.STATUS["running"]:
                        if with_notes:
                            raise ValueError("已有辨识任务正在进行。")
                        if any(
                            a["id"] == identification.STATUS["id"]
                            and a.get("place") == clean(data.get("name"))
                            and a.get("months") == sorted(set(data.get("months", [])))
                            for a in state()["areas"]
                        ):
                            raise ValueError("更新同一行程前，请先停止它的辨识任务。")
                    result = prepare_trip(data, True)
                    start_download(result["id"])
                    if with_notes:
                        identification.start(LIBRARY["library"], result["id"], publish)
                    return self.answer(dict(result=result, job=status()))
                if self.path == "/api/quit" and DESKTOP:
                    self.answer(dict(ok=True))
                    return self.server.shutdown()
                self.send_error(404)
        except UnicodeError:
            self.answer({"error": "请检查文件编码，柱状图需使用 UTF-8 原表。"}, 400)
        except ValueError as e:
            self.answer({"error": str(e)[:100]}, 400)
        except Exception:
            self.answer({"error": "未能完成操作，请检查文件格式和本机存储空间。"}, 400)


def run():
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        import urllib.request

        try:
            with urllib.request.urlopen(URL + "/api/status", timeout=2) as res:
                if json.load(res).get("app") == "yuxi":
                    webbrowser.open(URL)
                    sys.exit()
        except Exception:
            pass
        sys.exit("本机服务端口被占用，可以直接打开 public/index.html 离线学习。")
    if DESKTOP or not (ROOT / "library.js").exists():
        publish()
    if DESKTOP:

        def stop_idle():
            while True:
                time.sleep(30)
                if (
                    not JOB["running"]
                    and not identification.STATUS["running"]
                    and time.monotonic() - LAST_ACTIVE > 300
                ):
                    server.shutdown()
                    return

        threading.Thread(target=stop_idle, daemon=True).start()
    print(f"羽习已在本机启动 {URL}，关闭此窗口即可停止。", flush=True)
    if "--no-open" not in sys.argv:
        threading.Timer(0.4, webbrowser.open, [URL]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    run()
