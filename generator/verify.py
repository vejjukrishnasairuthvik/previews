#!/usr/bin/env python3
"""QA scan for generated previews.

    python3 verify.py                     # every preview under the repo root
    python3 verify.py --dirs kshema       # just one
    python3 verify.py --root /tmp/genout  # a build directory
    python3 verify.py --self-test         # prove each check fires on a broken page

Flags, per page:
  viewport     missing or incomplete <meta name="viewport">
  links        a tel: or wa.me link that is malformed, or one missing entirely
  placeholder  text a real business page must never carry (lorem, TODO, ...)
  wording      "Book on WhatsApp" (the button wording is "Message on WhatsApp")
  brand        the business name is missing from the header bar
  cta          no "Message on WhatsApp" button on the page
  title        no <title>

Exit code 1 if any page fails. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parent

# Pages a prospect must never be pointed at, and scaffolding that is not a page.
SKIP_DIRS = {"generator", "node_modules"}

PLACEHOLDERS = [
    (r"lorem", "lorem ipsum filler"),
    (r"\bipsum\b", "lorem ipsum filler"),
    (r"\btodo\b", "TODO marker"),
    (r"\btbd\b", "TBD marker"),
    (r"\bxxx+\b", "XXX marker"),
    (r"\bplaceholder\b", "placeholder wording"),
    (r"your business name", "unfilled business name"),
    (r"your company", "unfilled company name"),
    (r"\[insert", "unfilled [insert ...] slot"),
    (r"insert name", "unfilled name slot"),
    (r"\bexample\.com\b", "example.com link"),
    (r"coming soon", "coming soon copy"),
    (r"text goes here", "empty text slot"),
    (r"sample text", "sample text slot"),
    (r"\{\{", "unrendered template brace"),
    (r"\}\}", "unrendered template brace"),
]

TEL_RE = re.compile(r"""href=["'](tel:[^"']*)["']""")
WA_RE = re.compile(r"""href=["'](https?://(?:www\.)?wa\.me/[^"']*)["']""")
TEL_OK = re.compile(r"^tel:\+\d{8,15}$")
WA_OK = re.compile(r"^https://wa\.me/\d{10,15}(?:\?.*)?$")
BRAND_RE = re.compile(r'<span class="pv-brand">(.*?)</span>', re.S)
TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S)
VIEWPORT_RE = re.compile(r"""<meta\s+name=["']viewport["']\s+content=["']([^"']*)["']""", re.I)
BOOK_RE = re.compile(r"book\s+on\s+whatsapp", re.I)


def visible(html_text: str) -> str:
    """Page text with style/script blocks and tags removed, attributes kept."""
    text = re.sub(r"<style\b.*?</style>", " ", html_text, flags=re.S | re.I)
    text = re.sub(r"<script\b.*?</script>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return text


def check_page(path: pathlib.Path) -> list[dict]:
    html_text = path.read_text(encoding="utf-8", errors="replace")
    issues: list[dict] = []

    def add(check: str, detail: str, level: str = "FAIL") -> None:
        issues.append({"check": check, "level": level, "detail": detail})

    # 1. viewport
    viewport = VIEWPORT_RE.search(html_text)
    if not viewport:
        add("viewport", 'no <meta name="viewport"> tag')
    elif "width=device-width" not in viewport.group(1).replace(" ", ""):
        add("viewport", "viewport meta has no width=device-width: {}".format(viewport.group(1)))

    # 2. tel: and wa.me links
    tels = TEL_RE.findall(html_text)
    was = WA_RE.findall(html_text)
    if not tels:
        add("links", "no tel: link on the page")
    for href in tels:
        if not TEL_OK.match(href):
            add("links", "tel: link is not +country-code digits: {}".format(href))
    if not was:
        add("links", "no wa.me link on the page")
    for href in was:
        if not WA_OK.match(href):
            add("links", "wa.me link is malformed: {}".format(href[:80]))
    if tels and was:
        tel_digits = re.sub(r"\D", "", tels[0])
        wa_digits = re.sub(r"\D", "", was[0].split("wa.me/")[-1].split("?")[0])
        if tel_digits and wa_digits and tel_digits != wa_digits:
            add("links", "call number {} and WhatsApp number {} differ".format(tel_digits, wa_digits),
                level="WARN")

    # 3. placeholder text
    text = visible(html_text)
    lowered = text.lower()
    for pattern, label in PLACEHOLDERS:
        if re.search(pattern, lowered):
            add("placeholder", "found {}".format(label))

    # 4. "Book on WhatsApp"
    if BOOK_RE.search(text):
        add("wording", 'uses "Book on WhatsApp"; the button wording is "Message on WhatsApp"')

    # 5. business name in the header
    brand = BRAND_RE.search(html_text)
    title = TITLE_RE.search(html_text)
    if not brand:
        add("brand", 'no <span class="pv-brand"> in the header')
    elif not brand.group(1).strip():
        add("brand", "header business name is empty")
    elif title and brand.group(1).strip() != title.group(1).strip():
        add("brand", "header name {!r} does not match the page title {!r}".format(
            brand.group(1).strip(), title.group(1).strip()), level="WARN")

    # extras
    if "Message on WhatsApp" not in html_text:
        add("cta", 'no "Message on WhatsApp" button')
    if not title:
        add("title", "no <title> tag")

    return issues


def pages(root: pathlib.Path, only: list[str] | None) -> list[pathlib.Path]:
    found = []
    for path in sorted(root.rglob("index.html")):
        rel = path.parent.relative_to(root)
        if not rel.parts or rel.parts[0] in SKIP_DIRS:
            continue
        if only and str(rel).replace("\\", "/") not in only:
            continue
        found.append(path)
    return found


def run(root: pathlib.Path, only: list[str] | None, as_json: bool) -> int:
    targets = pages(root, only)
    if not targets:
        print("no pages found under {}".format(root), file=sys.stderr)
        return 2
    report = []
    failures = warnings = 0
    for path in targets:
        issues = check_page(path)
        name = str(path.parent.relative_to(root)).replace("\\", "/")
        report.append({"page": name, "path": str(path), "issues": issues})
        page_fails = [i for i in issues if i["level"] == "FAIL"]
        failures += len(page_fails)
        warnings += len(issues) - len(page_fails)
        if not as_json:
            state = "ok" if not issues else ("FAIL" if page_fails else "warn")
            print("{:<9} {}".format(state, name))
            for issue in issues:
                print("          {} {:<12} {}".format(issue["level"], issue["check"], issue["detail"]))

    if as_json:
        print(json.dumps({
            "root": str(root),
            "pages": report,
            "summary": {"pages": len(targets), "failures": failures, "warnings": warnings},
        }, indent=2))
    else:
        print("\n{} pages checked: {} failures, {} warnings".format(len(targets), failures, warnings))
    return 1 if failures else 0


BROKEN = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Broken Sample</title>
</head>
<body><div class="pv-root">
<div class="pv-bar">Preview</div>
<header class="pv-top"><div class="pv-wrap pv-top-inner"><span class="pv-brand"></span>
<a class="pv-top-call" href="tel:63666">Call</a></div></header>
<section><h1>Lorem ipsum dolor sit amet</h1>
<a href="https://wa.me/phone-number">Book on WhatsApp</a>
<p>Your business name goes here</p>
</section>
</div></body></html>
"""


def self_test() -> int:
    expected = {"viewport", "links", "placeholder", "wording", "brand", "cta"}
    with tempfile.TemporaryDirectory() as tmp:
        target = pathlib.Path(tmp) / "broken" / "index.html"
        target.parent.mkdir(parents=True)
        target.write_text(BROKEN)
        issues = check_page(target)
    hit = {i["check"] for i in issues}
    missing = expected - hit
    print("self-test: {} issues raised".format(len(issues)))
    for issue in issues:
        print("  {:<12} {}".format(issue["check"], issue["detail"]))
    if missing:
        print("\nself-test FAILED: these checks did not fire: {}".format(", ".join(sorted(missing))))
        return 1
    print("\nself-test passed: every check fires on a deliberately broken page")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=str(REPO_ROOT), help="root holding the preview directories")
    parser.add_argument("--dirs", nargs="+", help="only these preview directories, e.g. kshema demo/clinic")
    parser.add_argument("--json", action="store_true", help="machine-readable report")
    parser.add_argument("--self-test", action="store_true", help="run the checks against a broken page")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    return run(pathlib.Path(args.root).expanduser().resolve(), args.dirs, args.json)


if __name__ == "__main__":
    raise SystemExit(main())
