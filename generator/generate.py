#!/usr/bin/env python3
"""Preview generator: one JSON file per business -> one static page.

    python3 generate.py --config data/kshema.json      # writes ../kshema/index.html
    python3 generate.py --all                          # every config in data/
    python3 generate.py --config data/kshema.json --out /tmp/check

Plain HTML and CSS, no frameworks, no JavaScript, no build step: the output is
one self-contained file with inline CSS and inline SVG. Standard library only.

A config that would replace an existing page with different bytes is refused
unless --force is passed, so a live preview cannot be overwritten by accident.
"""

from __future__ import annotations

import argparse
import html
import json
import pathlib
import re
import sys
from string import Template
from urllib.parse import quote

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
DATA_DIR = HERE / "data"

# ---------------------------------------------------------------------------
# Theme palettes
#
# "healthcare" holds the colours the live previews already use, so generating
# an existing clinic page reproduces it byte for byte. The other two are for
# interiors / architecture and boutique / retail.
# ---------------------------------------------------------------------------

THEMES = {
    "healthcare": {
        "page_bg": "#f6f5f2", "ink": "#12211d", "brand_deep": "#10241f",
        "bar_fg": "#e7efe9", "card_bg": "#ffffff", "border": "#e6e3da",
        "on_dark": "#f3f7f4", "star": "#f0c14b", "sub_fg": "#dbe8e0",
        "alt_bg": "#f1efe9", "eyebrow": "#7a8a83", "card_text": "#55655f",
        "person_text": "#5d6d67", "review_bg": "#fbfaf7", "review_text": "#1e2f2a",
        "caption": "#6b7a74", "hero_from": "#0d3d33", "hero_to": "#0a2f28",
        "line_fg": "#dbe9e1", "icon_on_dark": "#8fc3a8", "foot_fg": "#cfdcd5",
        "foot_small": "#93a79d", "icon_bg": "#eaf4ee", "mono_bg": "#0d3d33",
    },
    "interiors": {
        "page_bg": "#f7f3ee", "ink": "#241c16", "brand_deep": "#2a211b",
        "bar_fg": "#efe6dc", "card_bg": "#ffffff", "border": "#e6ddd2",
        "on_dark": "#faf6f0", "star": "#d9a24a", "sub_fg": "#e8ddd0",
        "alt_bg": "#f2ebe2", "eyebrow": "#8d7a68", "card_text": "#5f5348",
        "person_text": "#665a4e", "review_bg": "#fdfaf6", "review_text": "#2b211a",
        "caption": "#7a6b5d", "hero_from": "#3b2c21", "hero_to": "#2a1f17",
        "line_fg": "#e8ddd0", "icon_on_dark": "#c9a882", "foot_fg": "#e3d8cb",
        "foot_small": "#a89a8b", "icon_bg": "#f3e9dd", "mono_bg": "#3b2c21",
    },
    "boutique": {
        "page_bg": "#faf6f7", "ink": "#241a20", "brand_deep": "#2e1c27",
        "bar_fg": "#f2e6ec", "card_bg": "#ffffff", "border": "#ecdfe5",
        "on_dark": "#fdf6f9", "star": "#d9a24a", "sub_fg": "#f0e2e9",
        "alt_bg": "#f7edf1", "eyebrow": "#8f7484", "card_text": "#5f4f58",
        "person_text": "#6a5a63", "review_bg": "#fdf8fa", "review_text": "#2b1f26",
        "caption": "#7d6a75", "hero_from": "#4a2338", "hero_to": "#33182a",
        "line_fg": "#f0e2e9", "icon_on_dark": "#d7a8bf", "foot_fg": "#ecdfe6",
        "foot_small": "#b39dab", "icon_bg": "#f7e7ef", "mono_bg": "#4a2338",
    },
}

# ---------------------------------------------------------------------------
# Marks
# ---------------------------------------------------------------------------

STAR = ('<svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor" aria-hidden="true">'
        '__STAR__</svg>')

ICON_PATHS = {
    "tooth": '<path d="M12 3.5c-1.6 0-2.4.8-3.6.8-1.5 0-2.9 1.3-2.9 3.6 0 2.1.7 3.4 1.1 5.2.3 1.5.3 3 .7 4.4.3 1 .7 1.5 1.3 1.5.8 0 1.1-.8 1.4-2.2.3-1.3.6-2.3 2-2.3s1.7 1 2 2.3c.3 1.4.6 2.2 1.4 2.2.6 0 1-.5 1.3-1.5.4-1.4.4-2.9.7-4.4.4-1.8 1.1-3.1 1.1-5.2 0-2.3-1.4-3.6-2.9-3.6-1.2 0-2-.8-3.6-.8z"/>',
    "child": '<circle cx="12" cy="8" r="4.2"/><path d="M10.4 7.6h.01M13.6 7.6h.01"/><path d="M10.4 9.6c.9.8 2.3.8 3.2 0"/><path d="M5.5 20.5c.6-3.2 3.2-5.2 6.5-5.2s5.9 2 6.5 5.2"/>',
    "heart": '<path d="M12 20s-7.2-4.4-7.2-9.3A4.1 4.1 0 0 1 12 8a4.1 4.1 0 0 1 7.2 2.7C19.2 15.6 12 20 12 20z"/>',
    "pin": '<path d="M12 21s6.5-5.6 6.5-10.4A6.5 6.5 0 0 0 5.5 10.6C5.5 15.4 12 21 12 21z"/><circle cx="12" cy="10.4" r="2.4"/>',
    "clock": '<circle cx="12" cy="12" r="8.2"/><path d="M12 7.6V12l3 1.8"/>',
    "star": '<path d="M12 3.6l2.5 5.1 5.6.8-4 3.9.9 5.6-5-2.7-5 2.7.9-5.6-4-3.9 5.6-.8z"/>',
    "sofa": '<path d="M4 11V8.5A2.5 2.5 0 0 1 6.5 6h11A2.5 2.5 0 0 1 20 8.5V11"/><path d="M3 12.5A1.5 1.5 0 0 1 4.5 11h15A1.5 1.5 0 0 1 21 12.5V18H3z"/><path d="M6 18v2M18 18v2"/>',
    "ruler": '<path d="M3.5 14.5l10-10 6 6-10 10z"/><path d="M7 11l2 2M10 8l2 2M13 5l2 2"/>',
    "hanger": '<path d="M12 7.5a2 2 0 1 1 2-2"/><path d="M12 7.5V9L3.5 15.5a1.5 1.5 0 0 0 .9 2.7h15.2a1.5 1.5 0 0 0 .9-2.7L12 9z"/>',
    "sparkle": '<path d="M11 3.5l1.7 4.3 4.3 1.7-4.3 1.7L11 15.5 9.3 11.2 5 9.5l4.3-1.7z"/><path d="M17.5 14.5l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z"/>',
    "leaf": '<path d="M20 4c0 8-4.5 12-9 12a5 5 0 0 1-5-5c0-4.5 5.5-7 14-7z"/><path d="M4 20c2-6 6-9 12-11"/>',
    "scissors": '<circle cx="7" cy="17" r="2.5"/><circle cx="17" cy="17" r="2.5"/><path d="M8.8 15.2L18 4M15.2 15.2L6 4"/>',
    "stethoscope": '<path d="M6 3v5a4 4 0 0 0 8 0V3"/><path d="M10 12v3a5 5 0 0 0 10 0v-2"/><circle cx="20" cy="10" r="2"/>',
    "paw": '<circle cx="7" cy="9" r="2"/><circle cx="12" cy="7" r="2"/><circle cx="17" cy="9" r="2"/><path d="M8 15c0-2 1.8-3.5 4-3.5s4 1.5 4 3.5-1.8 4-4 4-4-2-4-4z"/>',
    "book": '<path d="M4 5.5A1.5 1.5 0 0 1 5.5 4H11v16H5.5A1.5 1.5 0 0 1 4 18.5z"/><path d="M20 5.5A1.5 1.5 0 0 0 18.5 4H13v16h5.5a1.5 1.5 0 0 0 1.5-1.5z"/>',
    "car": '<path d="M4 16v-3l2-5h12l2 5v3"/><path d="M4 16h16v2h-3l-1-2H8l-1 2H4z"/><circle cx="8" cy="13" r="1"/><circle cx="16" cy="13" r="1"/>',
    "palette": '<path d="M12 3.5a8.5 8.5 0 1 0 0 17c1.4 0 2-1 2-2 0-1.6-1.6-1.7-1.6-3 0-1 .8-1.8 1.8-1.8H16a4.5 4.5 0 0 0 4.5-4.5C20.5 6.4 16.7 3.5 12 3.5z"/><circle cx="8" cy="10" r="1"/><circle cx="12" cy="7.6" r="1"/><circle cx="15.6" cy="9.4" r="1"/>',
}

# ---------------------------------------------------------------------------
# Stylesheet (shared by every page; colours come from the theme)
# ---------------------------------------------------------------------------

CSS_TEMPLATE = """*, *::before, *::after { box-sizing: border-box; }
html, body, #root { margin: 0; padding: 0; }
body { background: ${page_bg}; -webkit-text-size-adjust: 100%; }
.pv-root { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; color: ${ink}; font-size: 16px; line-height: 1.6; }
.pv-wrap { width: 100%; max-width: 760px; margin: 0 auto; padding: 0 18px; }
.pv-bar { background: ${brand_deep}; color: ${bar_fg}; font-size: 11.5px; line-height: 1.4; padding: 8px 14px; text-align: center; }
.pv-top { background: ${card_bg}; border-bottom: 1px solid ${border}; }
.pv-top-inner { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 11px 18px; }
.pv-brand { font-size: 15.5px; font-weight: 650; color: ${brand_deep}; letter-spacing: -0.01em; line-height: 1.25; }
.pv-top-call { flex: 0 0 auto; font-size: 14px; font-weight: 650; color: ${brand_deep}; text-decoration: none; border: 1px solid ${brand_deep}; border-radius: 999px; padding: 8px 16px; min-height: 38px; display: inline-flex; align-items: center; }
.pv-hero { color: ${on_dark}; padding: 26px 0 30px; }
.pv-pill { display: inline-flex; align-items: center; gap: 7px; background: rgba(255,255,255,0.12); border: 1px solid rgba(255,255,255,0.18); border-radius: 999px; padding: 6px 12px; font-size: 13px; margin: 0 0 16px; color: #e9f1ec; }
.pv-stars { display: inline-flex; gap: 2px; color: ${star}; }
.pv-hero h1 { margin: 0 0 10px; font-size: 29px; line-height: 1.15; font-weight: 650; letter-spacing: -0.02em; }
.pv-sub { margin: 0 0 20px; font-size: 16px; line-height: 1.55; color: ${sub_fg}; max-width: 32em; }
.pv-cta { display: flex; flex-direction: column; gap: 10px; }
.pv-btn { display: flex; align-items: center; justify-content: center; width: 100%; min-height: 54px; padding: 0 18px; border-radius: 12px; font-size: 16px; font-weight: 650; text-decoration: none; }
.pv-btn-wa { background: #25d366; color: #06301a; }
.pv-btn-ghost { background: rgba(255,255,255,0.08); color: ${on_dark}; border: 1px solid rgba(255,255,255,0.35); }
.pv-btn-outline { background: transparent; color: ${on_dark}; border: 1px solid rgba(255,255,255,0.45); }
.pv-section { padding: 32px 0; background: ${card_bg}; }
.pv-alt { background: ${alt_bg}; }
.pv-eyebrow { margin: 0 0 4px; font-size: 11.5px; letter-spacing: 0.14em; text-transform: uppercase; color: ${eyebrow}; font-weight: 600; }
.pv-section h2 { margin: 0 0 16px; font-size: 22px; line-height: 1.25; font-weight: 650; letter-spacing: -0.01em; color: ${brand_deep}; }
.pv-cards, .pv-team, .pv-reviews { display: grid; grid-template-columns: 1fr; gap: 12px; }
.pv-card { background: ${card_bg}; border: 1px solid ${border}; border-radius: 16px; padding: 18px; }
.pv-icon { display: inline-flex; align-items: center; justify-content: center; width: 40px; height: 40px; border-radius: 12px; color: ${brand_deep}; margin-bottom: 12px; }
.pv-card h3 { margin: 0 0 6px; font-size: 16.5px; font-weight: 650; line-height: 1.3; }
.pv-card p { margin: 0; font-size: 15px; line-height: 1.5; color: ${card_text}; }
.pv-person { display: flex; align-items: center; gap: 14px; background: ${card_bg}; border: 1px solid ${border}; border-radius: 16px; padding: 16px; }
.pv-mono { flex: 0 0 auto; width: 46px; height: 46px; border-radius: 50%; color: ${on_dark}; display: inline-flex; align-items: center; justify-content: center; font-size: 15px; font-weight: 650; letter-spacing: 0.04em; }
.pv-person h3 { margin: 0 0 2px; font-size: 16px; font-weight: 650; }
.pv-person p { margin: 0; font-size: 14.5px; color: ${person_text}; }
.pv-review { margin: 0; background: ${review_bg}; border: 1px solid ${border}; border-radius: 16px; padding: 18px; }
.pv-stars-lg { margin-bottom: 10px; }
.pv-review blockquote { margin: 0 0 10px; font-size: 15.5px; line-height: 1.6; color: ${review_text}; }
.pv-review figcaption { font-size: 12.5px; color: ${caption}; }
.pv-visit { border-radius: 18px; padding: 24px 20px; background: linear-gradient(160deg, ${hero_from} 0%, ${hero_to} 100%); color: ${on_dark}; }
.pv-visit h2.pv-light { color: ${on_dark}; }
.pv-line { display: flex; gap: 9px; align-items: flex-start; margin: 0 0 10px; font-size: 15px; line-height: 1.55; color: ${line_fg}; }
.pv-line svg { flex: 0 0 auto; margin-top: 3px; color: ${icon_on_dark}; }
.pv-visit .pv-cta { margin-top: 18px; }
.pv-foot { background: ${brand_deep}; color: ${foot_fg}; padding: 22px 0 26px; font-size: 13px; }
.pv-foot p { margin: 0 0 4px; }
.pv-foot-small { font-size: 11.5px; color: ${foot_small}; }
@media (max-width: 639px) {
    .pv-cards, .pv-team, .pv-reviews { grid-template-columns: 1fr; }
}
@media (min-width: 720px) {
    .pv-hero { padding: 50px 0 54px; }
    .pv-hero h1 { font-size: 42px; }
    .pv-sub { font-size: 18px; }
    .pv-cta { flex-direction: row; }
    .pv-btn { width: auto; min-width: 220px; }
    .pv-section { padding: 52px 0; }
    .pv-cards { grid-template-columns: repeat(3, 1fr); gap: 16px; }
    .pv-team { grid-template-columns: repeat(2, 1fr); }
    .pv-reviews { grid-template-columns: repeat(2, 1fr); }
    .pv-visit { padding: 34px 32px; }
}
"""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def esc(value) -> str:
    """Escape text for HTML, including apostrophes (matches the live pages)."""
    return html.escape(str(value), quote=True)


def digits(value) -> str:
    return re.sub(r"\D", "", str(value))


def wa_link(business: dict) -> str:
    return "https://wa.me/{}?text={}".format(
        digits(business["phone"]), quote(business["whatsapp_message"], safe="")
    )


def icon(name: str, size: int = 22) -> str:
    try:
        paths = ICON_PATHS[name]
    except KeyError:
        raise SystemExit(
            "unknown icon {!r}; available: {}".format(name, ", ".join(sorted(ICON_PATHS)))
        )
    return (
        '<svg viewBox="0 0 24 24" width="{s}" height="{s}" fill="none" stroke="currentColor" '
        'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{p}</svg>'
    ).format(s=size, p=paths)


def initials(name: str) -> str:
    words = [w for w in re.split(r"\s+", name.strip()) if w]
    return "".join(w[0] for w in words[:2]).upper()


REQUIRED = {
    "slug": str,
    "theme": str,
    "business": dict,
    "hero": dict,
    "services": dict,
    "team": dict,
    "reviews": dict,
    "visit": dict,
}


def validate(cfg: dict, source: pathlib.Path) -> None:
    missing = [key for key in REQUIRED if key not in cfg]
    if missing:
        raise SystemExit("{}: missing top-level keys: {}".format(source.name, ", ".join(missing)))
    if cfg["theme"] not in THEMES:
        raise SystemExit(
            "{}: unknown theme {!r}; available: {}".format(
                source.name, cfg["theme"], ", ".join(THEMES)
            )
        )
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", cfg["slug"]):
        raise SystemExit("{}: slug must be lowercase letters, digits and dashes".format(source.name))
    for key in ("name", "phone", "phone_display", "whatsapp_message", "prepared"):
        if not cfg["business"].get(key):
            raise SystemExit("{}: business.{} is required".format(source.name, key))
    if not digits(cfg["business"]["phone"]).startswith(("91", "1", "44", "61", "65")):
        # a preview's call and WhatsApp links both fail if the number is not
        # stored with its country code
        raise SystemExit(
            "{}: business.phone needs a country code, e.g. +916366625821".format(source.name)
        )
    for key in ("rating", "review_count", "rating_label", "headline", "sub"):
        if hero_value(cfg, key) in (None, ""):
            raise SystemExit("{}: hero.{} is required".format(source.name, key))


def hero_value(cfg: dict, key: str):
    return cfg["hero"].get(key)


# ---------------------------------------------------------------------------
# Render
# ---------------------------------------------------------------------------

def render(cfg: dict) -> str:
    theme = THEMES[cfg["theme"]]
    business = cfg["business"]
    hero = cfg["hero"]
    services = cfg["services"]
    team = cfg["team"]
    reviews = cfg["reviews"]
    visit = cfg["visit"]

    css = Template(CSS_TEMPLATE).substitute(theme)
    stars = STAR.replace("__STAR__", ICON_PATHS["star"]) * 5
    wa = wa_link(business)
    name = esc(business["name"])
    phone = esc(business["phone"])
    bar_note = business.get("bar_note") or (
        "Preview for {}, prepared {}. Reply and it comes down.".format(
            name, esc(business["prepared"])
        )
    )

    cards = "".join(
        '<article class="pv-card"><span class="pv-icon" style="background:{bg}">{svg}</span>'
        "<h3>{title}</h3><p>{body}</p></article>".format(
            bg=theme["icon_bg"],
            svg=icon(item["icon"]),
            title=esc(item["title"]),
            body=esc(item["body"]),
        )
        for item in services["items"]
    )

    people = "".join(
        '<article class="pv-person"><span class="pv-mono" style="background:{bg}">{mono}</span>'
        "<div><h3>{name}</h3><p>{note}</p></div></article>".format(
            bg=theme["mono_bg"],
            mono=esc(initials(person["name"])),
            name=esc(person["name"]),
            note=esc(person["note"]),
        )
        for person in team["items"]
    )

    if reviews.get("items"):
        review_body = "".join(
            '<figure class="pv-review"><div class="pv-stars pv-stars-lg">{stars}</div>'
            "<blockquote>{text}</blockquote><figcaption>{label} · {rating} from {count} reviews"
            "</figcaption></figure>".format(
                stars=stars,
                text=esc(item["text"]),
                label=esc(reviews["source_label"]),
                rating=esc(hero["rating"]),
                count=esc(hero["review_count"]),
            )
            for item in reviews["items"]
        )
        review_block = '<div class="pv-reviews">{}</div>'.format(review_body)
    else:
        review_block = (
            '<p style="margin:0;font-size:15.5px;line-height:1.6;color:{c}">{note}</p>'.format(
                c=theme["card_text"], note=esc(reviews["note"])
            )
        )

    page = (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0, '
        'maximum-scale=1.0, viewport-fit=cover">\n'
        "<title>{name}</title>\n"
        "<style>{css}</style></head>\n"
        '<body><div class="pv-root">\n'
        '<div class="pv-bar">{bar}</div>\n'
        '<header class="pv-top"><div class="pv-wrap pv-top-inner"><span class="pv-brand">{name}</span>'
        '<a class="pv-top-call" href="tel:{phone}">Call</a></div></header>\n'
        '<section class="pv-hero" style="background:linear-gradient(168deg, {hero_from} 0%, '
        '{hero_to} 100%)"><div class="pv-wrap">\n'
        '<p class="pv-pill"><span class="pv-stars">{stars}</span> {rating} stars, {count} {label}</p>\n'
        "<h1>{headline}</h1><p class=\"pv-sub\">{sub}</p>\n"
        '<div class="pv-cta"><a class="pv-btn pv-btn-wa" href="{wa}" target="_blank" '
        'rel="noreferrer">Message on WhatsApp</a>'
        '<a class="pv-btn pv-btn-ghost" href="tel:{phone}">Call {phone_display}</a></div>\n'
        "</div></section>\n"
        '<section class="pv-section"><div class="pv-wrap"><p class="pv-eyebrow">{s_eyebrow}</p>'
        "<h2>{s_title}</h2><div class=\"pv-cards\">{cards}</div></div></section>\n"
        '<section class="pv-section pv-alt"><div class="pv-wrap"><p class="pv-eyebrow">{t_eyebrow}</p>'
        "<h2>{t_title}</h2><div class=\"pv-team\">{people}</div></div></section>\n"
        '<section class="pv-section"><div class="pv-wrap"><p class="pv-eyebrow">{r_eyebrow}</p>'
        "<h2>{r_title}</h2>{review_block}</div></section>\n"
        '<section class="pv-section pv-alt"><div class="pv-wrap"><div class="pv-visit">'
        '<h2 class="pv-light">{v_title}</h2>\n'
        '<p class="pv-line">{pin} {address}</p><p class="pv-line">{clock} {hours}</p>\n'
        '<div class="pv-cta"><a class="pv-btn pv-btn-wa" href="{wa}" target="_blank" '
        'rel="noreferrer">Message on WhatsApp</a>'
        '<a class="pv-btn pv-btn-outline" href="{maps}" target="_blank" rel="noreferrer">'
        "Open in Google Maps</a></div>\n"
        "</div></div></section>\n"
        '<footer class="pv-foot"><div class="pv-wrap"><p>{name} · {area}</p>'
        '<p class="pv-foot-small">{foot_note}</p></div></footer>\n'
        "</div></body></html>\n"
    ).format(
        name=name,
        css=css,
        bar=bar_note,
        phone=phone,
        hero_from=theme["hero_from"],
        hero_to=theme["hero_to"],
        stars=stars,
        rating=esc(hero["rating"]),
        count=esc(hero["review_count"]),
        label=esc(hero["rating_label"]),
        headline=esc(hero["headline"]),
        sub=esc(hero["sub"]),
        wa=wa,
        phone_display=esc(business["phone_display"]),
        s_eyebrow=esc(services["eyebrow"]),
        s_title=esc(services["title"]),
        cards=cards,
        t_eyebrow=esc(team["eyebrow"]),
        t_title=esc(team["title"]),
        people=people,
        r_eyebrow=esc(reviews["eyebrow"]),
        r_title=esc(reviews["title"]),
        review_block=review_block,
        v_title=esc(visit["title"]),
        pin=icon("pin", 18),
        clock=icon("clock", 18),
        address=esc(visit["address"]),
        hours=esc(visit["hours"]),
        maps=esc(visit["maps_url"]),
        area=esc(business.get("area", "")),
        foot_note=esc(business.get("footer_note", "")),
    )
    return page


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def target_path(cfg: dict, out_root: pathlib.Path) -> pathlib.Path:
    rel = cfg.get("path") or cfg["slug"]
    parts = pathlib.PurePosixPath(rel).parts
    if not parts or any(part in ("", ".", "..") for part in parts):
        raise SystemExit("bad output path {!r}".format(rel))
    return out_root.joinpath(*parts, "index.html")


def write_page(path: pathlib.Path, text: str, force: bool) -> str:
    if path.exists():
        if path.read_text() == text:
            return "unchanged"
        if not force:
            raise SystemExit(
                "{} exists with different content; pass --force to replace it".format(path)
            )
        path.write_text(text)
        return "replaced"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return "created"


def load(path: pathlib.Path) -> dict:
    try:
        cfg = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise SystemExit("{}: invalid JSON: {}".format(path, exc))
    validate(cfg, path)
    return cfg


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", help="one config JSON file")
    parser.add_argument("--all", action="store_true", help="every config in data/")
    parser.add_argument("--out", default=str(REPO_ROOT), help="output root (default: the repo root)")
    parser.add_argument("--force", action="store_true", help="replace an existing page that differs")
    args = parser.parse_args(argv)

    if not args.config and not args.all:
        parser.error("pass --config PATH or --all")

    out_root = pathlib.Path(args.out).expanduser().resolve()
    paths = [pathlib.Path(args.config)] if args.config else sorted(DATA_DIR.glob("*.json"))
    if not paths:
        raise SystemExit("no configs found in {}".format(DATA_DIR))

    failures = 0
    for path in paths:
        cfg = load(path)
        target = target_path(cfg, out_root)
        try:
            state = write_page(target, render(cfg), args.force)
        except SystemExit as exc:
            print("FAIL  {}: {}".format(cfg["slug"], exc), file=sys.stderr)
            failures += 1
            continue
        print("{:<9} {:<10} {}".format(state, cfg["slug"], target))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
