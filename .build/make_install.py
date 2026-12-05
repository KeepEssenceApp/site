"""Build the two install pages from install.json, the one list of the ways to install and use Keep Essence.

Run from the site root:
    python3 .build/make_install.py             writes install/index.html (English) and zh/install/index.html
    python3 .build/make_install.py --check     fails when a page was edited by hand, when install.json breaks one of its rules,
                                               or when an entry point (header, footer, llms.txt, sitemap.xml) does not lead to the pages
    python3 .build/make_install.py --online    also fetches every public link: the pages must answer, and the extension's download
                                               must be a real ZIP of the size, hash and manifest version install.json says;
                                               after a deploy, the shortcut files and ios/latest.json must come back as the
                                               recorded bytes with the headers _headers gives them

Nothing else in the site or in the web app keeps its own copy of an entry. The web app's "Getting started" page links here.
The styles come from the landing page (zh/index.html), the design tokens block included, so the pages cannot drift from it:
when the landing page's CSS changes, --check says the install pages are out of date and this script rewrites them.
Needs only Python 3."""
import ast
import hashlib
import html
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import zipfile
from typing import NoReturn

ROOT = os.getcwd()
DATA = "install.json"
PAGES = {"zh": "zh/install/index.html", "en": "install/index.html"}
LANDING = {"zh": "zh/index.html", "en": "index.html"}
URL = {"zh": "https://www.keepessence.app/zh/install/", "en": "https://www.keepessence.app/install/"}
PATH = {"zh": "/zh/install/", "en": "/install/"}
HOME = {"zh": "/zh/", "en": "/"}
JOIN = {"zh": "/zh/#join", "en": "/#join"}
# the words of the two entry points and of the footer; the landing pages must carry the same ones (checked)
NAV = {"zh": "安装", "en": "Install"}
JOIN_LABEL = {"zh": "申请内测", "en": "Join the beta"}
NAV_ARIA = {"zh": "站点导航", "en": "Site"}
OTHER_LANG = {"zh": ('/install/', 'en', 'EN', 'en'), "en": ('/zh/install/', 'zh-Hans', '中文', 'zh-Hans')}
STATUS_JOIN = {"zh": "；", "en": "; "}

# links a public entry may carry: pages of this site, anchors on the page, the app, and the extension's GitHub releases
LINK_OK = [
    re.compile(r"^#[a-z][a-z0-9-]*$"),
    re.compile(r"^/(?:zh/)?(?:#join)?$"),
    re.compile(r"^https://keepessence\.app/?$"),
    # the signed iPhone shortcut files this site serves itself (ios/), percent-encoded
    re.compile(r"^/ios/[A-Za-z0-9%.-]+\.shortcut$"),
    re.compile(r"^https://github\.com/KeepEssenceApp/extension/releases/(?:tag|download)/v[0-9]+\.[0-9]+\.[0-9]+(?:/keepessence-extension\.zip)?$"),
]
# What a phone asks to learn which shortcut revision is current (made by this script from install.json, served).
LATEST = "ios/latest.json"
# The response headers Cloudflare adds to static files (the file _headers; read at deploy, not served). A shortcut answered
# as text is shown on an iPhone as a page of characters; the app's install page, on another origin, may read LATEST.
HEADERS = "_headers"
APP_ORIGIN = "https://keepessence.app"
HEADER_RULES = {
    "/ios/*.shortcut": ("content-type", "application/octet-stream"),
    "/" + LATEST: ("access-control-allow-origin", APP_ORIGIN),
}
DATE = re.compile(r"\d{4}\s*[-/.年]\s*\d{1,2}\s*[-/.月]|\d{1,2}\s*月\s*\d{1,2}\s*日|20\d\d\b|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? \d{1,2}\b", re.I)
LINK_MD = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
# The sentences about Chrome that were approved, one per language. "Google Chrome" and "Edge"/"Brave" are named only in the
# browser extension's entry, and Chrome only inside this sentence (saving from Chrome has not been verified).
CHROME_OK = {
    "zh": "能在 Google Chrome 安装并打开设置；在 Chrome 上存入尚未验证。",
    "en": "It installs and opens its settings in Google Chrome; saving from Chrome has not been verified yet.",
}
BROWSER = re.compile(r"Google|Edge|Brave|Microsoft|谷歌|微软")
# Sharing to the app installed on Android. What a phone has shown (one Galaxy S23, one PNG image, each way once): KeepEssence
# appears in the system share menu. Shared from a web page in Chrome, the page said it was saved, but the item reopened afterwards
# held only a link and the image could not be opened from it. Shared from Samsung Gallery, and copied in Chrome (Copy image) then
# saved with "Save from clipboard" in the installed app, the image was saved and opened again after a reload. Other photo apps,
# other browsers, other image formats and other phones have not been tried. So the Android entry may say these things, naming the
# phone and the app. No entry says that picking KeepEssence in the share menu saves whatever is shared, or names "every app".
SHARE_PROMISE = re.compile(r"选它就能存入|任意应用|每个应用|pick it to save|every app|any app", re.I)
SHARE_PROMISE_WHY = ("the phone records are one phone and two ways that saved an image; none shows that picking KeepEssence in "
                     "the share menu saves whatever is shared, or that it works from every app")
# The other side of the same evidence. The entry describes the share from a Chrome page by the item that was reopened after it: a
# link, with no image to open. It does not go further and say that the image was not saved, that it was lost, or that only one
# item was saved. The earlier sentence, that whether the image was also saved as a separate item is still being checked, is out of
# date: that check is finished. None of these is in install.json or on the two pages. When the sentence about this share is
# rewritten to say something else, change this rule in the same commit as the sentence.
SHARE_OUTCOME = re.compile(r"没有存进来|没存进来|图片丢了|只存了一条|另外存成一条|was not saved|image was lost|only one item|as a separate item", re.I)
SHARE_OUTCOME_WHY = ("the entry says what the item reopened after that share held (a link, no image to open), not how the whole "
                     "share ended, and the check of it is no longer open")


def die(problems) -> NoReturn:
    print("\n".join(f"- {p}" for p in problems))
    print(f"\n{len(problems)} problem(s)")
    sys.exit(1)


def read(path):
    return open(path, encoding="utf-8").read()


def must(pattern, text, flags=0):
    """re.search that stops with a message when the landing page no longer has the piece the install pages take from it."""
    m = re.search(pattern, text, flags)
    if not m:
        die([f"the landing page has no match for {pattern!r}: make_install.py takes that piece from it"])
    return m


# ---------------------------------------------------------------- the data and its rules
def forbidden_words():
    """The words the glossary does not use: the same list .build/check.py holds (read from it, not copied)."""
    tree = ast.parse(read(".build/check.py"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "NOT_USED_ZH" for t in node.targets):
            return ast.literal_eval(node.value)
    return []


def load():
    return json.loads(read(DATA))


def texts_of(data, only_public=True):
    """Every (where, lang, string) of the public data."""
    out = []
    for k, v in data["page"].items():
        for lg, s in v.items():
            out.append((f"page.{k}", lg, s))
    for g in data["groups"]:
        for lg, s in g["title"].items():
            out.append((f"group {g['id']}", lg, s))
        for it in g["items"]:
            if only_public and it.get("public", True) is False:
                continue
            for field in ("name", "platform"):
                for lg, s in it[field].items():
                    out.append((f"{it['id']}.{field}", lg, s))
            for i, p in enumerate(it["parts"]):
                for lg, s in p["text"].items():
                    out.append((f"{it['id']}.parts[{i}]", lg, s))
    return out


def validate(data):
    bad = []
    if data.get("format") != 1:
        bad.append("format must be 1")
    words = data["words"]
    ids = []
    for g in data["groups"]:
        for it in g["items"]:
            ids.append(it["id"])
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        bad.append(f"id {dup} is used twice")
    for it in (i for g in data["groups"] for i in g["items"]):
        w = it["id"]
        if not re.fullmatch(r"[a-z][a-z0-9-]*", w):
            bad.append(f"{w}: the id must be lower-case letters, digits and hyphens")
        if "public" in it and not isinstance(it["public"], bool):
            bad.append(f"{w}: public must be true or false")
        for field in ("name", "platform"):
            for lg in ("zh", "en"):
                if not (it.get(field) or {}).get(lg, "").strip():
                    bad.append(f"{w}: {field}.{lg} is empty")
        if it.get("scope") is not None and it["scope"] not in words["scope"]:
            bad.append(f"{w}: scope {it['scope']!r} is not one of {sorted(words['scope'])}")
        if not it.get("status"):
            bad.append(f"{w}: no status")
        for s in it.get("status", []):
            if s not in words["status"]:
                bad.append(f"{w}: status {s!r} is not one of {sorted(words['status'])} (a status is a key, never a sentence)")
        labels = [p.get("label") for p in it["parts"]]
        if "limit_no_workaround" in it.get("status", []) and ("known" not in labels or "workaround" in labels):
            bad.append(f"{w}: status limit_no_workaround needs a part labelled known and none labelled workaround (with a workaround the status is limit)")
        for i, p in enumerate(it["parts"]):
            if p.get("label") is not None and p["label"] not in words["part"]:
                bad.append(f"{w}.parts[{i}]: label {p['label']!r} is not one of {sorted(words['part'])}")
            for lg in ("zh", "en"):
                if not p["text"].get(lg, "").strip():
                    bad.append(f"{w}.parts[{i}]: text.{lg} is empty")
        if "artifact" in it:
            a = it["artifact"]
            if not a["href"].endswith("/" + a["file"]) or f"/download/{a['checked_release']}/" not in a["href"]:
                bad.append(f"{w}: artifact.href must be the pinned download of {a['file']} in {a['checked_release']} (not releases/latest)")
            if a["release"] != f"https://github.com/KeepEssenceApp/extension/releases/tag/{a['checked_release']}":
                bad.append(f"{w}: artifact.release is not the release page of {a['checked_release']}")
            hrefs = [h for p in it["parts"] for lg in ("zh", "en") for _t, h in LINK_MD.findall(p["text"][lg])]
            if a["href"] not in hrefs or a["release"] not in hrefs:
                bad.append(f"{w}: the entry's text does not link both the release page and the download of artifact")
            for lg in ("zh", "en"):
                joined = " ".join(p["text"][lg] for p in it["parts"])
                if a["checked_release"] not in joined or a["manifest_version"] not in joined:
                    bad.append(f"{w}: the {lg} text must name the checked release ({a['checked_release']}) and the version the package shows ({a['manifest_version']})")
        if "shortcut" in it:
            sc = it["shortcut"]
            hrefs = [h for p in it["parts"] for lg in ("zh", "en") for _t, h in LINK_MD.findall(p["text"][lg])]
            for f in sc["files"]:
                if f["href"] != "/" + urllib.parse.quote(f["path"]):
                    bad.append(f"{w}: {f['href']} is not the address of {f['path']}")
                if hrefs.count(f["href"]) != 2:
                    bad.append(f"{w}: each language must link {f['path']} once")
                if not os.path.exists(f["path"]):
                    bad.append(f"{w}: {f['path']} is not in the site")
                    continue
                body = open(f["path"], "rb").read()
                if not body.startswith(b"AEA1"):
                    bad.append(f"{w}: {f['path']} is not a signed shortcut (it does not start with AEA1)")
                if len(body) != f["bytes"] or hashlib.sha256(body).hexdigest() != f["sha256"]:
                    bad.append(f"{w}: {f['path']} is not the file install.json records ({f['bytes']} bytes, sha256 {f['sha256'][:12]}…)")
            for lg in ("zh", "en"):
                joined = " ".join(p["text"][lg] for p in it["parts"])
                if joined.count(sc["revision"]) < 3:
                    bad.append(f"{w}: the {lg} text must name the revision ({sc['revision']}) on both links and in the update part")
            if "update" not in labels:
                bad.append(f"{w}: a shortcut that can be downloaded says how it is updated (a part labelled update)")
    forb = forbidden_words()
    for where, lg, s in texts_of(data):
        if DATE.search(s):
            bad.append(f"{where}.{lg}: has a date (no entry carries one): {s[:60]}")
        m = SHARE_PROMISE.search(s)
        if m:
            bad.append(f"{where}.{lg}: says {m.group(0)!r}: {SHARE_PROMISE_WHY}")
        if lg == "zh":
            for pat in forb:
                m = re.search(pat, s)
                if m:
                    bad.append(f"{where}.zh: uses {m.group(0)!r}, a word the glossary does not use")
        for _t, href in LINK_MD.findall(s):
            if not any(r.match(href) for r in LINK_OK):
                bad.append(f"{where}.{lg}: the link {href} is not one a public entry may carry")
            if href.startswith("#") and href[1:] not in ids:
                bad.append(f"{where}.{lg}: the anchor {href} has no entry")
        if re.search(r"https?://(?!keepessence\.app|github\.com/KeepEssenceApp/extension/releases/)[^\s)\]]+", s):
            bad.append(f"{where}.{lg}: a bare link outside the allowed ones")
    # how that one share ended: nowhere in the file, the entries that are not public and the word table included
    for n, line in enumerate(read(DATA).split("\n"), 1):
        for m in SHARE_OUTCOME.finditer(line):
            bad.append(f"{DATA} line {n}: says {m.group(0)!r}: {SHARE_OUTCOME_WHY}")
    # Chrome, Edge, Brave: said once, in the extension's entry, and Chrome only in the approved sentence
    for g in data["groups"]:
        for it in g["items"]:
            if it.get("public", True) is False:
                continue
            for i, p in enumerate(it["parts"]):
                for lg in ("zh", "en"):
                    s = p["text"][lg]
                    if BROWSER.search(s) and it["id"] != "extension":
                        bad.append(f"{it['id']}.parts[{i}].{lg}: names a browser outside the extension's entry")
                    if it["id"] == "extension":
                        rest = s.replace(CHROME_OK[lg], "")
                        if "Chrome" in rest and p.get("label") == "known":
                            bad.append(f"extension.parts[{i}].{lg}: Chrome is named outside the approved sentence")
    ext = next((i for g in data["groups"] for i in g["items"] if i["id"] == "extension"), None)
    if ext:
        for lg in ("zh", "en"):
            known = " ".join(p["text"][lg] for p in ext["parts"] if p.get("label") == "known")
            if CHROME_OK[lg] not in known:
                bad.append(f"extension.known.{lg}: the approved sentence about Chrome is not there word for word")
    return bad


# ---------------------------------------------------------------- the styles, from the landing page
def style_of(landing):
    return must(r"<style>(.*?)</style>", landing, re.S).group(1)


def single_rules(css):
    """selector -> the rule's line, for every rule that is written on one line."""
    out = {}
    for line in css.split("\n"):
        # `sel { ... }`, or `@media (...) { sel { ... } }` (keyed by the media query)
        m = re.match(r"^\s*([^{}/][^{}]*?)\s*\{[^{}]*\}\s*$", line) or re.match(r"^\s*(@media[^{}]*?)\s*\{\s*[^{}]*\{[^{}]*\}\s*\}\s*$", line)
        if m:
            out.setdefault(m.group(1), line.strip())
    return out


COPIED = [
    "* ", "html", "body", "@media (prefers-reduced-motion: reduce)", "a", "h1, h2, h3, p, ul, ol", "h1, h2, h3", "p, li", ":focus-visible",
    ".wrap", ".notice", ".top", ".top .wrap", ".brand", ".brand img", ".lang", ".lang:hover", "section", "h1", "h1 strong", "h2", ".lead",
    ".foot", ".foot .wrap", ".foot a", ".foot a:hover", ".foot strong",
]
OWN_CSS = """
    .topnav { display: flex; align-items: center; gap: 8px; }
    .navlink { text-decoration: none; color: var(--ke-text-2); font-size: var(--ke-size-secondary); min-height: var(--ke-control-height); display: inline-flex; align-items: center; padding: 0 4px; }
    .navlink:hover { color: var(--ke-text); text-decoration: underline; }
    .navlink[aria-current="page"] { color: var(--ke-text); font-weight: 600; }
    .foot-links { display: inline-flex; align-items: center; gap: 20px; flex-wrap: wrap; }
    .foot a[aria-current="page"] { color: var(--ke-text); font-weight: 600; }

    .intro { padding: 40px 0 8px; }
    .intro .lead { max-width: 36em; }
    .try { margin-top: 20px; padding: 14px 16px; max-width: 36em; background: var(--ke-card); border-radius: var(--ke-radius); color: var(--ke-text-2); }
    .group { padding: 32px 0 8px; }
    .group:last-of-type { padding-bottom: 56px; }
    .item { margin-top: 16px; padding: 20px; background: var(--ke-card); border-radius: var(--ke-radius-card); }
    .item h3 { font-size: var(--ke-size-item); line-height: 1.5; font-weight: 600; }
    .facts { margin: 6px 0 0; display: flex; flex-wrap: wrap; gap: 2px 20px; font-size: var(--ke-size-secondary); line-height: 1.6; }
    .facts div { display: flex; gap: 6px; }
    .facts dt { color: var(--ke-text-3); flex: none; white-space: nowrap; }
    .facts dd { margin: 0; color: var(--ke-text-2); }
    .facts .st dd { color: var(--ke-text); font-weight: 600; }
    .item p { margin-top: 10px; color: var(--ke-text-2); max-width: 40em; }
    .item p strong { color: var(--ke-text); font-weight: 600; margin-right: .4em; }
    .item p a { text-underline-offset: 2px; }

    @media (max-width: 640px) {
      .intro { padding: 32px 0 8px; }
      .item { padding: 16px; }
    }
"""


def css_for(landing_zh):
    css = style_of(landing_zh)
    tokens = re.search(r"/\* tokens:start \*/.*?/\* tokens:end \*/", css, re.S)
    if not tokens:
        die(["zh/index.html: the tokens block is not marked (tokens:start / tokens:end)"])
    rules = single_rules(css)
    lines = []
    for sel in COPIED:
        key = sel.strip() if sel != "* " else "*"
        if key not in rules:
            die([f"zh/index.html: no one-line rule for `{key}` (the install pages copy it; update COPIED in make_install.py)"])
        lines.append("    " + rules[key])
    note = ("    /* The colours, radii and sizes are the spec's design tokens, copied from the landing page's block (which .build/check.py\n"
            "       holds to the spec). The rules before the first blank line are the landing page's own, copied from it by make_install.py. */\n")
    return note + "    " + tokens.group(0).strip() + "\n\n" + "\n".join(lines) + "\n" + OWN_CSS.rstrip("\n") + "\n"


# ---------------------------------------------------------------- the pages
def esc(s):
    return html.escape(s, quote=False)


def inline(s, lg):
    """The entry's text with its [label](link) markup turned into links."""
    out, last = [], 0
    for m in LINK_MD.finditer(s):
        out.append(esc(s[last:m.start()]))
        label, href = m.group(1), m.group(2)
        rel = ' rel="noopener"' if href.startswith("https://") else ""
        out.append(f'<a href="{html.escape(href, quote=True)}"{rel}>{esc(label)}</a>')
        last = m.end()
    out.append(esc(s[last:]))
    return "".join(out)


def landing_bits(lg, landing):
    """The landing page's own notice, brand link and footer line, so the install pages carry the same words and the same mark."""
    notice = must(r'<div class="notice" role="note">.*?</div>', landing).group(0)
    brand = must(r'<a class="brand".*?</a>', landing, re.S).group(0)
    foot = must(r'<footer class="foot">.*?(<span><strong>.*?</strong>.*?</span>)', landing, re.S).group(1)
    up = "../../" if lg == "zh" else "../"
    # the landing pages name their files one level up (zh/) or in place (/); the install pages sit one level deeper
    brand = brand.replace("../assets/", up + "assets/") if lg == "zh" else brand.replace('"assets/', '"' + up + 'assets/')
    return notice, brand, foot


def page_html(lg, data, landing, css):
    up = "../../" if lg == "zh" else "../"
    other_path, other_hreflang, other_label, other_lang = OTHER_LANG[lg]
    w = data["words"]
    notice, brand, foot_line = landing_bits(lg, landing)
    t = data["page"]
    title, desc = esc(t["title"][lg]), html.escape(t["description"][lg], quote=True)
    locale = ("zh_CN", "en_US") if lg == "zh" else ("en_US", "zh_CN")
    head = f"""<!DOCTYPE html>
<html lang="{'zh-Hans' if lg == 'zh' else 'en'}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <meta name="description" content="{desc}">
  <meta name="color-scheme" content="light dark">
  <meta name="theme-color" content="#F9F6F4" media="(prefers-color-scheme: light)">
  <meta name="theme-color" content="#191817" media="(prefers-color-scheme: dark)">

  <link rel="canonical" href="{URL[lg]}">
  <link rel="alternate" hreflang="en" href="{URL['en']}">
  <link rel="alternate" hreflang="zh-Hans" href="{URL['zh']}">
  <link rel="alternate" hreflang="x-default" href="{URL['en']}">

  <link rel="icon" href="{up}assets/favicon.ico" sizes="any">
  <link rel="icon" type="image/svg+xml" href="{up}assets/favicon.svg">
  <link rel="icon" type="image/png" sizes="32x32" href="{up}assets/keepessence-favicon-32.png">
  <link rel="apple-touch-icon" sizes="180x180" href="{up}assets/keepessence-icon-180.png">

  <meta property="og:type" content="website">
  <meta property="og:site_name" content="KeepEssence">
  <meta property="og:title" content="{title}">
  <meta property="og:description" content="{desc}">
  <meta property="og:url" content="{URL[lg]}">
  <meta property="og:locale" content="{locale[0]}">
  <meta property="og:locale:alternate" content="{locale[1]}">

  <style>
{css}  </style>
</head>
<body>
  {notice}

  <header class="top">
    <div class="wrap">
      {brand}
      <nav class="topnav" aria-label="{NAV_ARIA[lg]}">
        <a class="navlink" href="{PATH[lg]}" aria-current="page">{NAV[lg]}</a>
        <a class="lang" href="{other_path}" hreflang="{other_hreflang}" lang="{other_lang}">{other_label}</a>
      </nav>
    </div>
  </header>

  <main>
    <section class="intro">
      <div class="wrap">
        <h1>{esc(t['h1'][lg])}</h1>
        <p class="lead">{inline(t['lead'][lg], lg)}</p>
        <p class="try">{inline(t['try'][lg], lg)}</p>
      </div>
    </section>
"""
    body = []
    for g in data["groups"]:
        items = []
        for it in g["items"]:
            if it.get("public", True) is False:
                continue
            facts = [("platform", esc(it["platform"][lg]), "")]
            if it.get("scope"):
                facts.append(("scope", esc(w["scope"][it["scope"]][lg]), ""))
            facts.append(("status", esc(STATUS_JOIN[lg].join(w["status"][s][lg] for s in it["status"])), " st"))
            fl = "\n".join(f'            <div class="f-{k}{c}"><dt>{esc(w["field"][k][lg])}</dt><dd>{v}</dd></div>' for k, v, c in facts)
            parts = []
            for p in it["parts"]:
                lab = f'<strong>{esc(w["part"][p["label"]][lg])}</strong>' if p.get("label") else ""
                parts.append(f"          <p>{lab}{inline(p['text'][lg], lg)}</p>")
            items.append(
                f'        <article class="item" id="{it["id"]}">\n'
                f'          <h3>{esc(it["name"][lg])}</h3>\n'
                f'          <dl class="facts">\n{fl}\n          </dl>\n'
                + ("\n".join(parts) + "\n" if parts else "")
                + "        </article>"
            )
        body.append(
            f'    <section class="group" id="{g["id"]}" aria-labelledby="h-{g["id"]}">\n'
            f'      <div class="wrap">\n'
            f'        <h2 id="h-{g["id"]}">{esc(g["title"][lg])}</h2>\n'
            + "\n".join(items) + "\n"
            f'      </div>\n'
            f'    </section>\n'
        )
    foot = f"""  </main>

  <footer class="foot">
    <div class="wrap">
      {foot_line}
      <span class="foot-links">
        <a href="{PATH[lg]}" aria-current="page">{NAV[lg]}</a>
        <a href="{JOIN[lg]}">{JOIN_LABEL[lg]}</a>
        <a href="{other_path}" hreflang="{other_hreflang}" lang="{other_lang}">{other_label}</a>
      </span>
    </div>
  </footer>
</body>
</html>
"""
    return head + "\n" + "\n".join(body) + foot


def build():
    data = load()
    bad = validate(data)
    if bad:
        die(bad)
    landing = {lg: read(p) for lg, p in LANDING.items()}
    css = css_for(landing["zh"])
    return data, {lg: page_html(lg, data, landing[lg], css) for lg in ("zh", "en")}


def latest_json(data):
    """ios/latest.json: the current revision of each shortcut file and where to get it. A shortcut reads it to say
    that a newer one is out; a phone that cannot read it goes on saving."""
    out = {"format": 1, "shortcuts": []}
    for g in data["groups"]:
        for it in g["items"]:
            sc = it.get("shortcut")
            if not sc or it.get("public", True) is False:
                continue
            for f in sc["files"]:
                out["shortcuts"].append({
                    "name": os.path.basename(f["path"])[: -len(".shortcut")],
                    "latest": sc["revision"],
                    "file": "https://www.keepessence.app" + f["href"],
                    "sha256": f["sha256"],
                    "install": {lg: f"{URL[lg]}#{it['id']}" for lg in ("zh", "en")},
                })
    return json.dumps(out, ensure_ascii=False, indent=2) + "\n"


# ---------------------------------------------------------------- --check
def header_rules(text):
    """The rules of a _headers file: {path pattern: {header name in lower case: value}}."""
    rules, path = {}, None
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line[0].isspace():
            path = line.strip()
            rules.setdefault(path, {})
        elif path and ":" in line:
            name, value = line.split(":", 1)
            rules[path][name.strip().lower()] = value.strip()
    return rules


def check_headers(data):
    if not any(it.get("shortcut") and it.get("public", True) for g in data["groups"] for it in g["items"]):
        return []
    if not os.path.exists(HEADERS):
        return [f"{HEADERS} does not exist: the shortcut files and {LATEST} would be answered without the headers they need"]
    rules, bad = header_rules(read(HEADERS)), []
    for path, (name, value) in HEADER_RULES.items():
        if rules.get(path, {}).get(name) != value:
            bad.append(f"{HEADERS}: {path} must carry {name}: {value}")
    return bad


def skeleton(page):
    body = page[page.index("<body"):]
    out = []
    for m in re.finditer(r"<(/?[a-zA-Z0-9]+)([^>]*)>", body):
        cls = re.search(r'class="([^"]*)"', m.group(2))
        ident = re.search(r'\bid="([^"]*)"', m.group(2))
        out.append(f"{m.group(1)}.{cls.group(1) if cls else ''}#{ident.group(1) if ident else ''}")
    return out


def entry_points(data):
    """Whether the header, the footer, llms.txt and sitemap.xml lead to the install pages."""
    bad = []
    for lg, path in LANDING.items():
        page = read(path)
        head = re.search(r'<header class="top">.*?</header>', page, re.S)
        foot = re.search(r'<footer class="foot">.*?</footer>', page, re.S)
        want = f'href="{PATH[lg]}">{NAV[lg]}</a>'
        if not head or want not in head.group(0):
            bad.append(f"{path}: the header does not link the install page ({want})")
        if not foot or want not in foot.group(0):
            bad.append(f"{path}: the footer does not link the install page ({want})")
    llms = read("llms.txt")
    for lg in ("zh", "en"):
        if URL[lg] not in llms:
            bad.append(f"llms.txt does not name {URL[lg]}")
    sm = read("sitemap.xml")
    for lg in ("zh", "en"):
        if f"<loc>{URL[lg]}</loc>" not in sm:
            bad.append(f"sitemap.xml has no entry for {URL[lg]}")
    for p in PAGES.values():
        if not os.path.exists(p):
            bad.append(f"{p} does not exist")
    ignore = read(".assetsignore").split()
    if DATA not in ignore:
        bad.append(f".assetsignore does not list {DATA}: the file would be served, with the entries that are not public")
    return bad


def check_pages(data, pages):
    bad = []
    for lg, p in PAGES.items():
        if not os.path.exists(p):
            bad.append(f"{p} does not exist: run python3 .build/make_install.py")
        elif read(p) != pages[lg]:
            bad.append(f"{p} is not what .build/make_install.py makes from {DATA} and the landing page: run python3 .build/make_install.py")
    if not os.path.exists(LATEST) or read(LATEST) != latest_json(data):
        bad.append(f"{LATEST} is not what .build/make_install.py makes from {DATA}: run python3 .build/make_install.py")
    if skeleton(pages["zh"]) != skeleton(pages["en"]):
        bad.append("the two pages differ in structure")
    # how that one share ended: on neither page as it is on disk (what a reader gets: tags out, spaces folded)
    for lg, p in PAGES.items():
        if os.path.exists(p):
            seen = " ".join(html.unescape(re.sub(r"<[^>]+>", "", read(p))).split())
            for m in SHARE_OUTCOME.finditer(seen):
                bad.append(f"{p}: says {m.group(0)!r}: {SHARE_OUTCOME_WHY}")
    # an entry that is not public is on neither page
    for g in data["groups"]:
        for it in g["items"]:
            if it.get("public", True) is False:
                for lg in ("zh", "en"):
                    for field in ("name",):
                        if it[field][lg] in pages[lg] or f'id="{it["id"]}"' in pages[lg]:
                            bad.append(f"{it['id']} is not public but is on the {lg} page")
    # every in-page anchor has its target; every file the pages name exists
    for lg, page in pages.items():
        ids = set(re.findall(r'\bid="([^"]+)"', page))
        for target in re.findall(r'href="#([^"]+)"', page):
            if target not in ids:
                bad.append(f"{PAGES[lg]}: #{target} has no target")
        base = os.path.dirname(PAGES[lg])
        for ref in set(re.findall(r'(?:src|href|srcset)="((?:\.\./)+assets/[^"]+)"', page)):
            if not os.path.exists(os.path.normpath(os.path.join(base, ref))):
                bad.append(f"{PAGES[lg]}: {ref} does not exist")
        for m in re.finditer(r'<(?:a|link)\b[^>]*\bhref="(/[^"#]*)', page):
            target = m.group(1)
            f = urllib.parse.unquote(target).lstrip("/") + ("index.html" if target.endswith("/") else "")
            if target not in ("/",) and not os.path.exists(f or "index.html") and not target.startswith("/assets"):
                bad.append(f"{PAGES[lg]}: {target} is not a page of this site")
    return bad


# ---------------------------------------------------------------- --online
def fetch(url, limit=None):
    req = urllib.request.Request(url, headers={"User-Agent": "site-install-check/1"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.status, r.headers.get("content-type", ""), (r.read(limit) if limit else r.read())


def fetch_as_app(url):
    """As the app's page asks: from its origin. Returns status, the response headers, the body."""
    req = urllib.request.Request(url, headers={"User-Agent": "site-install-check/1", "Origin": APP_ORIGIN})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.status, r.headers, r.read()


def online(data):
    bad, seen = [], set()
    for _where, _lg, s in texts_of(data):
        for _label, href in LINK_MD.findall(s):
            if href.startswith("https://") and href not in seen:
                seen.add(href)
                try:
                    status, ctype, body = fetch(href, 64 if href.endswith(".zip") else None)
                except Exception as e:  # noqa: BLE001
                    bad.append(f"{href}: {e}")
                    continue
                print(f"  {status} {ctype.split(';')[0]:<28} {href}")
                if status != 200:
                    bad.append(f"{href}: answered {status}")
    for g in data["groups"]:
        for it in g["items"]:
            for f in (it.get("shortcut") or {}).get("files", []):
                url = "https://www.keepessence.app" + f["href"]
                try:
                    status, ctype, body = fetch(url)
                except Exception as e:  # noqa: BLE001
                    bad.append(f"{url}: {e}")
                    continue
                print(f"  download {url}: {status}, {len(body)} bytes, {ctype.split(';')[0]}")
                if hashlib.sha256(body).hexdigest() != f["sha256"]:
                    bad.append(f"{url}: not the file install.json records (a page of text instead of the shortcut?)")
                if ctype.split(";")[0].strip().startswith("text/"):
                    bad.append(f"{url}: answered as {ctype}; an iPhone shows that as text instead of importing it")
                elif ctype.split(";")[0].strip() != HEADER_RULES["/ios/*.shortcut"][1]:
                    bad.append(f"{url}: answered as {ctype or 'no content-type'}, {HEADERS} says {HEADER_RULES['/ios/*.shortcut'][1]} (was {HEADERS} deployed?)")
            if it.get("shortcut") and it.get("public", True) and LATEST not in seen:
                seen.add(LATEST)
                url = "https://www.keepessence.app/" + LATEST
                try:
                    status, headers, body = fetch_as_app(url)
                except Exception as e:  # noqa: BLE001
                    bad.append(f"{url}: {e}")
                else:
                    allow = headers.get("access-control-allow-origin", "")
                    print(f"  {url}: {status}, {len(body)} bytes, {headers.get('content-type', '')}, access-control-allow-origin: {allow or 'none'}")
                    if body.decode("utf-8", "replace") != read(LATEST):
                        bad.append(f"{url}: not the {LATEST} of this tree")
                    if allow != APP_ORIGIN:
                        bad.append(f"{url}: access-control-allow-origin is {allow or 'missing'}, {HEADERS} says {APP_ORIGIN}; the app's install page cannot read it")
            a = it.get("artifact")
            if not a:
                continue
            status, ctype, body = fetch(a["href"])
            print(f"  download {a['href']}: {status}, {len(body)} bytes, {ctype.split(';')[0]}")
            if not body.startswith(b"PK\x03\x04"):
                bad.append(f"{a['href']}: not a ZIP (it does not start with PK)")
                continue
            if len(body) != a["bytes"]:
                bad.append(f"{a['href']}: {len(body)} bytes, install.json says {a['bytes']}")
            digest = hashlib.sha256(body).hexdigest()
            if not digest.startswith(a["sha256_prefix"]):
                bad.append(f"{a['href']}: sha256 {digest[:12]}…, install.json says {a['sha256_prefix']}…")
            z = zipfile.ZipFile(io.BytesIO(body))
            names = z.namelist()
            man = next((n for n in names if n == "manifest.json" or n.endswith("/manifest.json") and n.count("/") == 1), None)
            if not man:
                bad.append(f"{a['href']}: no manifest.json in the ZIP ({names[:5]})")
                continue
            version = json.loads(z.read(man)).get("version")
            print(f"  manifest.json: version {version}; {len(names)} files; sha256 {digest[:12]}…")
            if version != a["manifest_version"]:
                bad.append(f"{a['href']}: the package shows {version}, install.json says {a['manifest_version']}")
    return bad


def main():
    data, pages = build()
    if "--check" in sys.argv or "--online" in sys.argv:
        bad = check_pages(data, pages) + entry_points(data) + check_headers(data)
        if "--online" in sys.argv:
            bad += online(data)
        if bad:
            die(bad)
        public = sum(1 for g in data["groups"] for i in g["items"] if i.get("public", True))
        total = sum(len(g["items"]) for g in data["groups"])
        print(f"ok: {public} of {total} entries on the pages (the rest are not public); pages are what make_install.py makes; entry points lead here"
              + ("; links answer; the download is the ZIP install.json describes" if "--online" in sys.argv else ""))
        return
    for lg, p in PAGES.items():
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(pages[lg])
    os.makedirs(os.path.dirname(LATEST), exist_ok=True)
    open(LATEST, "w", encoding="utf-8").write(latest_json(data))
    print(f"written: {', '.join(PAGES.values())}, {LATEST}")


if __name__ == "__main__":
    main()
