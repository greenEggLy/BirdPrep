"""Select representative licensed images and field recordings, save locally."""

from sources import *
import tempfile
from contextlib import nullcontext
from concurrent.futures import as_completed
import math, shutil

# Confirmed nomenclatural alternatives. Do not silently resolve splits by epithet.
ALIASES = {
    "Accipiter badius": ["Tachyspiza badia", "Tachyspiza badius"],
    "Ixobrychus eurhythmus": ["Botaurus eurhythmus"],
    "Ixobrychus cinnamomeus": ["Botaurus cinnamomeus"],
    "Charadrius atrifrons": ["Anarhynchus atrifrons"],
    "Charadrius dealbatus": ["Anarhynchus dealbatus"],
    "Charadrius veredus": ["Anarhynchus veredus"],
    "Amaurornis cinerea": ["Poliolimnas cinereus"],
    "Haliaeetus leucogaster": ["Icthyophaga leucogaster"],
    "Treron bicincta": ["Treron bicinctus"],
    "Caprimulgus affinis": ["Caprimulgus affinis"],
    "Garrulax castanotis": ["Pterorhinus castanotis"],
    "Sitta solangiae": ["Sitta solangiae"],
    "Tephrodornis virgatus": ["Tephrodornis virgata"],
    "Pterorhinus pectoralis": ["Garrulax pectoralis"],
    "Pterorhinus chinensis": ["Garrulax chinensis"],
    "Erythrogenys hypoleucos": ["Pomatorhinus hypoleucos"],
    "Psittiparus gularis": ["Paradoxornis gularis"],
    "Glaucidium brodiei": ["Taenioptynx brodiei"],
    "Francolinus pintadeanus": ["Francolinus pintadeanus"],
    "Phylloscopus hainanus": ["Phylloscopus hainanus"],
}


def region(loc):
    if re.search("Hainan|海南|海口|三亚|Jianfengling", loc, re.I):
        return 5
    if re.search(
        "China|Hong Kong|Taiwan|Macao|Guangdong|Fujian|Yunnan|Guangxi|Vietnam|Viet Nam|广东|广西|福建|香港|云南|台湾|臺灣",
        loc,
        re.I,
    ):
        return 3
    if re.search(
        "Thailand|Laos|Cambodia|Myanmar|Japan|Malaysia|Philippines|Singapore|Korea|Indonesia", loc, re.I
    ):
        return 1.2
    return 0


def photos(obs):
    result = []
    for x in obs:
        vals = {
            a["controlled_value_id"] for a in x.get("annotations", []) if (a.get("vote_score") or 0) >= 0
        }
        if vals.intersection({7, 8, 16, 19, 25, 26, 27, 28}):
            continue
        sex = "male" if 11 in vals and 10 not in vals else "female" if 10 in vals and 11 not in vals else ""
        for idx, p in enumerate(x.get("photos", [])):
            if not p["license_code"] or not re.match(
                r"https://(inaturalist-open-data.s3.amazonaws.com|static.inaturalist.org)/photos/\d+/square\.\w+$",
                p["url"],
            ):
                continue
            dims = p.get("original_dimensions") or {}
            w, h = dims.get("width", 1000), dims.get("height", 800)
            loc = x.get("place_guess") or ""
            score = (
                math.log2(1 + (x.get("faves_count") or 0)) * 1.6
                + region(loc) * 0.8
                + int(2 in vals) * 2
                + min(1, min(w, h) / 750) * 3
                - idx * 0.6
            )
            if min(w, h) < 420:
                score -= 3
            if not 0.9 < w / max(h, 1) < 1.9:
                score -= 1
            result.append(
                dict(
                    id=p["id"],
                    obs=x["id"],
                    sex=sex,
                    score=score,
                    author=p["attribution"],
                    license=p["license_code"],
                    source="https://www.inaturalist.org/observations/" + str(x["id"]),
                    remote=p["url"].replace("square.", "large."),
                    loc=loc,
                )
            )
    return sorted(result, key=lambda v: -v["score"])


def sounds(records):
    items = []
    for x in records:
        typ = (x["type"] or "").lower()
        if (
            not x.get("file-name")
            or "?" in typ
            or not x.get("lic")
            or x["status"] != "identified"
            or not str(x["id"]).isdigit()
        ):
            continue
        length = sum(
            int(t) * 60**n for n, t in enumerate((x["length"] or "").split(":")[::-1]) if t.isdigit()
        )
        if not 1 <= length <= 540:
            continue
        for kind in ("song", "call"):
            if not re.search(r"\b" + kind + r"s?\b", typ):
                continue
            if re.search("playback only|imitation|mimicry", typ):
                continue
            score = {"A": 7, "B": 5, "C": 2, "D": 0}.get(x["q"], 0) + region(
                (x["cnt"] or "") + " " + (x["loc"] or "")
            )
            score += 3 if typ == kind else (-2 if "song" in typ and "call" in typ else 0)
            score -= (
                1.4 * bool(x["also"])
                + 2 * ("juvenile" in (x["stage"] or ""))
                + max(0, (length - 10) / 4)
                + max(0, (6 - length) * 1.2)
            )
            if not (x["file-name"] or "").lower().endswith("mp3"):
                score -= 5
            source = "https://xeno-canto.org/" + str(x["id"])
            items.append(
                dict(
                    id=x["id"],
                    kind=kind,
                    score=score,
                    author=x["rec"],
                    license=x["lic"],
                    source=source,
                    remote=source + "/download",
                    loc=x["cnt"],
                    type=x["type"],
                    length=x["length"],
                )
            )
    return sorted(items, key=lambda v: -v["score"])


def candidates(service, sci, enhance=False):
    if sci == "Coracina macei":
        sci = "Coracina javensis"

    def valid(x):
        if service == "in" and "domesticus" in (x.get("taxon") or {}).get("name", ""):
            return False
        name = (x.get("taxon") or {}).get("name", "") if service == "in" else x["gen"] + " " + x["sp"]
        return " ".join(name.split()[:2]) in [sci] + ALIASES.get(sci, [])

    convert = photos if service == "in" else sounds
    for name in dict.fromkeys([sci] + ALIASES.get(sci, [])):
        rows = [x for x in lookup(service, name) if valid(x)]
        options = convert(rows)
        if not options:
            continue
        if service == "in" and sci == "Pterorhinus chinensis":
            hainan = [
                x
                for x in lookup(service, name, "-hainan", swlat=18.1, swlng=108.5, nelat=20.15, nelng=111.1)
                if valid(x)
            ]
            if photos(hainan):
                return photos(hainan) + options
        if service == "in" and enhance:
            for sex, num in [("male", 11), ("female", 10)]:
                if not any(v["sex"] == sex for v in options) and len(rows) >= 55:
                    rows.extend(
                        x
                        for x in lookup(service, name, "-" + sex, term_id=9, term_value_id=num, per_page=25)
                        if valid(x)
                    )
        if service == "xc" and enhance and len(rows) >= 95:
            for kind in ("song", "call"):
                if not any(v["kind"] == kind for v in options):
                    q = "gen:%s sp:%s type:%s" % (*name.split()[:2], kind)
                    rows.extend(x for x in lookup(service, name, "-" + kind, query=q) if valid(x))
        return convert(rows)
    return []


def download(item, photo, quick=False):
    tag = ("in-" if photo else "xc-") + str(item["id"])
    file = MEDIA / (tag + (".jpg" if photo else ".mp3"))
    if not file.exists():
        with tempfile.TemporaryDirectory(dir=CACHE) as temp:
            tmp = Path(temp) / "download.raw"
            url = item["remote"]
            if photo:
                medium = url.replace("/large.", "/medium.")
                first, fallback = (medium, url) if quick else (url, medium)
                try:
                    fetch(first, tmp, timeout=40 if quick else 18)
                except IOError as exc:
                    if STOP.is_set():
                        raise
                    # A bigger version of a stalled thumbnail costs another
                    # timeout. Move to the next licensed candidate instead.
                    if quick and isinstance(exc, TimeoutError):
                        raise
                    fetch(fallback, tmp, timeout=45)
            else:
                # Let a steadily progressing clip finish instead of repeatedly
                # discarding the first 45 seconds of data on a slow connection.
                fetch(url, tmp, timeout=120)
            with tmp.open("rb") as stream:
                head = stream.read(16)
            if not (
                (photo and head.startswith(b"\xff\xd8"))
                or (not photo and head.startswith((b"ID3", b"\xff")))
            ):
                if not shutil.which("ffmpeg"):
                    raise IOError("ffmpeg required for conversion")
                args = (
                    ["-frames:v", "1", "-q:v", "2"]
                    if photo
                    else ["-map_metadata", "-1", "-b:a", "160k", "-ar", "44100"]
                )
                dest = tmp.with_suffix(file.suffix)
                subprocess.run(
                    ["ffmpeg", "-v", "error", "-y", "-i", str(tmp), *args, str(dest)],
                    check=True,
                    timeout=35,
                    **RUNTIME,
                )
                tmp = dest
            tmp.replace(file)
    return {
        **{k: v for k, v in item.items() if k not in ("score", "remote", "obs")},
        "file": "media/" + file.name,
    }


def prepare(
    service,
    sci,
    enhance=True,
    refresh=False,
    *,
    limit=2,
    quick=False,
    existing=(),
    transfers=None,
    notify=None,
):
    """Append to the saved choices, never reshuffling an angle or clip in use."""
    photo = service == "in"
    path = CACHE / ("selection-" + service + "-" + slug(sci) + ".json")
    ready = json.loads(path.read_text()) if path.exists() else existing
    chosen = [] if refresh else [v for v in ready if (BASE / "public" / v["file"]).is_file()]
    if len(chosen) >= limit:
        return chosen
    if STOP.is_set():
        raise InterruptedError()
    opts = candidates(service, sci, enhance)
    by_id = {str(i["id"]): i for i in opts}
    used = {str(i["id"]) for i in chosen}
    tried = 0

    def reserve(batch):
        nonlocal tried
        reserved = chosen + batch
        free = [x for x in opts if str(x["id"]) not in used]
        if photo:
            # Prefer complementary sexes, then different observations and authors.
            for sex in ("male", "female"):
                if not any(c.get("sex") == sex for c in reserved):
                    matching = [i for i in free if i.get("sex") == sex]
                    if matching:
                        free = matching
                        break
            taken = {by_id.get(str(c["id"]), {}).get("obs") for c in reserved}
            free.sort(
                key=lambda i: (
                    i["obs"] in taken,
                    bool(i["sex"]),
                    any(c["author"] == i["author"] for c in reserved),
                    -i["score"],
                )
            )
        else:
            kinds = [k for k in ("song", "call") if not any(c["kind"] == k for c in reserved)]
            # Reserve the scarcer type first when a recording carries both labels.
            groups = [[x for x in free if x["kind"] == k] for k in kinds]
            free = min((g for g in groups if g), key=len, default=[])
        if not free:
            return None
        item = free[0]
        used.add(str(item["id"]))
        tried += 1
        return item

    def commit(result):
        chosen.append(result)
        write(path, chosen)
        if notify:
            notify()

    while len(chosen) < limit and tried < 4 and not STOP.is_set():
        batch = []
        while len(chosen) + len(batch) < limit and tried < 4:
            item = reserve(batch)
            if not item:
                break
            batch.append(item)
        if not batch:
            break
        with nullcontext(transfers) if transfers is not None else ThreadPoolExecutor(2) as pool:
            # Only this coordinator updates the selection file, in completion order.
            futures = [pool.submit(download, item, photo, quick) for item in batch]
            for future in as_completed(futures):
                try:
                    result = future.result()
                except InterruptedError:
                    if not STOP.is_set():
                        raise
                    continue
                except Exception:
                    continue
                commit(result)
    if STOP.is_set():
        raise InterruptedError()
    if not chosen and tried:
        raise IOError("素材下载失败")
    if not chosen:
        write(path, [])
    return chosen


if __name__ == "__main__":
    jobs = []
    with ThreadPoolExecutor(3) as photos_pool, ThreadPoolExecutor(2) as audio_pool:
        for b in birds():
            for pool, k in [(photos_pool, "in"), (audio_pool, "xc")]:
                jobs.append(pool.submit(prepare, k, b["sci"], True, "--refresh" in sys.argv))
        for f in jobs:
            f.result()
