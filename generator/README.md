# Preview generator

One JSON file per business goes in, one static page comes out. Plain HTML and CSS, inline SVG, no
JavaScript, no frameworks, no build step: the page is a single file you can open from disk.

## Usage

    python3 generate.py --config data/kshema.json     # writes ../kshema/index.html
    python3 generate.py --all                         # every config in data/
    python3 verify.py                                 # QA scan of every preview in the repo

Add `--out DIR` to build somewhere else (a scratch directory, a branch checkout). Add `--force` only
when you mean to replace a page that already exists with different bytes: without it the generator
refuses, so a live preview cannot be overwritten by accident.

`python3 generate.py --config data/kshema.json` on a clean checkout prints `unchanged` for
`kshema/index.html`: the config and template reproduce the live page byte for byte.

## A config

```json
{
  "slug": "kshema",                     // output folder; the page lands at <slug>/index.html
  "path": "demo/clinic",                // optional: overrides the output folder
  "theme": "healthcare",                // healthcare | interiors | boutique
  "business": {
    "name": "Kshema Specialists Clinic",
    "phone": "+916366625821",           // used for both tel: and wa.me, so it needs a country code
    "phone_display": "+91 63666 25821", // what the call button reads
    "whatsapp_message": "Hi, I would like to book an appointment at ...",
    "prepared": "18 December 2026",     // the date in the preview notice at the top
    "area": "Banashankari, Bengaluru",  // footer line
    "footer_note": "Preview homepage by Ruthvik Vejju, software engineer.",
    "bar_note": "..."                   // optional: replaces the whole preview notice
  },
  "hero":     { "rating": "4.9", "review_count": 106, "rating_label": "Google reviews",
                "headline": "...", "sub": "..." },
  "services": { "eyebrow": "What we offer", "title": "Our services",
                "items": [ { "icon": "tooth", "title": "...", "body": "..." } ] },
  "team":     { "eyebrow": "Meet the team", "title": "Our specialists",
                "items": [ { "name": "Dr. Deepak", "note": "..." } ] },
  "reviews":  { "eyebrow": "In their words", "title": "Patient reviews",
                "source_label": "Google review",
                "items": [ { "text": "..." } ] },
  "visit":    { "title": "Visit us", "address": "...", "hours": "...", "maps_url": "..." }
}
```

- `services.items` takes 3 cards comfortably. Icons available: `tooth`, `child`, `heart`,
  `stethoscope`, `paw`, `leaf`, `book`, `car`, `clock`, `pin`, `sofa`, `ruler`, `palette`, `hanger`,
  `scissors`, `sparkle`.
- `team.items` shows initials instead of a photo, so no real staff photograph is ever used.
- `reviews.items` are quotes from that business's own reviews. A config with an empty `items` list
  and a `note` instead prints the note: that is how the layout samples avoid invented testimonials.
- Every fact on a page comes from the config, and the config comes from the business's own listing.
  Nothing is generated.

## Themes

| theme | for | palette |
| --- | --- | --- |
| `healthcare` | clinics, dental, diagnostics, physio | deep green on warm paper |
| `interiors` | interiors, architecture, furniture | warm brown, low contrast |
| `boutique` | boutiques, salons, tailoring | plum on pale rose |

A theme is a dict of colour tokens in `THEMES` at the top of `generate.py`; add one there and it is
usable by name. The stylesheet is one template shared by all themes, so a change to layout or type
reaches every page.

## What the pages keep

- true single-column stacking below 640px, nothing side by side on a phone
- a top bar with the business name and a Call pill, sticky-free and always reachable
- copy grounded in that business's own reviews
- "Message on WhatsApp" buttons in the hero and again at the bottom
- a compact hours and map card

## verify.py

    python3 verify.py                 # every preview under the repo root
    python3 verify.py --dirs kshema   # one page
    python3 verify.py --self-test     # prove each check fires on a deliberately broken page
    python3 verify.py --json          # machine-readable report

Flags per page: `viewport` (missing or incomplete viewport meta), `links` (a malformed or missing
`tel:` or `wa.me` link, or a call number that differs from the WhatsApp number), `placeholder`
(lorem ipsum, TODO, unfilled name slots, `example.com`), `wording` ("Book on WhatsApp"), `brand`
(the business name missing from the header, or not matching the page title), plus `cta` and `title`.
Exit code 1 if any page fails, so it can gate a commit.

## Adding a business

1. Copy `data/kshema.json`, change the slug, pick a theme, fill in the facts from the listing.
2. `python3 generate.py --config data/<slug>.json`
3. `python3 verify.py --dirs <slug>`
4. Open `<slug>/index.html` on a phone-sized window before sending the link.

Nothing here writes to the site's root `index.html`; that page is hand-written.
