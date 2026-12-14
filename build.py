#!/usr/bin/env python3
"""Build vícestránkového webu Bite Marks Media: _data/*.json + templates/ + assets/ -> dist/.

    python3 build.py
Obsah je v _data/ (cs.json, en.json, spolecne.json, partneri.json) a upravuje ho klientka v administraci (/admin/,
backend webhunter-admin). Po uložení web přegeneruje GitHub Action (.github/workflows/deploy.yml).
CZ je v kořeni, EN pod /en/. CZ určuje pořadí projektů a fotky, EN jen překládá texty (párování přes slug).
Fotky z administrace (img/uploads/…) se převádí stejně jako ostatní (klíč u-<název>).
Obrázky se převádí do WebP jen jednou (cache .cache/), vše s ?v=<hash>.
"""
import hashlib
import os
import json
import re
import shutil
import subprocess
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup, escape
from PIL import Image

ROOT = Path(__file__).resolve().parent
A = ROOT / "assets"
SRC = A / "src"
DIST = ROOT / "dist"
CACHE = ROOT / ".cache"
SITE = json.loads((ROOT / "_data/site.json").read_text())
BASE = SITE["base"]
SITE_URL = SITE["url"]

# klíč -> (zdroj v assets/src, šířky, ořez)
IMAGES = {
    "cover-genz": ("genz-str-01.webp", [480, 900], None),
    "cover-kvt": ("kvt-str-01.webp", [480, 900], None),
    "cover-shr": ("shr-str-01.webp", [480, 900], None),
    "cover-ci": ("str-01.webp", [480, 900], None),
    "cover-k26": ("forbes-str-01.webp", [480, 900], None),
    "aero-1": ("Aero_BMM_05.webp", [480, 675], None),
    "aero-2": ("Aero_BMM_01.webp", [480, 675], None),
    "aero-3": ("Aero_BMM_03.webp", [480, 675], None),
    "aero-5": ("Aero_BMM_02.webp", [480, 675], None),
    "aero-6": ("Aero_BMM_06.webp", [480, 675], None),
    "aero-7": ("Aero_BMM_07.webp", [480, 675], None),
    "aero-poster": ("aero-poster.jpg", [696], None),
    "haso-arch": ("v/haso-3.jpg", [800, 1400, 2200], None),
    "haso-run": ("v/haso-4.jpg", [800, 1400, 2200], None),
    "haso-print": ("v/haso-5.jpg", [600, 1086], None),
    "haso-medal": ("v/haso-6.jpg", [600, 997], None),
    "v-asd": ("ASD_Fest_vizual_sirka.webp", [800, 1400, 1915], None),
    "asd-web": ("rerospace-defence.webp", [600, 1100], None),
    "asd-video": ("v/asd-video.jpg", [800, 1280], None),
    "valerie-brand": ("v/valerie-brand.jpg", [480, 667], None),
    "p-valerie": ("valerie.png", [500], None),
    "p-maryna": ("maryna.png", [500], None),
    "akom": ("AKOM-BMM-1-1.webp", [600, 1100], None),
    "j-manazer": ("manazer-roku-Macek.webp", [640, 1200], None),
    "j-asd": ("ASD_Fest_vizual_sirka.webp", [640, 1200], None),
    "j-compas": ("COMPAS-foto-3.webp", [640, 1200], None),
    "j-tos": ("DSC00689.webp", [640, 1200], None),
    "j-wikov": ("IMG_1214.webp", [640, 1200], None),
    "j-msv": ("MSV-vyroba-manufacture-renei-interier12.webp", [640, 1200], None),
    "j-rohde": ("vimperk-25-years-promotional-image-rohde-schwarz_200_121303_1920_1080_4.webp", [640, 1200], None),
    "j-raben": ("EVAK5920-zm.webp", [640, 1200], None),
    "j-doosan": ("CR_STROJE_ENERGIE_FIRMY_DOOSAN_SKODA_POWER_PLZEN_10_575.webp", [640, 1200], None),
    # vlastní art-direction rendery (vygenerované pro web, ne z moodboardu) a produktové kompozice
    "r-cherry": ("r/cherry.jpg", [960, 1440, 1920], None),
    "r-stuha": ("r/stuha.jpg", [800, 1200, 1600, 2400, 3200], None),  # stuha od klientky (4x-UltraSharp, 2×), nahoře dokreslená obloha
    "r-cherry-m": ("r/cherry-m.jpg", [600, 900], None),
    "r-suede": ("r/suede.jpg", [800, 1200, 1600], None),
    "r-suede-p": ("r/suede-p.jpg", [600, 870], None),
    "r-covers": ("r/covers.jpg", [800, 1300, 2000], None),
    "r-cars": ("r/carousels.jpg", [800, 1300, 1800], None),
    "r-covers-p": ("r/covers-p.jpg", [600, 900, 1200], None),
    "r-cars-p": ("r/cars-p.jpg", [600, 900, 1200], None),
    "r-aero": ("r/aero-duo.jpg", [800, 1350], None),
    "asd-spark": ("v/asd-12.jpg", [600, 1024], None),
    "konf": ("Konference-Zeny-Zenam-2024_3.webp", [800, 1400, 1920], None),
    "tech": ("DSC03180.webp", [800, 1400, 1920], None),
    "haso-trail": ("v/haso-9.jpg", [600, 941], None),
}
for i, src in enumerate(["Premiovy-merchandise-12", "Premiovy-merchandise-3", "Premiovy-merchandise-6", "Premiovy-merchandise-10",
                         "Premiovy-merchandise-8", "Premiovy-merchandise-7", "Premiovy-merchandise", "Premiovy-merchandise-4",
                         "Premiovy-merchandise-2", "Premiovy-merchandise-5", "Premiovy-merchandise-9", "Premiovy-merchandise-11"], 1):
    IMAGES[f"merch-{i}"] = (f"{src}.webp", [600, 1200], None)
for s, src in {"skoda": "skoda", "gls": "GLSpdf", "raynet": "RAYNET", "arf": "ARF", "brunch": "SALES-BRUNCH"}.items():
    for n in (1, 2, 3):
        IMAGES[f"car-{s}-{n}"] = (f"{src}-{n}-1.webp", [480, 800], None)
for f in sorted((SRC / "asd").glob("asd-*.jpg")):
    IMAGES[f.stem] = (f"asd/{f.name}", [640, 1200, 2000], None)
OFFICE = {"of-atrium": "ct-NR7_12.jpg", "of-atrium2": "ct-Namesti_Republiky_7_Chapman_Taylor_Architects_10.jpg",
          "of-hall": "ct-Namesti_Republiky_7_Chapman_Taylor_Architects_30.jpg", "of-cafe": "ct-Namesti_Republiky_7_Chapman_Taylor_Architects_40.jpg",
          "of-kitchen": "ct-NR7_5.jpg", "of-meet": "ct-NR7_6.jpg"}
for k, f in OFFICE.items():
    IMAGES[k] = (f"office/{f}", [640, 1200, 1800], None)
MAGS = {"genz": "genz-str", "kvt": "kvt-str", "shr": "shr-str", "ci": "str", "k26": "forbes-str"}

# vizuální výplň hlavní plochy u disciplín (obsahová data jsou v content.py)
SERVICE_MEDIA = {
    "editorials": {"type": "covers"},
    "campaigns": {"type": "triptych", "keys": ["aero-5", "aero-1", "aero-2"]},
    "strategies": {"type": "quote"},
    "events": {"type": "image", "key": "haso-arch"},
    "media": {"type": "carousels", "keys": ["car-skoda-1", "car-gls-1", "car-raynet-1", "car-arf-1"]},
    "experiences": {"type": "image", "key": "merch-2"},
}
SERVICE_IMG = {"editorials": "r-covers-p", "campaigns": "aero-1", "strategies": "akom", "events": "konf", "media": "r-cars-p", "experiences": "merch-6"}
SERVICE_COLLAGE = {
    "editorials": ["cover-kvt", "v-asd", "cover-k26"],
    "campaigns": ["aero-1", "aero-5", "aero-2"],
    "strategies": ["valerie-brand", "j-manazer", "merch-7"],
    "events": ["haso-run", "haso-arch", "aero-6"],
    "media": ["car-skoda-1", "j-compas", "car-raynet-1"],
    "experiences": ["merch-6", "merch-2", "haso-medal"],
}


UPLOAD = re.compile(r"^img/uploads/[\w./-]+\.(webp|jpe?g|png)$")
SHARED = {"supplements": ("pages",), "work": ("img", "gallery", "card", "sets"), "ventures": ("img", "card", "peek", "gallery", "logo", "logo_img", "tile", "url", "video"),
          "services": ("img", "work")}


def load_data():
    """_data/*.json -> COMMON, CZ, EN; fotky z administrace -> IMAGES; EN se páruje s CZ přes slug"""
    rd = lambda n: json.loads((ROOT / "_data" / f"{n}.json").read_text())
    common, cz, en = rd("spolecne"), rd("cs"), rd("en")

    def walk(o):
        if isinstance(o, dict):
            return {k: walk(v) for k, v in o.items()}
        if isinstance(o, list):
            return [walk(v) for v in o]
        if isinstance(o, str) and UPLOAD.match(o):
            if not (ROOT / o).exists():
                return ""
            key = "u-" + re.sub(r"[^a-z0-9-]+", "-", o[len("img/uploads/"):].rsplit(".", 1)[0].lower()).strip("-")
            IMAGES[key] = (str(ROOT / o), [640, 1200, 1800], None)
            return key
        return o
    cz, en = walk(cz), walk(en)
    for s in cz.get("supplements") or []:  # stránky příloh: větší šířky kvůli čtení
        for k in s.get("pages") or []:
            if k in IMAGES:
                IMAGES[k] = (IMAGES[k][0], [480, 1000, 1400], None)

    def fix(items):
        out = []
        for it in items:
            if it.get("skryt"):
                continue
            g = it.get("gallery") or []
            g = [k for k in g if k]
            if "sets" in it:  # karusely: staré [klíč, název] i nové {name, imgs}
                ss = []
                for st in it.get("sets") or []:
                    if isinstance(st, list) and len(st) == 2:
                        st = {"name": st[1], "imgs": [f"car-{st[0]}-{n}" for n in (1, 2, 3)]}
                    if not isinstance(st, dict) or st.get("skryt"):
                        continue
                    imgs = [k for k in (st.get("imgs") or []) if k and k in IMAGES]
                    if imgs:
                        ss.append({"name": st.get("name") or "", "imgs": imgs})
                it["sets"] = ss
            if "gallery" in it:
                it["gallery"] = g
                al = list(it.get("alts") or [])
                it["alts"] = (al + [""] * len(g))[:len(g)]
            out.append(it)
        return out
    for key in ("work", "ventures", "supplements"):
        cz[key] = fix(cz.get(key) or [])
    if en:
        for key, shared in SHARED.items():
            by = {x.get("slug"): x for x in en.get(key) or []}
            merged = []
            for c in cz[key]:
                e = by.get(c["slug"])
                if not e:
                    merged.append(c); continue
                m = {**c, **{k: v for k, v in e.items() if k not in shared and k != "skryt"}}
                if "gallery" in c:
                    al = e.get("alts") or []  # popisky fotek EN podle pořadí, chybějící z CZ
                    m["alts"] = [(al[i] if i < len(al) and al[i] else c["alts"][i]) for i in range(len(c["gallery"]))]
                merged.append(m)
            en[key] = merged
        en["about"]["office_imgs"] = cz["about"].get("office_imgs", en["about"].get("office_imgs"))
        en["home"]["phil_img"] = cz["home"].get("phil_img", "")
        en["services_page"]["img"] = cz["services_page"].get("img", "")
    return common, cz, en


def build_partners():
    """černé siluety log partnerů (tools/logo_mono.py) -> dist/img/p/, s opticky vyrovnanou velikostí.
    Seznam, názvy, kategorie a pořadí jsou v _data/partneri.json (administrace); nové logo z administrace
    (img/uploads/…) se převede na siluetu stejným postupem jako ostatní."""
    idx = json.loads((A / "partners" / "index.json").read_text())
    lst = json.loads((ROOT / "_data" / "partneri.json").read_text())
    (DIST / "img" / "p").mkdir(parents=True, exist_ok=True)
    out = {}
    for x in lst:
        if x.get("skryt") or not x.get("name"):
            continue
        slug, logo = x["slug"], x.get("logo") or ""
        if logo and UPLOAD.match(logo) and (ROOT / logo).exists():
            raw = (ROOT / logo).read_bytes()
            c = CACHE / "partners" / f"{h(raw)}-v2.png"; cj = c.with_suffix(".json")
            if not c.exists() or not cj.exists():
                import sys; sys.path.insert(0, str(ROOT / "tools"))
                import logo_mono
                c.parent.mkdir(parents=True, exist_ok=True)
                logo_mono.OUT = c.parent
                try:
                    meta = logo_mono.process(ROOT / logo, c.stem)
                except Exception as e:  # prázdné/nečitelné logo nesmí shodit celý web
                    print("logo přeskočeno:", x.get("name"), e)
                    continue
                cj.write_text(json.dumps(meta))
            m = json.loads(cj.read_text())
            f = c
        else:
            m = idx.get(slug)
            f = A / "partners" / f"{slug}.png"
            if not m or not f.exists():
                continue
        dst = DIST / "img" / "p" / f"{slug}.png"
        shutil.copy(f, dst)
        r = m["w"] / m["h"]
        area = 19.5 * min(1.6, max(.75, (.3 / max(m["ink"], .05)) ** .3))  # hustá loga menší, řídká větší
        w = min(12.0, (area * r) ** .5)
        hh = w / r
        if hh > 5.4:
            hh = 5.4; w = hh * r
        if r < 2.2 and hh < 5.2:   # odznaky a znaky (kulaté/čtvercové) – jinak vychází drobné
            hh = 5.2; w = hh * r
        out.setdefault(x["cat"], []).append({"slug": slug, "name": x["name"], "w": m["w"], "h": m["h"], "cw": round(w, 2), "v": h(f.read_bytes())})
    return out


def h(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()[:8]


def build_images():
    out = {}
    for name, (src, widths, crop) in IMAGES.items():
        p = SRC / src
        if not p.exists():
            continue
        raw = p.read_bytes()
        key = h(raw + repr((widths, crop)).encode())
        im = Image.open(p)
        im = im.convert("RGBA") if im.mode in ("RGBA", "LA", "P") else im.convert("RGB")
        if crop:
            im = im.crop(crop)
        W, H = im.size
        ws = [w for w in widths if w <= W] or [W]
        for w in ws:
            c = CACHE / "img" / f"{name}-{w}.{key}.webp"
            if not c.exists():
                c.parent.mkdir(parents=True, exist_ok=True)
                (im if w == W else im.resize((w, round(H * w / W)), Image.LANCZOS)).save(c, "WEBP", quality=80, method=6)
            shutil.copy(c, DIST / "img" / f"{name}-{w}.webp")
        out[name] = {"w": ws, "W": ws[-1], "H": round(H * ws[-1] / W), "v": key}
    pv = []
    for k, pref in MAGS.items():
        for i in range(1, 17):
            p = A / "pages" / f"{pref}-{i:02d}.webp"
            raw = p.read_bytes(); pv.append(h(raw))
            c = CACHE / "pages" / f"{k}-{i:02d}.{h(raw)}.webp"
            if not c.exists():
                c.parent.mkdir(parents=True, exist_ok=True)
                im = Image.open(p).convert("RGB"); im.thumbnail((1000, 1400), Image.LANCZOS); im.save(c, "WEBP", quality=76, method=6)
            d = DIST / "img" / "pages" / f"{k}-{i:02d}.webp"; d.parent.mkdir(parents=True, exist_ok=True); shutil.copy(c, d)
    return out, h("".join(pv).encode())


def venture_svg(path: Path) -> str:
    s = path.read_text()
    body = s[s.index("<g"):s.rindex("</svg>")].replace('fill="#000000"', 'fill="currentColor"')
    vb = [float(x) for x in re.search(r'viewBox="([^"]+)"', s).group(1).split()]
    pbm = path.with_suffix(".pbm")
    if pbm.exists():
        bb = Image.open(pbm).convert("L").point(lambda v: 255 - v).getbbox()
        if bb:
            vb = [bb[0] - 4, bb[1] - 4, bb[2] - bb[0] + 8, bb[3] - bb[1] + 8]
    return f'<svg viewBox="{" ".join(f"{n:g}" for n in vb)}" aria-hidden="true">{body}</svg>'


def venture_logo_upload(key: str, slug: str) -> str:
    """logo nového projektu Built by z administrace -> silueta (logo_mono) jako CSS maska v barvě textu"""
    src = IMAGES.get(key, (None,))[0] if key else None
    if not src or not Path(src).exists():
        return ""
    raw = Path(src).read_bytes()
    c = CACHE / "vlogo" / f"{h(raw)}.png"; cj = c.with_suffix(".json")
    if not c.exists() or not cj.exists():
        import sys; sys.path.insert(0, str(ROOT / "tools"))
        import logo_mono
        c.parent.mkdir(parents=True, exist_ok=True)
        logo_mono.OUT = c.parent
        try:
            cj.write_text(json.dumps(logo_mono.process(Path(src), c.stem)))
        except Exception as e:
            print("logo projektu přeskočeno:", slug, e)
            return ""
    m = json.loads(cj.read_text())
    d = DIST / "img" / "v"; d.mkdir(parents=True, exist_ok=True)
    shutil.copy(c, d / f"{slug}.png")
    u = f"{BASE}img/v/{slug}.png?v={h(c.read_bytes())}"
    return (f'<i class="vmask" aria-hidden="true" style="aspect-ratio:{m["w"]}/{m["h"]};'
            f'-webkit-mask-image:url({u});mask-image:url({u})"></i>')


def acc(text: str) -> Markup:
    """*x* -> <em>x</em> (jemné zvýraznění barvou), jinak čistý text"""
    t = str(text)
    parts = re.split(r"\*(.+?)\*", t)
    return Markup("".join(str(escape(p)) if i % 2 == 0 else f"<em>{escape(p)}</em>" for i, p in enumerate(parts)))


def lead_split(text: str):
    """dlouhý úvod -> (první věta, zbytek); krátký nechá celý"""
    t = str(text or "").strip()
    if len(t) < 220:
        return [t, ""]
    m = re.search(r"(?<=.{40}[.!?])\s+(?=[A-ZÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ„\"])", t)
    return [t[:m.start()], t[m.end():]] if m else [t, ""]


# krátká slova, která podle české typografie nesmí zůstat na konci řádku (předložky, spojky)
_NB = ("k|s|v|z|o|u|a|i|do|na|po|za|ze|ke|ve|se|od|ob|pro|při|pod|nad|před|přes|bez|mezi|kolem|podle|"
       "ale|že|či|ani|aby|než|nebo|neboť|jak|kde|když|tak|jen|také|což|který|která|které")
_NB_RE = re.compile(r"(?:(?<=^)|(?<=[\s(„\"'–—]))(" + _NB + r") (?=\S)", re.I)


def nbsp(html: str) -> str:
    """nezlomitelná mezera za krátkými předložkami a spojkami (jen text mimo tagy, mimo script/style)"""
    parts = re.split(r"(<script\b.*?</script>|<style\b.*?</style>)", html, flags=re.S | re.I)
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r"(?<=>)([^<]+)", lambda m: _NB_RE.sub(lambda k: k.group(1) + "\u00a0", _NB_RE.sub(lambda k: k.group(1) + "\u00a0", m.group(1))), parts[i])
    return "".join(parts)


# ---------------------------------------------------------------- právní texty (VOP, GDPR, cookies) – jednoduchý markdown z administrace
def _slugify(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60] or "oddil"


def legal_md(text: str, link_pre: str):
    """## nadpis, ### podnadpis, 5.1 číslovaný odstavec, - odrážka / - a) písmeno, | tabulka |, **tučně**, [odkaz](/gdpr/)"""
    def inline(s: str) -> str:
        s = str(escape(s.strip()))
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
        def lnk(mm):
            url = mm.group(2)
            if url.startswith("/") and not url.startswith("//"):
                return f'<a href="{BASE}{link_pre}{url[1:]}">{mm.group(1)}</a>'
            return f'<a href="{url}" target="_blank" rel="noopener">{mm.group(1)}</a>'
        return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lnk, s)
    out, toc, ids = [], [], set()
    lines = (text or "").replace("\r\n", "\n").split("\n")
    i, n = 0, len(lines)
    while i < n:
        l = lines[i].rstrip()
        if not l.strip():
            i += 1; continue
        if l.startswith("## "):
            t = l[3:].strip(); hid = _slugify(t)
            while hid in ids: hid += "-2"
            ids.add(hid); toc.append((hid, re.sub(r"\*\*", "", t)))
            out.append(f'<h2 id="{hid}">{inline(t)}</h2>'); i += 1; continue
        if l.startswith("### "):
            out.append(f"<h3>{inline(l[4:])}</h3>"); i += 1; continue
        if l.lstrip().startswith("|"):
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                cells = [x.strip() for x in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", x) for x in cells if x):
                    rows.append(cells)
                i += 1
            if rows:
                head, body = rows[0], rows[1:]
                out.append('<div class="tbl"><table><thead><tr>' + "".join(f"<th>{inline(x)}</th>" for x in head) + "</tr></thead><tbody>"
                           + "".join("<tr>" + "".join(f"<td>{inline(x)}</td>" for x in r) + "</tr>" for r in body) + "</tbody></table></div>")
            continue
        if re.match(r"^\s*[-•]\s+", l):
            items = []
            while i < n:
                cur = lines[i].rstrip()
                if not cur.strip():
                    j = i
                    while j < n and not lines[j].strip(): j += 1
                    if j < n and re.match(r"^\s*[-•]\s+", lines[j]): i = j; continue
                    break
                mm = re.match(r"^\s*[-•]\s+(.*)$", cur)
                if not mm: break
                body = mm.group(1); i += 1
                while i < n and lines[i].strip() and not re.match(r"^\s*([-•]\s|\||#)", lines[i]):
                    body += " " + lines[i].strip(); i += 1
                a = re.match(r"^([a-z]{1,2}\))\s+(.*)$", body)
                items.append(f'<li class="alpha"><span class="cl-n">{a.group(1)}</span><span>{inline(a.group(2))}</span></li>' if a else f"<li>{inline(body)}</li>")
            out.append('<ul role="list">' + "".join(items) + "</ul>"); continue
        para = [l.strip()]; i += 1
        while i < n and lines[i].strip() and not re.match(r"^\s*([-•]\s|\||#)", lines[i]) and not re.match(r"^\d+\.\d+\.?\s", lines[i].strip()):
            para.append(lines[i].strip()); i += 1
        p = " ".join(para)
        cl = re.match(r"^(\d+\.\d+\.?)\s+(.*)$", p)
        out.append(f'<p class="cl"><span class="cl-n">{cl.group(1).rstrip(".")}</span><span>{inline(cl.group(2))}</span></p>' if cl else f"<p>{inline(p)}</p>")
    return Markup("\n".join(out)), toc


def main():
    COMMON, CZ, EN = load_data()
    if DIST.exists():
        shutil.rmtree(DIST)
    (DIST / "img").mkdir(parents=True)
    (DIST / "media").mkdir()
    poster = SRC / "aero-poster.jpg"
    if not poster.exists():
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", "0.6", "-i", str(SRC / "aero.mp4"), "-frames:v", "1", "-q:v", "3", str(poster)], check=True)
    IMG, pages_v = build_images()
    vid = (SRC / "aero.mp4").read_bytes(); shutil.copy(SRC / "aero.mp4", DIST / "media" / "aero.mp4")
    VIDEO = {"w": 696, "h": 900, "v": h(vid)}
    LOGOS = {}
    for k in COMMON["clients"]:
        p = A / "logos" / f"{k}.png"; shutil.copy(p, DIST / "img" / f"logo-{k}.png")
        im = Image.open(p); LOGOS[k] = {"w": im.width, "h": im.height, "v": h(p.read_bytes())}
    LOGO = (A / "bmm-logo.svg").read_text()
    PARTNERS = build_partners()
    VLOGO = {k: venture_svg(A / f"{k}.svg") for k in ("asd", "dtp", "gryfix", "haso")}
    # nové projekty z administrace: nahrané logo (silueta) nebo název písmem
    for L in (CZ, EN or {}):
        for v in L.get("ventures", []):
            if v.get("logo") in VLOGO:
                continue
            key = "x-" + v["slug"]
            if key not in VLOGO:
                VLOGO[key] = venture_logo_upload(v.get("logo_img") or "", v["slug"]) or f'<span class="vname">{escape(v.get("name") or "")}</span>'
            v["logo"] = key
    # přílohy: obálka + adresy stránek pro čtečku (nahrané z administrace, nebo vestavěné assets/pages)
    SUPP_KEYS = set()
    for L in (CZ, EN or {}):
        out = []
        for s in L.get("supplements") or []:
            ks = [k for k in (s.get("pages") or []) if k in IMG]
            if ks:
                SUPP_KEYS.update(ks)
                urls = [f"{BASE}img/{k}-{IMG[k]['w'][-1]}.webp?v={IMG[k]['v']}" for k in ks]
                cover = ks[0]
            elif s.get("slug") in MAGS:
                urls = [f"{BASE}img/pages/{s['slug']}-{i:02d}.webp?v={pages_v}" for i in range(1, 17)]
                cover = "cover-" + s["slug"]
            else:
                continue
            out.append({**s, "cover": cover, "urls": urls})
        L["supplements"] = out
    files = {}
    for f in ("style.css", "app.js", "uvod.css", "uvod.js"):
        b = (ROOT / f).read_bytes(); (DIST / f).write_bytes(b); files[f] = h(b)
    for f in ("favicon.svg", "og.jpg"):
        if (A / f).exists():
            shutil.copy(A / f, DIST / (f if f.endswith("svg") else "img/" + f)); files[f] = h((A / f).read_bytes())

    env = Environment(loader=FileSystemLoader(str(ROOT / "templates")), autoescape=True, trim_blocks=True, lstrip_blocks=True, extensions=["jinja2.ext.do"])
    env.filters["acc"] = acc
    env.filters["lead_split"] = lead_split
    env.filters["ytid"] = lambda u: (re.search(r"(?:youtu\.be/|v=|embed/|shorts/)([\w-]{11})", u or "") or re.match(r"^([\w-]{11})$", (u or "").strip()) or [None, ""])[1]
    c = COMMON
    langs = [(CZ, "")] + ([(EN, "en/")] if EN else [])
    count = 0
    NAVRH = SITE.get("navrh", True)
    sitemap = []
    for t, pre in langs:
        def page(tpl, path, **kw):
            nonlocal count
            out = DIST / pre / path / "index.html"
            out.parent.mkdir(parents=True, exist_ok=True)
            alt_pre = "en/" if pre == "" else ""
            ctx = dict(t=t, ui=t["ui"], c=c, base=BASE, pre=pre, path=path, site_url=SITE_URL, IMG=IMG, VIDEO=VIDEO,
                       LOGOS=LOGOS, LOGO=LOGO, VLOGO=VLOGO, V=files, pages_v=pages_v, has_en=bool(EN),
                       alt_url=f"{BASE}{alt_pre}{path + '/' if path else ''}", SERVICE_MEDIA=SERVICE_MEDIA, SERVICE_COLLAGE=SERVICE_COLLAGE, SERVICE_IMG=SERVICE_IMG, PARTNERS=PARTNERS,
                       navrh=NAVRH, NAV=dict(t["ui"]["nav"]), svc_img=lambda s: s.get("img") if s.get("img") in IMG else SERVICE_IMG[s["slug"]])
            ctx.update(kw)
            html = env.get_template(tpl).render(**ctx)
            if t["lang"] == "cs":
                html = nbsp(html)
            out.write_text(html); count += 1
            if not path.startswith("uvod-"):
                sitemap.append(f"{SITE_URL}{pre}{path + '/' if path else ''}")
        page("home.html", "")
        if pre == "":
            # alternativní úvody „leave a mark“ k výběru (jen CZ, přepínač dole na stránce)
            for k in ("a", "b", "c"):
                page("home.html", f"uvod-{k}", hero=k, alt_url=f"{BASE}en/")
        if os.environ.get("JEN_HOME"):
            continue
        page("services.html", "sluzby")
        S = t["services"]
        for i, s in enumerate(S):
            page("service.html", f"sluzby/{s['slug']}", s=s, idx=i, nxt=S[(i + 1) % len(S)])
        page("work.html", "prace")
        W = t["work"]
        for i, w in enumerate(W):
            page("case.html", f"prace/{w['slug']}", w=w, nxt=W[(i + 1) % len(W)])
        page("built.html", "built-by")
        VV = t["ventures"]
        for i, v in enumerate(VV):
            page("venture.html", f"built-by/{v['slug']}", v=v, nxt=VV[(i + 1) % len(VV)])
        page("supplements.html", "prilohy")
        page("journal.html", "journal")
        page("partners.html", "spolupracujeme")
        page("about.html", "o-nas")
        page("contact.html", "kontakt")
        # právní stránky: anglická verze bez vlastního textu ukáže český (VOP jsou závazné česky)
        cz_docs = {d["slug"]: d for d in CZ.get("legal", {}).get("docs", [])}
        for d in t.get("legal", {}).get("docs", []):
            body, body_lang = d.get("body") or "", None
            if not body.strip() and pre:
                body, body_lang = cz_docs.get(d["slug"], {}).get("body", ""), "cs"
            html_, toc = legal_md(body, pre)
            page("legal.html", d["slug"], doc={**d, "html": html_, "toc": toc if len(toc) >= 3 else [], "body_lang": body_lang})
        if pre == "":
            # stará adresa zásad cookies z WordPressu
            old = DIST / "zasady-pouzivani-souboru-cookies" / "index.html"; old.parent.mkdir(parents=True, exist_ok=True)
            old.write_text(f'<!doctype html><meta charset="utf-8"><link rel="canonical" href="{SITE_URL}cookies/"><meta http-equiv="refresh" content="0;url={BASE}cookies/"><title>Cookies | Bite Marks Media</title>')
    # administrace (cache busting jako na webu) + knihovna fotek pro výběr + verze pro hlídání zveřejnění
    adm = ROOT / "admin"
    if adm.exists():
        shutil.copytree(adm, DIST / "admin")
        (DIST / "admin" / "logo.svg").write_text(LOGO.replace('fill="currentColor"', 'fill="#6B0F1A"'))
        ix = DIST / "admin" / "index.html"
        ix.write_text(ix.read_text().replace("__V_ACSS__", h((adm / "admin.css").read_bytes())).replace("__V_AJS__", h((adm / "admin.js").read_bytes())))
        lib = [{"k": k, "src": f"img/{k}-{v['w'][0]}.webp?v={v['v']}"} for k, v in IMG.items()
               if not k.startswith(("aero-poster", "p-", "cover-", "u-")) and k not in ("asd-web",)]
        lib = [{"k": k, "src": f"img/{k}-{v['w'][0]}.webp?v={v['v']}"} for k, v in IMG.items() if k.startswith("u-") and k not in SUPP_KEYS] + lib
        (DIST / "admin" / "images.json").write_text(json.dumps(lib, ensure_ascii=False))
    up = ROOT / "img" / "uploads"
    if up.exists():
        shutil.copytree(up, DIST / "img" / "uploads")
    (DIST / "version.json").write_text(json.dumps({"sha": os.environ.get("GITHUB_SHA", "local")}))
    if NAVRH:
        (DIST / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    else:
        (DIST / "robots.txt").write_text(f"User-agent: *\nAllow: /\nDisallow: /admin/\n\nSitemap: {SITE_URL}sitemap.xml\n")
        (DIST / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"<url><loc>{u}</loc></url>\n" for u in sitemap) + "</urlset>\n")
    (DIST / ".nojekyll").write_text("")
    (DIST / "404.html").write_text(f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url={BASE}"><title>Bite Marks Media</title>')
    size = sum(p.stat().st_size for p in DIST.rglob("*") if p.is_file())
    print(f"hotovo: {count} stránek, {size/1e6:.1f} MB")


if __name__ == "__main__":
    main()
