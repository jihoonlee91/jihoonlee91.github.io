"""Generate the full static site (Home / Blog / Publications / CV / Wiki /
Life / paper pages / BibTeX / Atom feed) from papers.json, wiki.json, and
the Markdown posts in posts/.

Run `python generate.py` after editing papers.json (e.g. adding an
official_link/doi, or dropping a PDF into papers/pdfs/) to rebuild the site.
A GitHub Actions workflow (.github/workflows/build.yml) runs this
automatically on every push to main.
"""
import hashlib
import html
import json
import os
import posixpath
import re
from collections import Counter
from urllib.parse import quote, quote_plus, urlparse

import viz

ROOT = os.path.dirname(os.path.abspath(__file__))

with open(os.path.join(ROOT, "style.css"), "rb") as f:
    # Normalize Git's platform-dependent line endings so local Windows
    # previews and the Linux Pages runner produce the same cache key.
    css_bytes = f.read().replace(b"\r\n", b"\n")
    STYLE_VERSION = hashlib.sha256(css_bytes).hexdigest()[:12]

with open(os.path.join(ROOT, "papers.json"), encoding="utf-8") as f:
    DATA = json.load(f)

with open(os.path.join(ROOT, "wiki.json"), encoding="utf-8") as f:
    WIKI_DATA = json.load(f)

# ---- Blog posts --------------------------------------------------------------
# Markdown files in posts/ named YYYY-MM-DD-<slug>.md, each starting with a
# small "key: value" front-matter block (title, summary, tags, math, image,
# draft). Added 2026-11-04: the site had papers and a CV but no writing, so
# nothing showed current engineering thinking to the hiring audience.
POSTS_DIR = os.path.join(ROOT, "posts")


def load_posts():
    posts = []
    if not os.path.isdir(POSTS_DIR):
        return posts
    for name in sorted(os.listdir(POSTS_DIR)):
        if not name.endswith(".md"):
            continue
        name_match = re.match(r"(\d{4}-\d{2}-\d{2})-([a-z0-9-]+)\.md$", name)
        if not name_match:
            raise ValueError(f"posts/{name}: name must be YYYY-MM-DD-lowercase-slug.md")
        with open(os.path.join(POSTS_DIR, name), encoding="utf-8") as f:
            text = f.read().replace("\r\n", "\n")
        fm_match = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
        if not fm_match:
            raise ValueError(f"posts/{name}: missing front matter between --- lines")
        meta = {}
        for line in fm_match.group(1).splitlines():
            if line.strip():
                key, value = line.split(":", 1)
                meta[key.strip()] = value.strip()
        if meta.get("draft", "").lower() == "true":
            continue
        if not meta.get("title"):
            raise ValueError(f"posts/{name}: front matter needs a title")
        posts.append({
            "slug": name_match.group(2),
            "date": meta.get("date") or name_match.group(1),
            "updated": meta.get("updated"),
            "title": meta["title"],
            "summary": meta.get("summary", ""),
            "tags": [t.strip() for t in meta.get("tags", "").split(",") if t.strip()],
            "math": meta.get("math", "").lower() == "true",
            "image": meta.get("image"),
            "body_md": fm_match.group(2),
        })
    posts.sort(key=lambda p: p["date"], reverse=True)
    return posts


POSTS = load_posts()

NON_FINAL_SOURCE_HOSTS = {
    "doi.org",
    "dx.doi.org",
    "fdcl.snu.ac.kr",
    "riss.kr",
    "riss.or.kr",
    "linkinghub.elsevier.com",
    "semanticscholar.org",
    "researchgate.net",
    "scholar.google.com",
}

for paper in DATA["papers"]:
    source_host = urlparse(paper.get("official_link") or "").netloc.lower().removeprefix("www.")
    if source_host in NON_FINAL_SOURCE_HOSTS:
        raise ValueError(
            f'{paper["slug"]}: official_link must be the final publisher or full-text URL, not {source_host}'
        )

SITE_URL = "https://{}.github.io".format(
    DATA["github_url"].rstrip("/").rsplit("/", 1)[-1]
)

CATEGORY_LABELS = {
    "int-journal": "International Journal Articles",
    "domestic-journal": "Domestic Journal Articles",
    "int-conference": "International Conference Papers",
    "domestic-conference": "Domestic Conference Papers",
    "thesis": "Ph.D. Dissertation",
}
CATEGORY_ORDER = ["int-journal", "domestic-journal", "int-conference", "domestic-conference", "thesis"]

# These are intentionally curated rather than extracted from CV prose.  The
# chart combines durable professional focus areas with the publication corpus,
# without promoting incidental resume words such as job titles or workflow
# descriptions.  Scores set visual emphasis; paper-title/abstract frequencies
# are added separately in viz.keyword_chart().
CURATED_RESEARCH_FOCUS = [
    ("Semiconductor AI", 138),
    ("Machine Learning", 124),
    ("Engineering Software", 116),
    ("Aerospace GNC", 112),
    ("UAV Guidance & Control", 108),
    ("Morphing Aircraft", 104),
    ("Optimization", 96),
    ("Industrial AI", 84),
    ("Autonomous Systems", 78),
]

# Citation counts are a point-in-time snapshot rather than live data.  Prefer
# the date stored with that snapshot; the fallback keeps older data files
# renderable until they acquire the field.
CITATION_STATS_UPDATED = (DATA.get("citation_stats") or {}).get("updated") or "Jul 2026"

THEME_INIT_SCRIPT = """<script>
(function () {
  // Saved choice wins; otherwise follow the OS setting. Storage can throw
  // (private mode, blocked site data), so fall back quietly.
  var saved = null;
  try { saved = localStorage.getItem('theme'); } catch (e) {}
  var dark = saved ? saved === 'dark'
    : !!(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
  // The theme-color metas follow the OS; point them at the active theme so
  // the mobile browser bar matches a manual toggle too. The toggle button
  // reports the active theme to screen readers via aria-pressed.
  window.syncThemeColor = function () {
    var isDark = document.documentElement.getAttribute('data-theme') === 'dark';
    var c = isDark ? '#0d1117' : '#ffffff';
    var metas = document.querySelectorAll('meta[name="theme-color"]');
    for (var i = 0; i < metas.length; i++) metas[i].setAttribute('content', c);
    var toggles = document.querySelectorAll('.theme-toggle');
    for (var j = 0; j < toggles.length; j++) toggles[j].setAttribute('aria-pressed', isDark ? 'true' : 'false');
  };
  document.addEventListener('DOMContentLoaded', window.syncThemeColor);
})();
</script>"""

THEME_TOGGLE_SCRIPT = """<script>
function toggleTheme() {
  var html = document.documentElement;
  var next = html.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
  html.setAttribute('data-theme', next);
  try { localStorage.setItem('theme', next); } catch (e) {}
  if (window.syncThemeColor) window.syncThemeColor();
}

function copyTooltipText(button) {
  var panel = button.closest('.copy-tooltip-panel');
  var textNode = panel && panel.querySelector('.copy-tooltip-text');
  var text = textNode ? textNode.textContent : '';
  var label = button.querySelector('.copy-tooltip-button-label');

  function showResult(message, copied) {
    if (label) label.textContent = message;
    button.classList.toggle('is-copied', copied);
    setTimeout(function () {
      if (label) label.textContent = 'Copy';
      button.classList.remove('is-copied');
    }, 1400);
  }

  function fallbackCopy() {
    var textarea = document.createElement('textarea');
    textarea.value = text;
    textarea.setAttribute('readonly', '');
    textarea.style.position = 'fixed';
    textarea.style.opacity = '0';
    document.body.appendChild(textarea);
    textarea.select();
    var copied = document.execCommand('copy');
    textarea.remove();
    return copied;
  }

  if (fallbackCopy()) {
    showResult('Copied', true);
  } else if (navigator.clipboard && window.isSecureContext) {
    navigator.clipboard.writeText(text).then(
      function () { showResult('Copied', true); },
      function () { showResult('Copy failed', false); }
    );
  } else {
    showResult('Copy failed', false);
  }
}

document.addEventListener('click', function (event) {
  var button = event.target.closest('.copy-tooltip-button');
  if (!button) return;
  event.preventDefault();
  copyTooltipText(button);
});
</script>"""


def esc(s):
    return html.escape(s or "", quote=True)


def _venue_with_year(venue, year_display):
    """Combine venue + year for display, without duplicating the year when
    the venue string already ends with it — most conference venues are
    already written as "..., Nov. 2021", so blindly appending "2021" again
    read as "Nov. 2021, 2021"."""
    venue = venue or ""
    if not year_display:
        return venue
    year_str = str(year_display)
    if year_str != "n.d." and re.search(rf"\b{re.escape(year_str)}\b\s*$", venue.strip()):
        return venue
    return f"{venue}, {year_str}" if venue else year_str


def _short_venue_name(paper):
    """Return a compact journal or conference name for related-paper lists."""
    venue = (paper.get("venue") or "").strip()
    category = paper.get("category", "")
    if "conference" in category:
        if ")" in venue:
            return venue[:venue.rfind(")") + 1]
        return venue.split(",", 1)[0]
    if "journal" in category:
        return re.split(r",\s*(?:Vol\.|No\.|pp\.)", venue, maxsplit=1)[0]
    if category == "thesis":
        return venue.split(" (", 1)[0]
    return venue


def secondary_ko(value, class_name="entity-name-ko", tag="div"):
    """Korean secondary names are no longer rendered (owner decision,
    2026-11-04: the audience is US hiring teams, who never read them). The
    *_ko fields stay in papers.json as reference data; this one switch keeps
    the timeline, CV, awards, and collaborator lists English-only."""
    return ""


def esc_mixed(value):
    """Escape text, tagging Korean runs so screen readers don't read them as English."""
    return re.sub(r"[가-힣]+(?: [가-힣]+)*", lambda m: f'<span lang="ko">{m.group(0)}</span>', esc(value))


def split_sub_parent(value, split_char=", "):
    """Split bilingual organization names using the same parent convention."""
    if value and split_char in value:
        return value.rsplit(split_char, 1)
    return (None, value or "")


def paper_display_titles(paper):
    """Return the English-first display title and an optional Korean subtitle.

    Legacy Korean records keep their source-language title in ``title`` and
    their English translation in ``title_en``. English records use ``title``;
    ``title_ko`` supplies a Korean subtitle when one is available (notably for
    the dissertation).
    """
    primary = paper.get("title_en") or paper["title"]
    secondary = paper.get("title_ko") or (paper["title"] if paper.get("title_en") else "")
    return primary, secondary if secondary != primary else ""


def render_common_head(page_path, title, description, base="", image=None, og_type="profile"):
    """Favicon, theme-color, canonical, and Open Graph/Twitter Card tags —
    shared across every page so link previews (Slack/LinkedIn/Twitter) and
    search engines get consistent metadata. See docs/ROADMAP.md."""
    # Home is canonically the bare domain, so search results and link previews
    # show jihoonlee91.github.io/ rather than /index.html.
    url = f"{SITE_URL}/" if page_path == "index.html" else f"{SITE_URL}/{page_path}"
    # Landscape OG/Twitter card (1200x630) — a properly-sized link-preview
    # image, distinct from the portrait profile photo used elsewhere on the
    # site. See docs/ROADMAP.md.
    card_url = f"{SITE_URL}/assets/og-card.png"
    card_w, card_h = 1200, 630
    # Alt text for the preview image, read out by screen readers in apps that
    # show the card (Slack, LinkedIn, X). Describes only what the image shows.
    card_alt = "Jihoon Lee — Personal homepage & CV: Aerospace GNC Researcher → Staff ML Engineer"
    if image and os.path.isfile(os.path.join(ROOT, image)):
        # A paper's own first figure, letterboxed to 1200x630 JPEG (LinkedIn
        # and some chat apps ignore WebP previews).
        card_url = f"{SITE_URL}/{image}"
        card_alt = f"Figure from the paper: {title}"
    tags = [
        f'<link rel="canonical" href="{esc(url)}">',
        # Browsers without SVG icons (and crawlers that fetch /favicon.ico
        # directly, which 404ed) get the same JL mark as 16/32/48px ICO.
        # sizes="32x32" keeps SVG-capable browsers on the SVG.
        f'<link rel="icon" href="{base}favicon.ico" sizes="32x32">',
        f'<link rel="icon" href="{base}favicon.svg" type="image/svg+xml">',
        # iOS ignores SVG icons for "Add to Home Screen" and showed a page
        # screenshot instead; a 180px PNG gives it the same JL mark.
        f'<link rel="apple-touch-icon" href="{base}apple-touch-icon.png">',
        '<meta name="theme-color" content="#0d1117" media="(prefers-color-scheme: dark)">',
        '<meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)">',
        f'<meta property="og:type" content="{og_type}">',
        # Link-preview cards (LinkedIn, Slack, iMessage) show the site name
        # above the title; without it they fall back to the bare hostname.
        f'<meta property="og:site_name" content="{esc(DATA["name"])}">',
        '<meta property="og:locale" content="en_US">',
        f'<meta property="og:title" content="{esc(title)}">',
        f'<meta property="og:description" content="{esc(description)}">',
        f'<meta property="og:url" content="{esc(url)}">',
        f'<meta property="og:image" content="{esc(card_url)}">',
        f'<meta property="og:image:width" content="{card_w}">',
        f'<meta property="og:image:height" content="{card_h}">',
        f'<meta property="og:image:alt" content="{esc(card_alt)}">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{esc(title)}">',
        f'<meta name="twitter:description" content="{esc(description)}">',
        f'<meta name="twitter:image" content="{esc(card_url)}">',
        f'<meta name="twitter:image:alt" content="{esc(card_alt)}">',
    ]
    if POSTS:
        tags.append(f'<link rel="alternate" type="application/atom+xml" title="{esc(DATA["name"])} — Blog" href="{SITE_URL}/feed.xml">')
    return "\n".join(tags)


def render_article_jsonld(p, title, figs):
    """schema.org ScholarlyArticle so search engines can tie each paper page
    to its authors, venue, DOI, and figure."""
    data = {
        "@context": "https://schema.org",
        "@type": "ScholarlyArticle",
        "headline": title[:110],
        "name": title,
        "url": f"{SITE_URL}/papers/{p['slug']}.html",
        "author": [{"@type": "Person", "name": a.strip()} for a in p["authors"].split(",") if a.strip()],
    }
    if p.get("year"):
        data["datePublished"] = str(p["year"])
    if p.get("venue"):
        data["isPartOf"] = {"@type": "PublicationIssue", "name": p["venue"]}
    if p.get("doi"):
        data["identifier"] = {"@type": "PropertyValue", "propertyID": "DOI", "value": p["doi"]}
        data["sameAs"] = f"https://doi.org/{p['doi']}"
    if p.get("abstract"):
        data["abstract"] = p["abstract"] if isinstance(p["abstract"], str) else None
    if figs:
        data["image"] = [f"{SITE_URL}/{f['src']}" for f in figs]
    data = {k: v for k, v in data.items() if v}
    return f'<script type="application/ld+json">{json.dumps(data, ensure_ascii=False)}</script>'


def render_404():
    """GitHub Pages serves /404.html for any missing path, so links are
    root-absolute."""
    html_out = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
{THEME_INIT_SCRIPT}
<title>Page not found - {esc(DATA['name'])}</title>
<meta name="robots" content="noindex">
<link rel="icon" href="/favicon.ico" sizes="32x32">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<meta name="theme-color" content="#0d1117" media="(prefers-color-scheme: dark)">
<meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)">
<link rel="stylesheet" href="/style.css?v={STYLE_VERSION}">
</head>
<body>
  <a class="skip-link" href="#main">Skip to content</a>
  {render_nav("", base="/")}
  <main id="main" class="container not-found">
    <h1>Page not found</h1>
    <p>The page you were looking for doesn&rsquo;t exist or has moved.</p>
    <ul class="not-found-links">
      <li><a href="/">Home</a></li>
      <li><a href="/publications.html">All {len(DATA['papers'])} publications</a></li>
      <li><a href="/cv.html">CV</a></li>
      <li><a href="/life.html">Life</a></li>
    </ul>
  </main>
  {THEME_TOGGLE_SCRIPT}
</body>
</html>
'''
    with open(os.path.join(ROOT, "404.html"), "w", encoding="utf-8") as f:
        f.write(html_out)


def render_person_jsonld():
    """schema.org Person + ProfilePage graph for the homepage only — sameAs
    links are what let Google disambiguate this identity across Scholar/
    ORCID/LinkedIn/GitHub, especially for a common-format Korean name
    spanning two unrelated fields. See docs/ROADMAP.md."""
    # semanticscholar_url is sameAs-only (not a visible button): the author
    # page still carries a few same-name strays, so it helps disambiguation
    # for crawlers without putting a mixed list in front of readers (2026-11-05).
    same_as = [DATA[k] for k in ("scholar_url", "orcid_url", "openreview_url", "semanticscholar_url",
                                 "researchgate_url", "linkedin_url", "github_url") if DATA.get(k)]
    affiliation = DATA.get("affiliation", "")
    org_name, _, job_title = affiliation.partition(" — ")
    person = {
        "@type": "Person",
        "@id": f"{SITE_URL}/#person",
        "name": DATA["name"],
        "url": f"{SITE_URL}/",
        "sameAs": same_as,
    }
    if job_title:
        person["jobTitle"] = job_title
        if org_name:
            person["worksFor"] = {"@type": "Organization", "name": org_name}
    elif affiliation:
        person["jobTitle"] = affiliation
    graph = {
        "@context": "https://schema.org",
        "@graph": [
            person,
            {
                "@type": "ProfilePage",
                "@id": f"{SITE_URL}/#profilepage",
                "url": f"{SITE_URL}/",
                "mainEntity": {"@id": f"{SITE_URL}/#person"},
            },
        ],
    }
    if DATA.get("photo"):
        graph["@graph"][0]["image"] = f"{SITE_URL}/{DATA['photo']}"
    return f'<script type="application/ld+json">{json.dumps(graph, ensure_ascii=False)}</script>'


def has_local_pdf(paper):
    return os.path.isfile(os.path.join(ROOT, paper["pdf"]))


def bibtex_key(paper):
    first_author = paper["authors"].split(",")[0].strip().split(" ")[-1]
    year = paper["year"] or "nd"
    key = re.sub(r"[^A-Za-z0-9]", "", f"{first_author}{year}")
    # a Korean (or otherwise non-Latin) author name strips down to nothing
    # but digits — fall back to the slug so the key stays unique and
    # actually identifies the paper rather than just its year
    if not key or not re.search(r"[A-Za-z]", key):
        return re.sub(r"[^A-Za-z0-9]", "", paper["slug"])
    return key


def parse_venue(venue):
    """Split a free-text venue string into (clean_name, volume, number, pages).

    Venue strings look like "IEEE Access, Vol. 11, pp. 40930-40943" or
    "Sensors, Vol. 23, No. 6, 3075" — pull out the structured bibliographic
    fields BibTeX/reference managers expect instead of leaving them folded
    into one free-text journal/booktitle field.
    """
    volume = number = pages = None
    remainder = venue

    m = re.search(r"\bVol\.?\s*(\d+)", remainder, re.IGNORECASE)
    if m:
        volume = m.group(1)
        remainder = remainder[:m.start()] + remainder[m.end():]

    m = re.search(r"\bNo\.?\s*(\d+)", remainder, re.IGNORECASE)
    if m:
        number = m.group(1)
        remainder = remainder[:m.start()] + remainder[m.end():]

    m = re.search(r"\bpp\.?\s*([\d]+-[\d]+)", remainder, re.IGNORECASE)
    if m:
        pages = m.group(1)
        remainder = remainder[:m.start()] + remainder[m.end():]

    # rebuild from non-empty comma-separated pieces, dropping anything the
    # removals above left blank
    pieces = [piece.strip() for piece in remainder.split(",")]
    pieces = [piece for piece in pieces if piece]

    # a lone trailing number (no "pp." prefix) is an MDPI-style article
    # number, e.g. "Sensors, Vol. 23, No. 6, 3075" -> pages = 3075
    if pieces and not pages and re.fullmatch(r"\d+", pieces[-1]):
        pages = pieces.pop()

    clean = ", ".join(pieces)
    return clean, volume, number, pages


def to_bibtex(paper, key):
    is_article = paper["category"] in ("int-journal", "domestic-journal")
    if paper["category"] == "thesis":
        # The dissertation was exported as @mastersthesis until 2026-11-04.
        entry_type = "phdthesis" if "Ph.D." in (paper.get("venue") or "") else "mastersthesis"
    else:
        entry_type = "article" if is_article else "inproceedings"
    primary_title, secondary_title = paper_display_titles(paper)
    # Only Korean-language papers have an "original" Korean title; the
    # dissertation's title_ko is a translation of an English original.
    if not paper.get("title_en"):
        secondary_title = ""
    lines = [f"@{entry_type}{{{key},"]
    lines.append(f'  title     = {{{primary_title}}},')
    lines.append(f'  author    = {{{paper["authors"].replace(", ", " and ")}}},')
    if paper.get("year"):
        lines.append(f'  year      = {{{paper["year"]}}},')
    if paper.get("venue"):
        clean_venue, volume, number, pages = parse_venue(paper["venue"])
        field = "journal" if is_article else ("school" if entry_type in ("mastersthesis", "phdthesis") else "booktitle")
        lines.append(f'  {field:<9} = {{{clean_venue}}},')
        if volume:
            lines.append(f'  volume    = {{{volume}}},')
        if number:
            lines.append(f'  number    = {{{number}}},')
        if pages:
            lines.append(f'  pages     = {{{pages}}},')
    if paper.get("doi"):
        lines.append(f'  doi       = {{{paper["doi"]}}},')
    if secondary_title:
        lines.append(f'  note      = {{Original Korean title: {secondary_title}}},')
    lines.append("}")
    return "\n".join(lines)


SOCIAL_LINKS = [
    ("scholar_url", "Google Scholar", "scholar"),
    ("orcid_url", "ORCID", "orcid"),
    ("openreview_url", "OpenReview", "openreview"),
    ("researchgate_url", "ResearchGate", "rg"),
    ("linkedin_url", "LinkedIn", "linkedin"),
    ("github_url", "GitHub", "github"),
]

LIFE_SOCIAL_LINKS = [
    ("instagram_url", "Instagram", "instagram"),
    ("facebook_url", "Facebook", "facebook"),
]

# Simplified monochrome brand marks (currentColor-filled, so they follow the
# badge's own text color per theme) rather than a generic circle+initials —
# kept minimal/geometric per-glyph instead of importing an icon font.
_SOCIAL_ICON_PATHS = {
    "scholar": '<path d="M12 2 1 8l11 6 9-4.91V17h2V8L12 2zM5 13.18v4L12 21l7-3.82v-4L12 17l-7-3.82z"/>',
    "orcid": '<circle cx="12" cy="12" r="11" fill="none" stroke="currentColor" stroke-width="1.6"/><circle cx="7.8" cy="7.6" r="1.15"/><rect x="6.9" y="10.2" width="1.8" height="7.4"/><path d="M10.4 10.2h3.6c3 0 4.6 1.7 4.6 3.7s-1.6 3.7-4.6 3.7h-3.6v-7.4zm1.8 1.6v4.2h1.7c2 0 2.9-1 2.9-2.1s-.9-2.1-2.9-2.1h-1.7z"/>',
    "rg": '<rect x="2" y="2" width="20" height="20" rx="4" fill="none" stroke="currentColor" stroke-width="1.6"/><text x="12" y="16" text-anchor="middle" font-size="9" font-weight="700" fill="currentColor">RG</text>',
    "openreview": '<rect x="2" y="2" width="20" height="20" rx="4" fill="none" stroke="currentColor" stroke-width="1.6"/><text x="12" y="16" text-anchor="middle" font-size="9" font-weight="700" fill="currentColor">OR</text>',
    "linkedin": '<path d="M20.45 20.45h-3.55v-5.57c0-1.33-.03-3.04-1.85-3.04-1.86 0-2.14 1.45-2.14 2.94v5.67H9.35V9h3.41v1.56h.05c.48-.9 1.64-1.85 3.37-1.85 3.6 0 4.27 2.37 4.27 5.46v6.28zM5.34 7.43a2.06 2.06 0 1 1 0-4.13 2.06 2.06 0 0 1 0 4.13zM7.12 20.45H3.56V9h3.56v11.45z"/>',
    "github": '<path d="M12 .3a12 12 0 0 0-3.8 23.39c.6.11.82-.26.82-.58l-.01-2.04c-3.34.73-4.04-1.61-4.04-1.61-.55-1.38-1.33-1.75-1.33-1.75-1.09-.74.08-.73.08-.73 1.2.09 1.84 1.24 1.84 1.24 1.07 1.83 2.81 1.3 3.49 1 .11-.78.42-1.3.76-1.6-2.67-.3-5.47-1.33-5.47-5.93 0-1.31.47-2.38 1.24-3.22-.13-.3-.54-1.52.11-3.18 0 0 1-.32 3.3 1.23a11.5 11.5 0 0 1 6 0c2.29-1.55 3.29-1.23 3.29-1.23.65 1.66.24 2.88.12 3.18.77.84 1.23 1.91 1.23 3.22 0 4.61-2.8 5.63-5.48 5.92.43.37.81 1.1.81 2.22l-.01 3.29c0 .32.21.7.82.58A12 12 0 0 0 12 .3z"/>',
    "instagram": '<rect x="2.5" y="2.5" width="19" height="19" rx="5.5" fill="none" stroke="currentColor" stroke-width="1.6"/><circle cx="12" cy="12" r="4.3" fill="none" stroke="currentColor" stroke-width="1.6"/><circle cx="17.4" cy="6.6" r="1.15"/>',
    "facebook": '<path d="M14.1 21v-8h2.68l.4-3.11h-3.08V7.9c0-.9.25-1.51 1.54-1.51h1.64V3.61A22 22 0 0 0 14.85 3.5c-2.36 0-3.97 1.44-3.97 4.08v2.31H8.2V13h2.68v8h3.22z"/>',
    "cv": '<rect x="3" y="2" width="18" height="20" rx="2" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M7 7h10M7 11h10M7 15h6" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>',
}


def _icon_badge(css_class):
    inner = _SOCIAL_ICON_PATHS.get(css_class, "")
    return f'<svg class="social-icon" viewBox="0 0 24 24" width="16" height="16" fill="currentColor" aria-hidden="true">{inner}</svg>'


def render_social_links(extra_class="", links_config=None, include_cv=True):
    links = []
    for key, label, css_class in links_config or SOCIAL_LINKS:
        if DATA.get(key):
            links.append(
                f'<a class="social-btn {css_class}" href="{esc(DATA[key])}" target="_blank" rel="noopener">'
                f'{_icon_badge(css_class)}<span>{label}</span></a>'
            )
    if include_cv and DATA.get("cv_url"):
        links.append(f'<a class="social-btn cv" href="{esc(DATA["cv_url"])}" target="_blank" rel="noopener">{_icon_badge("cv")}<span>CV (PDF)</span></a>')
    return f'<nav class="social-links {extra_class}" aria-label="Profiles and links">{"".join(links)}</nav>'


def render_nav(active, base=""):
    items = [("index.html", "Home")]
    if POSTS:
        items.append(("blog.html", "Blog"))
    items += [("publications.html", "Publications"), ("cv.html", "CV")]
    if WIKI_DATA.get("notes"):
        items.append(("wiki.html", "Wiki"))
    items.append(("life.html", "Life"))
    links = "".join(
        f'<a href="{base}{href}" class="active" aria-current="page">{name}</a>' if name == active
        else f'<a href="{base}{href}" class="">{name}</a>'
        for href, name in items
    )
    return (
        f'<nav class="site-nav" aria-label="Site"><div class="nav-inner">'
        f'<a class="brand" href="{base}index.html">{esc(DATA["name"])}</a>'
        f'<div class="nav-links">{links}</div>'
        f'<button type="button" class="theme-toggle" onclick="toggleTheme()" aria-label="Dark theme" aria-pressed="false" title="Toggle light/dark theme">&#9788;</button>'
        f'</div></nav>'
    )


def render_profile_header():
    photo_html = ""
    if DATA.get("photo") and os.path.isfile(os.path.join(ROOT, DATA["photo"])):
        webp = os.path.splitext(DATA["photo"])[0] + "-320.webp"
        img = f'<img class="profile-photo" src="{esc(DATA["photo"])}" alt="{esc(DATA["name"])}" width="160" height="160" fetchpriority="high">'
        photo_html = (f'<picture><source srcset="{esc(webp)}" type="image/webp">{img}</picture>'
                      if os.path.isfile(os.path.join(ROOT, webp)) else img)

    interests_html = ""
    if DATA.get("interests"):
        tags = "".join(f'<span class="tag">{esc(t)}</span>' for t in DATA["interests"])
        interests_html = f'<p class="interests">{tags}</p>'

    contact_parts = []
    if DATA.get("location"):
        maps_url = f"https://www.google.com/maps/search/?api=1&query={DATA['location'].replace(' ', '+')}"
        contact_parts.append(f'<a href="{esc(maps_url)}" target="_blank" rel="noopener">&#128205; {esc(DATA["location"])}</a>')
    if DATA.get("email"):
        contact_parts.append(f'<a href="mailto:{esc(DATA["email"])}">&#9993; {esc(DATA["email"])}</a>')
    contact_html = f'<p class="contact">{" &middot; ".join(contact_parts)}</p>' if contact_parts else ""

    bio_html = f'<p class="bio">{esc(DATA["bio"])}</p>' if DATA.get("bio") else ""
    stats_html = render_hero_stats()
    identity_tag_html = f'<p class="identity-tag">{esc(DATA["identity_tag"])}</p>' if DATA.get("identity_tag") else ""

    return f'''<section class="hero">
    {photo_html}
    <div class="hero-text">
      <h1>{esc(DATA['name'])}</h1>
      {identity_tag_html}
      {contact_html}
      {bio_html}
      {interests_html}
      {render_social_links()}
      {stats_html}
    </div>
  </section>'''


def render_hero_stats():
    """Four at-a-glance numbers under the hero: paper counts come straight from
    papers.json; citation metrics from the Google Scholar snapshot in
    citation_stats (date shown in the caption)."""
    papers = DATA.get("papers", [])
    stats = DATA.get("citation_stats") or {}
    journals = sum(1 for p in papers if p.get("category") in ("int-journal", "domestic-journal"))
    items = [(str(len(papers)), "Publications", "publications.html"),
             (str(journals), "Journal articles", "publications.html")]
    if stats.get("citations_all") is not None:
        items.append((str(stats["citations_all"]), "Citations", DATA.get("scholar_url")))
    if stats.get("h_index_all") is not None:
        items.append((str(stats["h_index_all"]), "h-index", DATA.get("scholar_url")))
    cells = "".join(
        f'<a class="hero-stat" href="{esc(href)}"{" target=\"_blank\" rel=\"noopener\"" if href and href.startswith("http") else ""}>'
        f'<span class="hero-stat-value">{esc(value)}</span><span class="hero-stat-label">{esc(label)}</span></a>'
        for value, label, href in items
    )
    note = f'<p class="hero-stats-note">Citation metrics: Google Scholar, {esc(CITATION_STATS_UPDATED)}</p>' if stats else ""
    return f'<div class="hero-stats">{cells}</div>{note}'


def _timeline_sort_key(period):
    if "Present" in period:
        return 9999
    years = re.findall(r"\d{4}", period)
    return int(years[-1]) if years else 0


def _combined_period(items):
    """Return the earliest start and latest end across grouped entries."""
    periods = [item.get("period", "") for item in items]

    def start_year(period):
        years = re.findall(r"\d{4}", period)
        return int(years[0]) if years else 9999

    def end_year(period):
        if "Present" in period:
            return 9999
        years = re.findall(r"\d{4}", period)
        return int(years[-1]) if years else 0

    start_period = min(periods, key=start_year)
    end_period = max(periods, key=end_year)
    start = re.split(r"\s+[–—]\s+", start_period, maxsplit=1)[0]
    end = re.split(r"\s+[–—]\s+", end_period, maxsplit=1)[-1]
    return f"{start} – {end}"


def render_side_projects():
    """Live, non-work software projects — evidence of current hands-on
    engineering for the recruiter audience (see CLAUDE.md), distinct from
    the CV page's funded research 'projects'. Reuses the compact paper-list
    styles so it needs no new CSS."""
    items = DATA.get("side_projects") or []
    if not items:
        return ""
    rows = []
    for sp in items:
        links = [f'<a href="{esc(sp["url"])}" target="_blank" rel="noopener">{esc(sp["name"])}</a>']
        sub_bits = [esc(sp.get("description", ""))]
        meta = " · ".join(esc(b) for b in (sp.get("stack"), sp.get("period")) if b)
        repo = sp.get("repo")
        repo_link = f' · <a href="{esc(repo)}" target="_blank" rel="noopener">GitHub</a>' if repo else ""
        rows.append(f'''      <li class="paper-compact">
        {links[0]}
        <span class="paper-sub">{sub_bits[0]}</span>
        <span class="paper-sub">{meta}{repo_link}</span>
      </li>''')
    return f'''<section>
      <h2>Side Projects</h2>
      <ul class="paper-list compact">
{chr(10).join(rows)}
      </ul>
    </section>'''


def render_section_nav(items, extra_class=""):
    links = "".join(f'<a href="#{esc(anchor)}">{esc(label)}</a>' for label, anchor in items)
    grid_class = " section-nav-grid" if len(items) > 6 else ""
    extra = f" {extra_class.strip()}" if extra_class.strip() else ""
    return f'<nav class="section-nav{grid_class}{extra}" aria-label="On this page">{links}</nav>'


def render_timeline():
    entries = []
    work_groups = _group_consecutive_by_parent(DATA.get("experience", []), "organization")
    for g in work_groups:
        if len(g["items"]) == 1:
            sub, e = g["items"][0]
            org = f'{sub}, {g["parent"]}' if sub else g["parent"]
            entries.append({
                "period": e["period"],
                "title": org,
                "title_ko": e.get("organization_ko"),
                "detail": e["position"].split(" — ")[0] if " — " in e["position"] else e["position"],
                "focus": e.get("focus"),
                "url": e.get("url"),
                "kind": "work",
            })
        else:
            combined_period = _combined_period([e for _, e in g["items"]])
            positions = list(dict.fromkeys(e["position"] for _, e in g["items"]))
            _, parent_ko = split_sub_parent(g["items"][0][1].get("organization_ko"))
            subitems = [
                {
                    "period": e["period"],
                    "title": sub or g["parent"],
                    "title_ko": split_sub_parent(e.get("organization_ko"))[0] or e.get("organization_ko"),
                    # Same title in every role is already shown once at the
                    # group level; repeating it on each row is just noise.
                    "detail": e["position"] if len(positions) > 1 else "",
                }
                for sub, e in g["items"]
            ]
            entries.append({
                "period": combined_period,
                "title": g["parent"],
                "title_ko": parent_ko,
                "detail": positions[0] if len(positions) == 1 else f'{len(g["items"])} internal roles',
                "focus": next((e.get("focus") for _, e in g["items"] if e.get("focus")), None),
                "url": next((e.get("url") for _, e in g["items"] if e.get("url")), None),
                "kind": "work",
                "subitems": subitems,
            })
    edu_groups = _group_consecutive_by_parent(DATA.get("education", []), "school", split_char="\x00")
    for g in edu_groups:
        if len(g["items"]) == 1:
            _, e = g["items"][0]
            entries.append({
                "period": e["period"],
                "title": g["parent"],
                "title_ko": e.get("school_ko"),
                "detail": e["degree"].split(" — ")[0],
                "detail_ko": e.get("degree_ko"),
                "focus": e.get("focus"),
                "url": e.get("url"),
                "kind": "education",
            })
        else:
            combined_period = _combined_period([e for _, e in g["items"]])
            subitems = [
                {
                    "period": e["period"],
                    "title": e["degree"].split(" — ")[0],
                    "title_ko": e.get("degree_ko"),
                    "detail": e["degree"].split(" — ", 1)[1] if " — " in e["degree"] else "",
                }
                for _, e in g["items"]
            ]
            entries.append({
                "period": combined_period,
                "title": g["parent"],
                "title_ko": g["items"][0][1].get("school_ko"),
                "detail": f'{len(g["items"])} degrees',
                "focus": next((e.get("focus") for _, e in g["items"] if e.get("focus")), None),
                "url": next((e.get("url") for _, e in g["items"] if e.get("url")), None),
                "kind": "education",
                "subitems": subitems,
            })
    # A grad-school stint (PhD research) and its lab affiliation (work
    # experience) can share the exact same period and university — that's
    # one life event, not two, so merge them into a single timeline entry
    # rather than showing two overlapping dots for the same years.
    by_period = {}
    for e in entries:
        by_period.setdefault(e["period"], []).append(e)
    merged_entries = []
    skip_ids = set()
    for period, group in by_period.items():
        work = next((e for e in group if e["kind"] == "work" and "Seoul National University" in e["title"] and not e.get("subitems")), None)
        edu = next((e for e in group if e["kind"] == "education" and e["title"] == "Seoul National University" and not e.get("subitems")), None)
        if work and edu:
            advisor_match = re.search(r"Advisor: ([^,)]+)", next(iter(DATA["education"]), {}).get("degree", ""))
            dissertation_match = None
            education_item = None
            for ed in DATA["education"]:
                if ed["school"] == "Seoul National University" and ed["period"] == period:
                    education_item = ed
                    advisor_match = re.search(r"Advisor: ([^,)]+)", ed["degree"])
                    dissertation_match = re.search(r'Dissertation: "([^"]+)"', ed["degree"])
                    break
            advisor = f" — Advisor: {advisor_match.group(1)}" if advisor_match else ""
            lab_name = work["title"].split(", ", 1)[0]
            lab_name_ko = split_sub_parent(work.get("title_ko"))[0]
            advisor_name = advisor_match.group(1).removeprefix("Prof. ") if advisor_match else ""
            advisor_ko = DATA.get("collaborator_names_ko", {}).get(advisor_name, "")
            detail_ko_parts = [edu.get("detail_ko"), lab_name_ko, f"지도교수: {advisor_ko}" if advisor_ko else ""]
            merged_entries.append({
                "period": period,
                "title": edu["title"],
                "title_ko": edu.get("title_ko"),
                "detail": f'{edu["detail"]} · {lab_name}{advisor}',
                "detail_html": (
                    f'{esc(edu["detail"])} &middot; '
                    f'<a href="{esc(work["url"])}" target="_blank" rel="noopener">{esc(lab_name)}</a>'
                    f'{esc(advisor)}'
                ) if work.get("url") else None,
                "dissertation_title": dissertation_match.group(1) if dissertation_match else None,
                "dissertation_url": education_item.get("url") if education_item else None,
                "detail_ko": " · ".join(part for part in detail_ko_parts if part),
                "focus": edu.get("focus") or work.get("focus"),
                "url": work.get("url") or edu.get("url"),
                "kind": "education",
            })
            skip_ids.add(id(work))
            skip_ids.add(id(edu))
    entries = [e for e in entries if id(e) not in skip_ids] + merged_entries
    entries.sort(key=lambda e: _timeline_sort_key(e["period"]), reverse=True)

    if not entries:
        return ""

    rows = []
    for e in entries:
        title = f'<a href="{esc(e["url"])}" target="_blank" rel="noopener">{esc(e["title"])}</a>' if e.get("url") else esc(e["title"])
        title_ko = secondary_ko(e.get("title_ko"), "timeline-title-ko")
        detail_ko = secondary_ko(e.get("detail_ko"), "timeline-detail-ko")
        dissertation_html = ""
        if e.get("dissertation_title"):
            dissertation_title = esc(e["dissertation_title"])
            if e.get("dissertation_url"):
                dissertation_title = (
                    f'<a href="{esc(e["dissertation_url"])}" target="_blank" rel="noopener">'
                    f'{dissertation_title}</a>'
                )
            dissertation_html = f'<div class="timeline-dissertation"><span>Dissertation</span>{dissertation_title}</div>'
        focus_html = f'<div class="timeline-focus"><span>Focus</span>{esc(e["focus"])}</div>' if e.get("focus") else ""
        subitems_html = ""
        if e.get("subitems"):
            sub_rows = "".join(f'''        <li class="timeline-subitem">
          <span class="timeline-subitem-period">{esc(s['period'])}</span>
          <span class="timeline-subitem-title">{esc(s['title'])}</span>
          {secondary_ko(s.get('title_ko'), 'timeline-subitem-title-ko')}
          {f'<span class="timeline-subitem-detail">{esc(s["detail"])}</span>' if s['detail'] else ''}
        </li>''' for s in e["subitems"])
            subitems_html = f'<ul class="timeline-subitems">{sub_rows}</ul>'
        rows.append(f'''      <li class="timeline-item timeline-{e['kind']}">
        <div class="timeline-period">{esc(e['period'])}</div>
        <div class="timeline-body">
          <div class="timeline-title">{title}</div>
          {title_ko}
          <div class="timeline-detail">{e.get('detail_html') or esc(e['detail'])}</div>
          {detail_ko}
          {dissertation_html}
          {focus_html}
          {subitems_html}
        </div>
      </li>''')

    return f'''<section id="timeline">
      <h2>Timeline</h2>
      <ul class="timeline">
{chr(10).join(rows)}
      </ul>
    </section>'''


def _venue_short(p):
    v = p.get("venue") or ""
    for key, short in (("Transactions on Aerospace and Electronic", "IEEE TAES"), ("IEEE Access", "IEEE Access"),
                       ("SciTech", "AIAA SciTech"), ("Sensors", "Sensors")):
        if key in v:
            return f"{short} {p.get('year') or ''}".strip()
    return str(p.get("year") or "")


def render_index():
    top_papers = sorted(DATA["papers"], key=lambda p: -(p["citations"] or 0))[:5]
    rows = []
    for p in top_papers:
        year = p["year"] if p.get("year") else "n.d."
        primary_title, _ = paper_display_titles(p)
        if paper_figures(p):
            thumb = render_thumb_stack(p)
        else:
            # No clean figure source yet: a neutral plate with the venue short name keeps the column aligned.
            thumb = f'<span class="thumb-placeholder">{esc(_venue_short(p))}</span>'
        rows.append(f'''      <li class="paper-compact has-thumb">
        <a class="home-thumb" href="papers/{esc(p['slug'])}.html" tabindex="-1" aria-hidden="true">{thumb}</a>
        <div class="home-paper-text">
          <a href="papers/{esc(p['slug'])}.html">{esc(primary_title)}</a>
          <span class="paper-sub">{esc(_venue_with_year(p['venue'], year))}{in_korean_note(p)} &middot; {p['citations']} citations</span>
        </div>
      </li>''')

    html_out = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
{THEME_INIT_SCRIPT}
<title>{esc(DATA['name'])} — {esc(DATA.get('identity_tag', ''))}</title>
<meta name="description" content="{esc(DATA['name'])} - {esc(DATA.get('tagline', ''))}">
{render_common_head('index.html', DATA['name'], DATA.get('tagline', ''))}
{render_person_jsonld()}
<link rel="stylesheet" href="style.css?v={STYLE_VERSION}">
</head>
<body>
  <a class="skip-link" href="#main">Skip to content</a>
  {render_nav("Home")}
  <main id="main" class="container">
    {render_profile_header()}

    <div class="home-grid">
      <div class="home-panel">
        {render_timeline()}
      </div>
      <div class="home-panel">
        {render_side_projects()}
        {render_latest_posts()}
        <section id="highlights">
          <div class="section-head">
            <h2>Highlighted Publications</h2>
            <a class="see-all" href="publications.html">View all {len(DATA['papers'])} publications &rarr;</a>
          </div>
          <ul class="paper-list compact">
{chr(10).join(rows)}
          </ul>
        </section>
      </div>
    </div>
  </main>
  <footer class="site-footer">
    <p>&copy; {esc(DATA['name'])}. Built with a <a href="{esc(DATA['github_url'])}/{esc(DATA['github_url'].rstrip('/').rsplit('/', 1)[-1])}.github.io" target="_blank" rel="noopener">static site generator</a>. Full BibTeX: <a href="bibtex/all.bib" target="_blank" rel="noopener">bibtex/all.bib</a></p>
  </footer>
  {THEME_TOGGLE_SCRIPT}
</body>
</html>
'''
    with open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8") as f:
        f.write(html_out)


def publication_source_label(url):
    """Name the actual publication source instead of calling every index an official link."""
    host = urlparse(url).netloc.lower().removeprefix("www.")
    source_labels = {
        "dbpia.co.kr": "DBpia",
        "dcollection.snu.ac.kr": "SNU Repository",
        "icas.org": "ICAS Archive",
        "ipnt.or.kr": "IPNT Proceedings",
        "ieeexplore.ieee.org": "IEEE Xplore",
        "arc.aiaa.org": "AIAA ARC",
        "journals.sagepub.com": "SAGE Journals",
        "sciencedirect.com": "ScienceDirect",
        "mdpi.com": "MDPI",
        "link.springer.com": "SpringerLink",
        "eucass.eu": "EUCASS",
        "sase.or.kr": "SASE Proceedings",
        "search.informit.org": "Informit",
    }
    return source_labels.get(host, host or "Publisher Page")


COPY_ICON_SVG = '''<svg class="copy-tooltip-icon" viewBox="0 0 24 24" aria-hidden="true">
  <rect x="8" y="8" width="11" height="11" rx="2"></rect>
  <path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"></path>
</svg>'''


def copyable_badge(label, href, badge_class, copy_text):
    """A normal link badge with an interactive, selectable copy panel."""
    return (
        '<span class="copy-tooltip-wrap">'
        f'<a class="badge {badge_class}" href="{esc(href)}" target="_blank" rel="noopener">{esc(label)}</a>'
        f'<span class="copy-tooltip-panel" role="group" aria-label="{esc(label)} copy panel">'
        f'<code class="copy-tooltip-text">{esc(copy_text)}</code>'
        '<button class="copy-tooltip-button" type="button" '
        f'aria-label="Copy {esc(label)} to clipboard" title="Copy to clipboard">'
        f'{COPY_ICON_SVG}<span class="copy-tooltip-button-label">Copy</span></button>'
        '</span></span>'
    )


def link_badges(p, base="papers/pdfs/", paper_page=False):
    """Render publication-source, self-hosted PDF, and BibTeX badges."""
    official = p.get("official_link")
    local_pdf = has_local_pdf(p)
    badges = []
    if official:
        label = publication_source_label(official)
        badges.append(copyable_badge(label, official, "badge-official", official))
    if local_pdf:
        pdf_path = ("../" if paper_page else "") + p["pdf"]
        pdf_url = f'{SITE_URL}/{p["pdf"]}'
        badges.append(copyable_badge("Author PDF", pdf_path, "badge-preprint", pdf_url))
    if not official and not local_pdf:
        badges.append('<span class="badge badge-pending">No Public Link Yet</span>')
    if p.get("doi"):
        doi_url = f'https://doi.org/{p["doi"]}'
        badges.append(copyable_badge(f'DOI: {p["doi"]}', doi_url, "badge-doi", doi_url))
    # Public code for the paper (papers.json "code": [{"label", "url"}]) — added
    # 2026-11-05 so readers of a paper page reach the repo directly; before this
    # the repos linked to the papers but not the other way round.
    # Optional "kind" (default "Code") names non-code repos honestly, e.g. a
    # LaTeX design document: "Design doc: LQR and NDI, LaTeX".
    for c in p.get("code") or []:
        badges.append(copyable_badge(f'{c.get("kind", "Code")}: {c["label"]}', c["url"], "badge-code", c["url"]))
    bib_path = ("../" if paper_page else "") + f'bibtex/{p["slug"]}.bib'
    bib_preview = to_bibtex(p, bibtex_key(p))
    badges.append(copyable_badge("BibTeX", bib_path, "badge-bibtex", bib_preview))
    return "".join(badges)


def _abstract_paragraphs(text):
    """Render blank-line-separated source paragraphs."""
    return "".join(f"<p>{esc(para.strip())}</p>" for para in text.split("\n\n") if para.strip())


def _render_abstract_body(p):
    """English abstract only. Korean abstracts (abstract_ko) stay in
    papers.json but are not rendered since 2026-11-04 (English-only site)."""
    return _abstract_paragraphs(p.get("abstract", ""))


def in_korean_note(p):
    """Korean-language papers keep their record (title_en is the translation);
    a short marker tells English readers the full text is in Korean."""
    return " &middot; in Korean" if p.get("title_en") else ""


def paper_figures(p):
    """Figures cropped from the paper itself, each {"src", "caption"} with the
    caption copied verbatim from the paper. Missing files are skipped."""
    return [f for f in p.get("figures") or [] if os.path.isfile(os.path.join(ROOT, f["src"]))]


def _thumb_src(src):
    """360 px copy under assets/figures/thumbs/ for list thumbnails (the full
    1200 px figure is only loaded on the paper page)."""
    # posixpath: this is a URL, so it must use "/" even when built on Windows
    thumb = posixpath.join(posixpath.dirname(src), "thumbs", posixpath.basename(src))
    return thumb if os.path.isfile(os.path.join(ROOT, thumb)) else src


def render_thumb_stack(p, base=""):
    """Thumbnail: the paper's figures cross-fading in turn (static first figure
    when the viewer prefers reduced motion)."""
    figs = paper_figures(p)[:3]
    imgs = []
    for f in figs:
        src = _thumb_src(f["src"])
        w, h = _figure_size(src)
        imgs.append(f'<img src="{base}{esc(src)}" alt="" width="{w}" height="{h}" loading="lazy" decoding="async">')
    return f'<span class="thumb-stack n{len(figs)}">{"".join(imgs)}</span>'


def _figure_size(path):
    """(width, height) of a WebP/PNG so <img> reserves space (no layout shift)."""
    with open(os.path.join(ROOT, path), "rb") as f:
        head = f.read(64)
    if head[:4] == b"RIFF" and head[12:16] == b"VP8 ":
        return int.from_bytes(head[26:28], "little") & 0x3FFF, int.from_bytes(head[28:30], "little") & 0x3FFF
    if head[:4] == b"RIFF" and head[12:16] == b"VP8L":
        bits = int.from_bytes(head[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if head[:4] == b"RIFF" and head[12:16] == b"VP8X":
        return int.from_bytes(head[24:27], "little") + 1, int.from_bytes(head[27:30], "little") + 1
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    return 4, 3


def _render_paper_item(p, i):
    year = p["year"] if p.get("year") else "n.d."
    primary_title, _ = paper_display_titles(p)
    abstract_html = (
        f'<details class="paper-abstract-toggle"><summary>Abstract</summary>{_render_abstract_body(p)}</details>'
        if p.get("abstract") else ""
    )
    thumb_html = ""
    if paper_figures(p):
        thumb_html = (f'<a class="paper-thumb" href="papers/{esc(p["slug"])}.html" tabindex="-1" aria-hidden="true">'
                      f'{render_thumb_stack(p)}</a>')
    return f'''        <li class="paper{' has-figure' if thumb_html else ''}">
          {thumb_html}
          <div class="paper-title"><span class="paper-index">{i}.</span> <a href="papers/{esc(p['slug'])}.html">{esc(primary_title)}</a></div>
          <div class="paper-meta">{esc(p['authors'])}</div>
          <div class="paper-venue">{esc(_venue_with_year(p['venue'], year))}{in_korean_note(p)}{f" &middot; {p['citations']} citations" if p['citations'] else ""}</div>
          {abstract_html}
          <div class="paper-badges">{link_badges(p)}</div>
        </li>'''


def _render_grouped_sections(groups, order, css_class="pub-category"):
    sections = []
    for key in order:
        papers = groups.get(key) or []
        if not papers:
            continue
        papers = sorted(papers, key=lambda p: -(p["year"] or 0))
        items = [_render_paper_item(p, i) for i, p in enumerate(papers, 1)]
        sections.append(f'''    <section class="{css_class}">
      <h2>{esc(key)} <span class="count">({len(papers)})</span></h2>
      <ul class="paper-list">
{chr(10).join(items)}
      </ul>
    </section>''')
    return "\n".join(sections)


THEME_ORDER = [
    "Morphing-Wing Aircraft Control",
    "Dynamic Soaring & Learning-Based Control",
    "Autonomous Carrier Landing & Guidance",
    "Target Tracking & Sensing",
    "Path Planning for Search & Rescue",
    "UAV Pitch-Hold Control for Mine Detection",
    "Satellite & Lunar Orbiter GNC",
]

VIEW_TOGGLE_SCRIPT = """<script>
function setPubView(view) {
  document.getElementById('view-category').style.display = view === 'category' ? '' : 'none';
  document.getElementById('view-theme').style.display = view === 'theme' ? '' : 'none';
  document.querySelectorAll('.view-toggle-btn').forEach(function (b) {
    var isActive = b.dataset.view === view;
    b.classList.toggle('active', isActive);
    b.setAttribute('aria-pressed', isActive ? 'true' : 'false');
  });
}
</script>"""


PUBLICATION_UX_SCRIPT = """<script>
(function () {
  var insights = document.getElementById('insights');
  var compactLayout = window.matchMedia('(max-width: 900px)');

  // First-load state is set inline right after <summary>: doing it here, at the
  // end of the page, collapsed the open panel after first paint on phones and
  // jumped the list up (Lighthouse CLS 0.345, 2026-10-31).
  function syncInsights(e) {
    if (insights) insights.open = !e.matches;
  }

  if (compactLayout.addEventListener) {
    compactLayout.addEventListener('change', syncInsights);
  } else if (compactLayout.addListener) {
    compactLayout.addListener(syncInsights);
  }

  var browse = document.getElementById('browse');
  if (!browse) return;

  function alignBrowse(focus, behavior) {
    browse.scrollIntoView({block: 'start', behavior: behavior || 'auto'});
    if (focus) browse.focus({preventScroll: true});
  }

  function settleBrowse(focus, smooth) {
    var behavior = smooth && !window.matchMedia('(prefers-reduced-motion: reduce)').matches
      ? 'smooth'
      : 'auto';
    window.requestAnimationFrame(function () {
      window.requestAnimationFrame(function () {
        alignBrowse(false, behavior);
      });
    });
    window.setTimeout(function () { alignBrowse(focus, 'auto'); }, 360);
  }

  document.querySelectorAll('a[href="#browse"]').forEach(function (link) {
    link.addEventListener('click', function (event) {
      event.preventDefault();
      if (window.location.hash !== '#browse') {
        window.history.pushState(null, '', '#browse');
      }
      settleBrowse(true, true);
    });
  });

  window.addEventListener('hashchange', function () {
    if (window.location.hash === '#browse') settleBrowse(true, false);
  });
  window.addEventListener('load', function () {
    if (window.location.hash === '#browse') settleBrowse(false, false);
  });
  if (window.location.hash === '#browse') settleBrowse(false, false);
})();
</script>"""


def render_publications():
    by_category = {c: [] for c in CATEGORY_ORDER}
    by_theme = {t: [] for t in THEME_ORDER}
    for p in DATA["papers"]:
        by_category.setdefault(p["category"], []).append(p)
        by_theme.setdefault(p.get("theme") or "Other", []).append(p)

    category_labels_map = {c: CATEGORY_LABELS[c] for c in CATEGORY_ORDER}
    category_sections = _render_grouped_sections(
        {category_labels_map[c]: papers for c, papers in by_category.items()},
        [category_labels_map[c] for c in CATEGORY_ORDER],
    )
    theme_sections = _render_grouped_sections(by_theme, THEME_ORDER + ["Other"], css_class="pub-category pub-theme")
    pending_legend = (
        '<span class="badge badge-pending">No Public Link Yet</span> not available'
        if any(not p.get("official_link") and not has_local_pdf(p) for p in DATA["papers"])
        else ""
    )

    html_out = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
{THEME_INIT_SCRIPT}
<title>Publications - {esc(DATA['name'])}</title>
<meta name="description" content="Full publication list of {esc(DATA['name'])} (Journal / International Conference / Domestic Conference / Ph.D. Dissertation)">
{render_common_head('publications.html', f"Publications - {DATA['name']}", f"{len(DATA['papers'])} publications by {DATA['name']} — journal articles, conference papers, and PhD dissertation.")}
<link rel="stylesheet" href="style.css?v={STYLE_VERSION}">
</head>
<body>
  <a class="skip-link" href="#main">Skip to content</a>
  {render_nav("Publications")}
  <main id="main" class="container">
    <header class="page-header">
      <h1>Publications</h1>
      <p class="page-intro">{len(DATA['papers'])} publications total &middot; a unified list combining Google Scholar records with additional entries. Also available on my <a href="{esc(DATA['scholar_url'])}" target="_blank" rel="noopener">Google Scholar profile</a>.</p>
    </header>
    {render_section_nav([("Insights", "insights"), ("Browse publications", "browse")], "publication-section-nav")}
    <div class="publication-quick-actions">
      <a class="browse-publications-cta" href="#browse">
        <span>Browse publications</span>
        <span>{len(DATA['papers'])} papers &darr;</span>
      </a>
    </div>
    <details class="publication-insights" id="insights" open>
      <summary class="insights-summary">
        <h2 class="insights-title">Publication insights</h2>
        <small>Year, venues, citations, and research focus</small>
      </summary>
      <script>document.getElementById('insights').open = !window.matchMedia('(max-width: 900px)').matches;</script>
      <div class="viz-dashboard">
        {viz.year_category_chart(DATA['papers'])}
        {viz.venue_statistics(DATA['papers'])}
        {viz.citation_year_chart(DATA.get('citation_stats') or {}, updated_label=CITATION_STATS_UPDATED)}
        {viz.scholar_index_table(DATA.get('citation_stats') or {}, updated_label=CITATION_STATS_UPDATED)}
        {viz.keyword_chart(DATA['papers'], curated_terms=CURATED_RESEARCH_FOCUS)}
      </div>
    </details>
    <div class="publication-toolbar" id="browse" tabindex="-1">
      <div class="legend">
        <span class="badge badge-official">Publication Source</span> Publisher or scholarly record
        <span class="badge badge-preprint">Author PDF</span> self-hosted author copy
        {pending_legend}
      </div>
      <div class="view-control">
        <span class="view-toggle-label">View publications by</span>
        <div class="view-toggle" role="group" aria-label="Group publications by">
          <button type="button" class="view-toggle-btn active" data-view="category" aria-pressed="true" onclick="setPubView('category')">Category</button>
          <button type="button" class="view-toggle-btn" data-view="theme" aria-pressed="false" onclick="setPubView('theme')">Research Theme</button>
        </div>
      </div>
    </div>
    <div id="view-category">
{category_sections}
    </div>
    <div id="view-theme" style="display:none">
{theme_sections}
    </div>
  </main>
  <footer class="site-footer">
    <p>Full BibTeX: <a href="bibtex/all.bib" target="_blank" rel="noopener">bibtex/all.bib</a></p>
  </footer>
  {THEME_TOGGLE_SCRIPT}
  {VIEW_TOGGLE_SCRIPT}
  {PUBLICATION_UX_SCRIPT}
</body>
</html>
'''
    with open(os.path.join(ROOT, "publications.html"), "w", encoding="utf-8") as f:
        f.write(html_out)


def render_projects_section(projects):
    """Renders each project, which can also point at the
    publications it produced by slug (related_papers) or by research theme
    (related_themes), connecting each funded project to its research record."""
    if not projects:
        return '<section><h2>Projects</h2><p class="pending">Nothing added yet.</p></section>'
    papers_by_slug = {p["slug"]: p for p in DATA.get("papers", [])}
    rows = []
    for proj in projects:
        title = esc(proj.get("title", ""))
        if proj.get("url"):
            title = f'<a href="{esc(proj["url"])}" target="_blank" rel="noopener">{title}</a>'
        # English-only since 2026-11-04: title_ko / sponsor_ko / collaborators_ko
        # stay in papers.json as reference data but are not rendered.
        sponsor = f'<div class="project-sponsor">{esc(proj["sponsor"])}</div>' if proj.get("sponsor") else ""
        line = (
            '<li class="project-entry">'
            f'<div class="project-heading"><div class="project-title-en" lang="en">{title}</div>'
            f'{sponsor}'
            f'<span class="project-period">{esc(proj.get("period", ""))}</span></div>'
        )
        collaborators = proj.get("collaborators") or []
        if collaborators:
            names = ", ".join(esc(name) for name in collaborators)
            line += f'<div class="project-collaborators"><strong>Primary collaborators:</strong> {names}</div>'
        slugs = list(proj.get("related_papers") or [])
        themes = set(proj.get("related_themes") or [])
        if themes:
            themed_papers = sorted(
                (p for p in DATA.get("papers", []) if p.get("theme") in themes),
                key=lambda p: (-(p.get("year") or 0), (p.get("title_en") or p["title"]).lower()),
            )
            slugs.extend(p["slug"] for p in themed_papers if p["slug"] not in slugs)
        links = []
        for slug in slugs:
            p = papers_by_slug.get(slug)
            if not p:
                continue
            primary_title, _ = paper_display_titles(p)
            venue_name = _short_venue_name(p)
            venue_html = f' <span class="related-publication-venue">&mdash; {esc(venue_name)}</span>' if venue_name else ""
            links.append(f'<a href="papers/{esc(slug)}.html">{esc(primary_title)} ({p["year"]})</a>{venue_html}')
        if links:
            label = "Selected related publications" if proj.get("related_note") else "Related publications"
            note = f' <em>({esc(proj["related_note"])})</em>' if proj.get("related_note") else ""
            related_items = "".join(f'<li>{link}</li>' for link in links)
            line += f'<div class="related-label">{label}{note}</div><ol class="related-publications">{related_items}</ol>'
        line += "</li>"
        rows.append(line)
    return f'''<section>
    <h2>Projects</h2>
    <ul class="plain-list">
      {"".join(rows)}
    </ul>
  </section>'''


def _group_consecutive_by_parent(items, name_field, split_char=", "):
    """Group consecutive items whose name_field shares a common trailing
    ", Parent" segment (e.g. "Research Group, Parent Organization"),
    so multiple roles/degrees at the same org render under one header
    instead of repeating the parent name on every row."""
    groups = []
    for item in items:
        name = item.get(name_field, "")
        if split_char in name:
            sub, parent = name.rsplit(split_char, 1)
        else:
            sub, parent = None, name
        if groups and groups[-1]["parent"] == parent:
            groups[-1]["items"].append((sub, item))
        else:
            groups.append({"parent": parent, "items": [(sub, item)]})
    return groups


def render_experience_section(items):
    if not items:
        return '<section><h2>Experience</h2><p class="pending">Nothing added yet.</p></section>'

    def render_focus(item):
        return f'<div class="experience-focus"><span>Focus</span>{esc(item["focus"])}</div>' if item.get("focus") else ""

    def render_role(sub, item, show_focus=True):
        role_title = esc(sub or item.get("position", ""))
        position = esc(item.get("position", "")) if sub else ""
        header = f'<div class="experience-role-head"><strong>{role_title}</strong><span>{esc(item.get("period", ""))}</span></div>'
        sub_ko, parent_ko = split_sub_parent(item.get("organization_ko"))
        role_ko = secondary_ko(sub_ko if sub else (parent_ko or sub_ko), "experience-name-ko")
        position_html = f'<div class="experience-position">{position}</div>' if position else ""
        focus_html = render_focus(item) if show_focus else ""
        highlights = item.get("highlights")
        if highlights:
            bullets = "".join(f"<li>{esc(h)}</li>" for h in highlights)
            return f'<li class="experience-role">{header}{role_ko}{position_html}{focus_html}<ul class="experience-highlights">{bullets}</ul></li>'
        return f'<li class="experience-role">{header}{role_ko}{position_html}{focus_html}</li>'

    groups = _group_consecutive_by_parent(items, "organization")
    rows = []
    for g in groups:
        if len(g["items"]) == 1:
            sub, item = g["items"][0]
            org = f'{sub}, {g["parent"]}' if sub else g["parent"]
            org_html = f'<a href="{esc(item["url"])}" target="_blank" rel="noopener">{esc(org)}</a>' if item.get("url") else esc(org)
            org_ko = secondary_ko(item.get("organization_ko"), "experience-name-ko")
            highlights = "".join(f"<li>{esc(h)}</li>" for h in item.get("highlights") or [])
            highlights_html = f'<ul class="experience-highlights">{highlights}</ul>' if highlights else ""
            rows.append(f'''<li class="experience-entry">
              <div class="experience-role-head"><strong>{org_html}</strong><span>{esc(item.get("period", ""))}</span></div>
              {org_ko}
              <div class="experience-position">{esc(item.get("position", ""))}</div>
              {render_focus(item)}
              {highlights_html}
            </li>''')
        else:
            focuses = list(dict.fromkeys(item.get("focus") for _, item in g["items"] if item.get("focus")))
            group_focus = f'<div class="experience-focus"><span>Focus</span>{esc(focuses[0])}</div>' if len(focuses) == 1 else ""
            _, company_ko = split_sub_parent(g["items"][0][1].get("organization_ko"))
            company_ko_html = secondary_ko(company_ko, "experience-company-ko")
            sub_rows = "".join(render_role(sub, item, show_focus=len(focuses) != 1) for sub, item in g["items"])
            rows.append(f'<li class="experience-group"><div class="experience-company">{esc(g["parent"])}</div>{company_ko_html}{group_focus}<ul class="experience-roles">{sub_rows}</ul></li>')

    return f'''<section>
    <h2>Experience</h2>
    <ul class="plain-list">
      {"".join(rows)}
    </ul>
  </section>'''


def render_awards_section():
    awards = DATA.get("awards") or []
    if not awards:
        return ""
    items = "".join(
        f'<li><strong>{esc(a["title"])}</strong>{secondary_ko(a.get("title_ko"), "award-title-ko")}<br>{esc(a.get("detail", ""))}</li>'
        for a in awards
    )
    return f'<section><h2>Awards</h2><ul class="plain-list">{items}</ul></section>'


def render_skills_section():
    skills = DATA.get("skills") or {}
    if not skills:
        return ""
    rows = "".join(
        f'<div class="skill-row"><span class="skill-cat">{esc(cat)}</span><span class="skill-items">{esc(", ".join(items))}</span></div>'
        for cat, items in skills.items()
    )
    return f'<section><h2>Skills</h2><div class="skill-table">{rows}</div></section>'


OWN_NAME_VARIANTS = {"jihoon lee", "j lee", "이지훈", "jihoon", "jh lee"}


def render_collaborators_section(min_count=4, top_n=10):
    counter = Counter()
    for p in DATA["papers"]:
        for a in p["authors"].split(","):
            name = a.strip()
            if name and name.lower() not in OWN_NAME_VARIANTS:
                counter[name] += 1

    affiliations = DATA.get("collaborator_affiliations", {})
    frequent = [(name, count) for name, count in counter.most_common() if count >= min_count][:top_n]
    if not frequent:
        return ""

    rows = []
    names_ko = DATA.get("collaborator_names_ko", {})
    for name, count in frequent:
        affil = affiliations.get(name, "")
        detail = f"{esc(affil)} &middot; {count} co-authored papers" if affil else f"{count} co-authored papers"
        rows.append(f'<li><strong>{esc(name)}</strong>{secondary_ko(names_ko.get(name), "collaborator-name-ko", "span")}<br>{detail}</li>')

    return f'''<section>
    <h2>Frequent Collaborators</h2>
    <p class="page-intro">Co-authors on {min_count}+ publications together, out of {sum(1 for _ in DATA["papers"])} total.</p>
    <ul class="plain-list">{"".join(rows)}</ul>
  </section>'''


def render_education_section(items):
    if not items:
        return '<section><h2>Education</h2><p class="pending">Nothing added yet.</p></section>'

    groups = _group_consecutive_by_parent(items, "school", split_char="\x00")  # school has no built-in "Sub, Parent" split

    def _split_degree(item, link_degree=True):
        """Split off the (department/lab/advisor/thesis) tail from the short
        degree title, so a long single-line entry doesn't turn into a
        wall-of-text link — the tail renders as a separate muted line."""
        primary, _, detail = item.get("degree", "").partition(" — ")
        primary_html = esc(primary)
        if link_degree and item.get("url"):
            primary_html = f'<a href="{esc(item["url"])}" target="_blank" rel="noopener">{primary_html}</a>'
        if detail and item.get("url") and "Dissertation: " in detail:
            detail_lead, dissertation_title = detail.split("Dissertation: ", 1)
            detail_html = (
                f'<span class="paper-sub">{esc(detail_lead)}Dissertation: '
                f'<a href="{esc(item["url"])}" target="_blank" rel="noopener">'
                f'{esc(dissertation_title)}</a></span>'
            )
        else:
            detail_html = f'<span class="paper-sub">{esc(detail)}</span>' if detail else ""
        degree_ko_html = secondary_ko(item.get("degree_ko"), "education-degree-ko")
        return primary_html, detail_html, degree_ko_html

    rows = []
    for g in groups:
        if len(g["items"]) == 1:
            _, item = g["items"][0]
            primary_html, detail_html, degree_ko_html = _split_degree(item, link_degree=False)
            school_ko_html = secondary_ko(item.get("school_ko"), "education-school-ko")
            rows.append(
                f'<li><strong>{esc(g["parent"])}</strong> &mdash; {primary_html} '
                f'&mdash; {esc(item.get("period", ""))}{school_ko_html}{degree_ko_html}{detail_html}</li>'
            )
        else:
            sub_rows = []
            for _, item in g["items"]:
                primary_html, detail_html, degree_ko_html = _split_degree(item, link_degree=False)
                sub_rows.append(f'<li>{primary_html} &mdash; {esc(item.get("period", ""))}{degree_ko_html}{detail_html}</li>')
            school_ko_html = secondary_ko(g["items"][0][1].get("school_ko"), "education-school-ko")
            school_url = next((item.get("url") for _, item in g["items"] if item.get("url")), None)
            school_html = (
                f'<a href="{esc(school_url)}" target="_blank" rel="noopener">{esc(g["parent"])}</a>'
                if school_url else esc(g["parent"])
            )
            rows.append(
                f'<li class="experience-group"><div class="experience-company">{school_html}</div>'
                f'{school_ko_html}<ul class="experience-roles">{"".join(sub_rows)}</ul></li>'
            )
    return f'''<section>
    <h2>Education</h2>
    <ul class="plain-list">
      {"".join(rows)}
    </ul>
  </section>'''


def render_cv():
    education_html = render_education_section(DATA.get("education", []))
    experience_html = render_experience_section(DATA.get("experience", []))
    projects_html = render_projects_section(DATA.get("projects", []))
    awards_html = render_awards_section()
    skills_html = render_skills_section()
    collaborators_html = render_collaborators_section()

    cv_download = ""
    if DATA.get("cv_url"):
        # cv.pdf / resume.pdf are printed from cv-print.html / resume-print.html in CI
        cv_download = (f'<p class="cv-downloads"><a class="badge badge-official" href="{esc(DATA["cv_url"])}" target="_blank" rel="noopener">Download full CV (PDF)</a>'
                       f'<a class="badge badge-preprint" href="resume.pdf" target="_blank" rel="noopener">2-page resume (PDF)</a></p>')

    html_out = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
{THEME_INIT_SCRIPT}
<title>CV - {esc(DATA['name'])}</title>
<meta name="description" content="CV of {esc(DATA['name'])} — education, experience, awards, and skills.">
{render_common_head('cv.html', f"CV - {DATA['name']}", f"Education, experience, awards, and skills — {DATA['name']}.")}
<link rel="stylesheet" href="style.css?v={STYLE_VERSION}">
</head>
<body>
  <a class="skip-link" href="#main">Skip to content</a>
  {render_nav("CV")}
  <main id="main" class="container">
    <header class="page-header">
      <h1>CV</h1>
      {cv_download}
    </header>
    {render_section_nav([("Experience", "experience"), ("Education", "education"), ("Awards", "awards"), ("Skills", "skills"), ("Projects", "projects"), ("Collaborators", "collaborators")])}
    <div class="cv-grid">
      <div class="cv-panel cv-span" id="experience">{experience_html}</div>
      <div class="cv-panel" id="education">{education_html}</div>
      <div class="cv-panel" id="awards">{awards_html}</div>
      <div class="cv-panel cv-span" id="skills">{skills_html}</div>
      <div class="cv-panel" id="projects">{projects_html}</div>
      <div class="cv-panel" id="collaborators">{collaborators_html}</div>
    </div>
  </main>
  <footer class="site-footer"></footer>
  {THEME_TOGGLE_SCRIPT}
</body>
</html>
'''
    with open(os.path.join(ROOT, "cv.html"), "w", encoding="utf-8") as f:
        f.write(html_out)


LIFE_SECTION_EMOJI = {
    "Training log": "⌚",
    "Cycling": "🚴",
    "Triathlon": "🏅",
    "Swimming": "🏊",
    "Running": "🏃",
    "Rowing": "🚣",
    "Astronomy": "🔭",
    "Hiking": "🥾",
    "Travel": "✈️",
    "Photography": "📷",
}


def _render_life_highlights(highlights):
    if not highlights:
        return ""
    items = "".join(
        f'<div class="life-stat"' + (f' title="{esc(h["title"])}"' if h.get("title") else "") + '>'
        + f'<span class="life-stat-value">{esc(h["value"])}</span>'
        + (f'<span class="life-stat-sub">{esc(h["sub"])}</span>' if h.get("sub") else "")
        + f'<span class="life-stat-label">{esc(h["label"])}</span></div>'
        for h in highlights
    )
    return f'<div class="life-stats">{items}</div>'


# ---- Training numbers from assets/life/training.json ----
# The file is a Garmin summary written on the owner's machine by
# scripts/build_training_stats.py (aggregates only; the Actions build can't
# reach Garmin). Added 2026-11-05 when Garmin was connected: the sport cards
# only had a sentence or two each, and Rowing had no numbers at all.
TRAINING_PATH = os.path.join(ROOT, "assets", "life", "training.json")
# Life section title -> discipline key in training.json, plus how to say it.
# "Logged since": {since} is when the Garmin log starts, not when the sport
# did. "Swum since 2019" read as a contradiction next to "swimming since 2018",
# and "Rowed since 2019" next to the Yonsei rowing years (Dec. 2026 review).
TRAINING_SECTION_KEYS = {
    "Cycling": ("bike", "Logged since {since}, incl. indoor trainer"),
    "Swimming": ("swim", "Logged since {since}, pool and open water"),
    "Running": ("run", "Logged since {since}"),
    "Rowing": ("row", "Logged since {since}, on water and erg"),
    "Hiking": ("hike", "Logged since {since}"),
}


def load_training():
    if not os.path.isfile(TRAINING_PATH):
        return None
    with open(TRAINING_PATH, encoding="utf-8") as f:
        return json.load(f)


def _approx(n):
    """Lifetime totals are rounded so they don't pretend to GPS-level precision."""
    n = int(n)
    if n >= 10000:
        return f"{round(n, -2):,}"
    if n >= 1000:
        return f"{round(n, -1):,}"
    return f"{n:,}"


def _clock(seconds):
    h, rest = divmod(int(seconds), 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _month_year(iso_date):
    y, m = iso_date[:4], int(iso_date[5:7])
    return f"{viz.MONTHS[m - 1]} {y}"


def _training_source_title(training):
    return f"From my Garmin Connect log, through {_month_year(training['as_of'])}"


def training_highlights(title, training):
    key, label = TRAINING_SECTION_KEYS.get(title, (None, None))
    disc = (training or {}).get("disciplines", {}).get(key) if key else None
    if not disc:
        return []
    source = _training_source_title(training)
    out = [{
        "value": f"{_approx(disc['km'])} km",
        "sub": f"+{_approx(disc['elevation_m'])} m" if disc.get("elevation_m", 0) >= 10000 else None,
        "label": label.format(since=disc["since"]),
        "title": source,
    }]
    if key == "bike" and disc.get("longest_km"):
        out.append({"value": f"{disc['longest_km']:.0f} km", "label": f"Longest single ride ({disc['longest_year']})", "title": source})
    if key == "bike" and disc.get("best_20min_w"):
        out.append({"value": f"{disc['best_20min_w']} W", "label": f"Best 20-minute power ({disc['best_20min_year']})", "title": source})
    return out


def training_lists(title, training):
    disc = (training or {}).get("disciplines", {}).get("run") if title == "Running" else None
    efforts = (disc or {}).get("best_efforts") or []
    if not efforts:
        return []
    return [{
        "title": "Best efforts (Garmin)",
        "items": [{"name": e["label"], "detail": f"{_clock(e['seconds'])} · {e['year']}"} for e in efforts],
    }]


def render_training_section(training):
    if not training:
        return ""
    t = training["totals"]
    source = _training_source_title(training)
    everests = t["elevation_m"] / 8849
    tiles = _render_life_highlights([
        {"value": f"{t['activities']:,}", "label": "Activities logged", "title": source},
        {"value": f"{_approx(t['hours'])} h", "label": "Time training", "title": source},
        {"value": f"{_approx(t['km'])} km", "label": "Distance covered", "title": source},
        # A short value fits a phone tile; "+359,200 m" wrapped mid-number at 390px.
        {"value": f"{everests:.0f}×", "label": f"Everests climbed (+{_approx(t['elevation_m'])} m)", "title": source},
    ])
    current_year = int(training["as_of"][:4])
    charts = viz.training_year_chart(training, current_year=current_year) + viz.training_week_chart(training)
    return f'''<section class="life-section life-section-wide life-training" id="life-training-log">
      <h2><span class="life-icon" aria-hidden="true">{LIFE_SECTION_EMOJI["Training log"]}</span>Training log</h2>
      <p>Every swim, ride, run, row, and mountain day since {t["since"]} is logged on a Garmin watch.</p>
      {tiles}
      <div class="training-charts">{charts}</div>
      <p class="viz-note training-source">Source: my Garmin Connect log, through {_month_year(training["as_of"])}. Totals only; refreshed weekly.</p>
    </section>'''


def _render_life_lists(lists):
    blocks = []
    for block in lists or []:
        rows = "".join(
            f'<li><span class="life-item-name">{esc_mixed(item["name"])}</span>'
            f'<span class="life-item-detail">{esc(item.get("detail", ""))}</span></li>'
            for item in block.get("items", [])
        )
        blocks.append(f'<div class="life-list"><h3>{esc(block["title"])}</h3><ul>{rows}</ul></div>')
    return "".join(blocks)


# Visited countries smaller than this projected area (px² in the 960-wide map)
# get a dot marker so they stay visible — e.g. Cyprus and Switzerland.
TRAVEL_MARKER_MAX_AREA = 60
TRAVEL_NAME_OVERRIDES = {"US": "United States"}


def flag_emoji(code):
    """ISO 3166-1 alpha-2 → flag emoji (two regional-indicator symbols)."""
    return "".join(chr(0x1F1E6 + ord(ch) - ord("A")) for ch in code.upper())


def flag_font_link(codes):
    """Windows has no flag glyphs in its emoji font, so load just the needed
    flags from Noto Color Emoji (Google Fonts `text=` subset).

    Only Windows asks for it, from script: the subset is about 470 KB because
    color glyphs are large, and as a plain <link> it blocked first paint on
    phones that already have flags (Lighthouse FCP 5.2 s, 2026-10-31)."""
    if not codes:
        return ""
    text = quote("".join(flag_emoji(c) for c in sorted(set(codes))))
    # The stylesheet points at fonts.gstatic.com; preconnect so the font
    # fetch doesn't wait on a second DNS+TLS handshake.
    return f'''<script>
if (/Windows/.test(navigator.userAgent)) {{
  [['preconnect', 'https://fonts.gstatic.com'],
   ['stylesheet', 'https://fonts.googleapis.com/css2?family=Noto+Color+Emoji&text={text}&display=swap']].forEach(function (l) {{
    var link = document.createElement('link');
    link.rel = l[0];
    link.href = l[1];
    if (l[0] === 'preconnect') link.crossOrigin = '';
    document.head.appendChild(link);
  }});
}}
</script>'''


def _render_travel_map(visited, home):
    """Inline SVG world map from assets/life/world-map.json (Natural Earth
    110m, pre-projected by scripts/build_world_map.cjs). Colors come from CSS
    tokens, so both themes work; the country chips below double as the
    accessible text version of the map."""
    if not visited:
        return ""
    with open(os.path.join(ROOT, "assets", "life", "world-map.json"), encoding="utf-8") as f:
        world = json.load(f)
    by_code = {c["code"]: c for c in world["countries"] if c["code"]}
    missing = [code for code in visited + [home] if code and code not in by_code]
    if missing:
        raise ValueError(f"Unknown country codes in life.travel: {missing}")

    def name_of(code):
        return TRAVEL_NAME_OVERRIDES.get(code, by_code[code]["name"])

    paths, markers = [], []
    for c in world["countries"]:
        code = c["code"]
        if code == home:
            cls = "map-home"
        elif code in visited:
            cls = "map-visited"
        else:
            cls = "map-land"
        title = f'<title>{esc(name_of(code))}</title>' if cls != "map-land" else ""
        paths.append(f'<path class="{cls}" d="{c["d"]}">{title}</path>')
        if cls != "map-land" and (code == home or c["a"] < TRAVEL_MARKER_MAX_AREA):
            x, y = c["c"]
            markers.append(f'<circle class="{cls}-dot" cx="{x}" cy="{y}" r="3.2"><title>{esc(name_of(code))}</title></circle>')
    chips = "".join(f'<li><span class="flag" aria-hidden="true">{flag_emoji(code)}</span>{esc(name_of(code))}</li>' for code in sorted(visited, key=name_of))
    return f'''<figure class="travel-map">
        <svg viewBox="{world["viewBox"]}" role="img" aria-label="World map highlighting {len(visited)} visited countries">{"".join(paths)}{"".join(markers)}</svg>
        <figcaption class="travel-legend"><span class="legend-visited">Visited</span><span class="legend-home">Home ({esc(name_of(home))})</span></figcaption>
      </figure>
      <ul class="travel-countries" aria-label="Visited countries">{chips}</ul>'''


def render_life():
    life = DATA.get("life") or {}
    intro_html = f'<p class="page-intro">{esc(life["intro"])}</p>' if life.get("intro") else ""
    life_socials = render_social_links(
        extra_class="life-social-links",
        links_config=LIFE_SOCIAL_LINKS,
        include_cv=False,
    )

    training = load_training()
    sections_html = [render_training_section(training)] if training else []
    for section in life.get("sections", []):
        content = section.get("content")
        body = f'<p>{esc(content)}</p>' if content else '<p class="pending">Coming soon.</p>'
        club_html = ""
        if section.get("club_url"):
            club_html = f'<p><a href="{esc(section["club_url"])}" target="_blank" rel="noopener">{esc(section.get("club_label") or "Club page")} &rarr;</a></p>'
        photos = section.get("photos") or []
        gallery = ""
        if photos:
            thumbs = ""
            for photo in photos:
                if isinstance(photo, dict):
                    src = photo.get("src", "")
                    alt = photo.get("alt") or f'{section["title"]} photo'
                    featured = photo.get("featured", False)
                else:
                    src = photo
                    alt = f'{section["title"]} photo'
                    featured = False
                link_class = "life-photo-link life-photo-link-featured" if featured else "life-photo-link"
                stem = os.path.splitext(src)[0]
                if all(os.path.isfile(os.path.join(ROOT, f"{stem}-{w}.webp")) for w in (800, 1600)):
                    w, h = _figure_size(f"{stem}-1600.webp")
                    # Rendered widths measured at 375-1600px; the old 760px claim made a 1x desktop
                    # pick the 800w file for the 1086px featured photo, which came out soft.
                    sizes = ("(max-width: 700px) calc(100vw - 89px), (max-width: 1215px) calc(100vw - 129px), 1086px" if featured
                             else "(max-width: 700px) calc(50vw - 49px), (max-width: 1215px) calc(33vw - 50px), 354px")
                    img = (f'<img class="life-photo" src="{esc(stem)}-1600.webp" srcset="{esc(stem)}-800.webp 800w, {esc(stem)}-1600.webp 1600w" '
                           f'sizes="{sizes}" width="{w}" height="{h}" alt="{esc(alt)}" loading="lazy" decoding="async">')
                else:
                    img = f'<img class="life-photo" src="{esc(src)}" alt="{esc(alt)}" loading="lazy">'
                # The link still opens the original full-resolution JPEG.
                thumbs += f'<a class="{link_class}" href="{esc(src)}" target="_blank" rel="noopener">{img}</a>'
            gallery = f'<div class="life-gallery">{thumbs}</div>'
        highlights_html = _render_life_highlights(training_highlights(section["title"], training) + (section.get("highlights") or []))
        lists_html = _render_life_lists((section.get("lists") or []) + training_lists(section["title"], training))
        countries = section.get("countries") or []
        if countries:
            highlights_html = _render_life_highlights([
                {"value": str(len(countries)), "label": "Countries visited"},
            ] + (section.get("highlights") or []))
        map_html = _render_travel_map(countries, section.get("home"))
        emoji = LIFE_SECTION_EMOJI.get(section["title"], "")
        icon = f'<span class="life-icon" aria-hidden="true">{emoji}</span>' if emoji else ""
        width_class = " life-section-wide" if section.get("wide") else ""
        section_id = "life-" + re.sub(r"[^a-z0-9]+", "-", section["title"].lower()).strip("-")
        sections_html.append(
            f'<section class="life-section{width_class}" id="{section_id}">'
            f'<h2>{icon}{esc(section["title"])}</h2>{body}{club_html}{highlights_html}{lists_html}{map_html}{gallery}</section>'
        )
    if not sections_html:
        sections_html.append('<p class="pending">Nothing added yet.</p>')

    html_out = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
{THEME_INIT_SCRIPT}
<title>Life - {esc(DATA['name'])}</title>
<meta name="description" content="Outside research and engineering — {esc(DATA['name'])}'s life outside of work.">
{render_common_head('life.html', f"Life - {DATA['name']}", f"Outside research and engineering — {DATA['name']}'s life outside of work.")}
{flag_font_link([c for sec in (DATA.get("life") or {}).get("sections", []) for c in (sec.get("countries") or [])])}
<link rel="stylesheet" href="style.css?v={STYLE_VERSION}">
</head>
<body>
  <a class="skip-link" href="#main">Skip to content</a>
  {render_nav("Life")}
  <main id="main" class="container">
    <header class="page-header">
      <h1>Life</h1>
      {intro_html}
    </header>
    <div class="life-grid">{"".join(sections_html)}</div>
    <section class="life-section life-social-section">
      <h2>Social</h2>
      {life_socials}
    </section>
  </main>
  <footer class="site-footer"></footer>
  {THEME_TOGGLE_SCRIPT}
</body>
</html>
'''
    with open(os.path.join(ROOT, "life.html"), "w", encoding="utf-8") as f:
        f.write(html_out)


def _wiki_tags(tags):
    return "".join(f'<span class="tag">{esc(tag)}</span>' for tag in tags or [])


def render_wiki_index():
    notes = sorted(WIKI_DATA.get("notes", []), key=lambda note: note.get("updated", note.get("published", "")), reverse=True)
    cards = []
    for note in notes:
        cards.append(f'''<article class="wiki-card">
          <p class="wiki-meta">Updated {esc(note.get("updated") or note.get("published", ""))}</p>
          <h2><a href="wiki/{esc(note['slug'])}.html">{esc(note['title'])}</a></h2>
          <p>{esc(note.get('summary', ''))}</p>
          <div class="wiki-tags">{_wiki_tags(note.get('tags'))}</div>
        </article>''')
    body = "".join(cards) if cards else '<p class="pending">No notes published yet.</p>'
    description = "Public notes on engineering, research, and career development."
    html_out = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
{THEME_INIT_SCRIPT}
<title>Wiki - {esc(DATA['name'])}</title>
<meta name="description" content="{esc(description)}">
{render_common_head('wiki.html', f"Wiki - {DATA['name']}", description)}
<link rel="stylesheet" href="style.css?v={STYLE_VERSION}">
</head>
<body>
  <a class="skip-link" href="#main">Skip to content</a>
  {render_nav("Wiki")}
  <main id="main" class="container">
    <header class="page-header">
      <h1>Wiki</h1>
      <p class="page-intro">Working notes on engineering, research, and career development. These pages share public frameworks and sources, not confidential work or personal records.</p>
    </header>
    <div class="wiki-grid" id="notes">{body}</div>
  </main>
  <footer class="site-footer"></footer>
  {THEME_TOGGLE_SCRIPT}
</body>
</html>
'''
    with open(os.path.join(ROOT, "wiki.html"), "w", encoding="utf-8") as f:
        f.write(html_out)


def render_wiki_page(note):
    sections = []
    for section in note.get("sections", []):
        paragraphs = "".join(f'<p>{esc(p)}</p>' for p in section.get("paragraphs", []))
        bullets = section.get("bullets") or []
        bullet_html = "" if not bullets else f'<ul>{"".join(f"<li>{esc(item)}</li>" for item in bullets)}</ul>'
        sections.append(f'<section class="wiki-section"><h2>{esc(section["heading"])}</h2>{paragraphs}{bullet_html}</section>')

    sources = note.get("sources") or []
    source_html = ""
    if sources:
        source_items = "".join(
            f'<li><a href="{esc(source["url"])}" target="_blank" rel="noopener">{esc(source["label"])}</a>'
            f'{f" — {esc(source.get("description"))}" if source.get("description") else ""}</li>'
            for source in sources
        )
        source_html = f'<section class="wiki-section"><h2>Public sources</h2><ul>{source_items}</ul></section>'

    description = note.get("summary", "")
    html_out = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
{THEME_INIT_SCRIPT}
<title>{esc(note['title'])} - {esc(DATA['name'])}</title>
<meta name="description" content="{esc(description)}">
{render_common_head(f"wiki/{note['slug']}.html", f"{note['title']} - {DATA['name']}", description, base="../")}
<link rel="stylesheet" href="../style.css?v={STYLE_VERSION}">
</head>
<body>
  <a class="skip-link" href="#main">Skip to content</a>
  {render_nav("Wiki", base="../")}
  <main id="main" class="container wiki-article">
    <p><a href="../wiki.html">&larr; Back to Wiki</a></p>
    <header class="wiki-header">
      <p class="wiki-meta">Published {esc(note.get('published', ''))} &middot; Updated {esc(note.get('updated', note.get('published', '')))}</p>
      <h1>{esc(note['title'])}</h1>
      <p class="page-intro">{esc(description)}</p>
      <div class="wiki-tags">{_wiki_tags(note.get('tags'))}</div>
    </header>
    <aside class="wiki-notice">{esc(note.get('notice', ''))}</aside>
    {"".join(sections)}
    {source_html}
  </main>
  <footer class="site-footer"></footer>
  {THEME_TOGGLE_SCRIPT}
</body>
</html>
'''
    with open(os.path.join(ROOT, "wiki", f"{note['slug']}.html"), "w", encoding="utf-8") as f:
        f.write(html_out)


KATEX_HEAD = """<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16/dist/katex.min.css" crossorigin="anonymous">
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16/dist/katex.min.js" crossorigin="anonymous"></script>
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16/dist/contrib/auto-render.min.js" crossorigin="anonymous"
  onload="renderMathInElement(document.querySelector('.post-body'),{delimiters:[{left:'\\\\[',right:'\\\\]',display:true},{left:'\\\\(',right:'\\\\)',display:false}],throwOnError:false})"></script>"""


def _markdown_to_html(md_text):
    try:
        import markdown
    except ImportError as exc:
        raise SystemExit("Blog posts need Python-Markdown: pip install -r requirements.txt") from exc
    return markdown.markdown(
        md_text,
        extensions=["extra", "sane_lists", "toc", "pymdownx.arithmatex"],
        extension_configs={"pymdownx.arithmatex": {"generic": True}},
        output_format="html",
    )


def _post_date(value):
    """2026-11-04 -> Nov 4, 2026"""
    y, m, d = (int(x) for x in value.split("-"))
    return f'{["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][m - 1]} {d}, {y}'


def _reading_minutes(md_text):
    words = len(re.findall(r"[A-Za-z0-9]+", re.sub(r"```.*?```", " ", md_text, flags=re.S)))
    return max(1, round(words / 230))


def _post_meta_line(post):
    updated = f' &middot; Updated {_post_date(post["updated"])}' if post.get("updated") else ""
    return (f'<time datetime="{esc(post["date"])}">{_post_date(post["date"])}</time>'
            f'{updated} &middot; {_reading_minutes(post["body_md"])} min read')


def render_latest_posts(limit=3):
    """Home-page 'Latest Writing' list — the recruiter audience sees current
    work first, ahead of the 2015–2024 publication record."""
    if not POSTS:
        return ""
    rows = "".join(f'''      <li class="paper-compact">
        <a href="blog/{esc(p['slug'])}.html">{esc(p['title'])}</a>
        <span class="paper-sub">{esc(p['summary'])}</span>
        <span class="paper-sub">{_post_meta_line(p)}</span>
      </li>''' for p in POSTS[:limit])
    return f'''<section id="writing">
          <div class="section-head">
            <h2>Latest Writing</h2>
            <a class="see-all" href="blog.html">All posts &rarr;</a>
          </div>
          <ul class="paper-list compact">
{rows}
          </ul>
        </section>'''


def render_blog_index():
    cards = "".join(f'''<article class="post-card">
        <p class="post-meta">{_post_meta_line(p)}</p>
        <h2><a href="blog/{esc(p['slug'])}.html">{esc(p['title'])}</a></h2>
        <p>{esc(p['summary'])}</p>
        <div class="wiki-tags">{_wiki_tags(p['tags'])}</div>
      </article>''' for p in POSTS)
    description = "Notes on production ML, LLM systems, and control engineering by Jihoon Lee."
    html_out = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
{THEME_INIT_SCRIPT}
<title>Blog - {esc(DATA['name'])}</title>
<meta name="description" content="{esc(description)}">
{render_common_head('blog.html', f"Blog - {DATA['name']}", description, og_type="website")}
<link rel="stylesheet" href="style.css?v={STYLE_VERSION}">
</head>
<body>
  <a class="skip-link" href="#main">Skip to content</a>
  {render_nav("Blog")}
  <main id="main" class="container post-index">
    <header class="page-header">
      <h1>Blog</h1>
      <p class="page-intro">Notes on production ML, LLM systems, and control engineering — what worked, what broke, and why. Personal views, written from public sources and my own experiments. <a href="feed.xml">RSS</a></p>
    </header>
    <div class="post-list">{cards}</div>
  </main>
  <footer class="site-footer"></footer>
  {THEME_TOGGLE_SCRIPT}
</body>
</html>
'''
    with open(os.path.join(ROOT, "blog.html"), "w", encoding="utf-8") as f:
        f.write(html_out)


def render_post(post, body_html):
    url = f"{SITE_URL}/blog/{post['slug']}.html"
    image = post.get("image") if post.get("image") and os.path.isfile(os.path.join(ROOT, post["image"])) else None
    jsonld = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": post["title"][:110],
        "description": post["summary"],
        "datePublished": post["date"],
        "dateModified": post.get("updated") or post["date"],
        "author": {"@type": "Person", "name": DATA["name"], "url": f"{SITE_URL}/"},
        "mainEntityOfPage": url,
        "keywords": ", ".join(post["tags"]),
    }
    if image:
        jsonld["image"] = f"{SITE_URL}/{image}"
    html_out = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
{THEME_INIT_SCRIPT}
<title>{esc(post['title'])} - {esc(DATA['name'])}</title>
<meta name="description" content="{esc(post['summary'])}">
{render_common_head(f"blog/{post['slug']}.html", post['title'], post['summary'], base="../", image=image, og_type="article")}
<meta property="article:published_time" content="{esc(post['date'])}">
<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>
{KATEX_HEAD if post['math'] else ""}
<link rel="stylesheet" href="../style.css?v={STYLE_VERSION}">
</head>
<body>
  <a class="skip-link" href="#main">Skip to content</a>
  {render_nav("Blog", base="../")}
  <main id="main" class="container post-article">
    <p class="post-back"><a href="../blog.html">&larr; All posts</a></p>
    <header class="post-header">
      <p class="post-meta">{_post_meta_line(post)}</p>
      <h1>{esc(post['title'])}</h1>
      <p class="page-intro">{esc(post['summary'])}</p>
      <div class="wiki-tags">{_wiki_tags(post['tags'])}</div>
    </header>
    <article class="post-body">
{body_html}
    </article>
    <footer class="post-footer">
      <p>Written by <a href="../index.html">{esc(DATA['name'])}</a>. Views are my own and do not describe any employer&rsquo;s systems or data. &middot; <a href="../feed.xml">RSS</a></p>
    </footer>
  </main>
  {THEME_TOGGLE_SCRIPT}
</body>
</html>
'''
    with open(os.path.join(ROOT, "blog", f"{post['slug']}.html"), "w", encoding="utf-8") as f:
        f.write(html_out)


def render_feed(rendered):
    """Atom feed (feed.xml) so readers and the GitHub profile README can pick
    up new posts automatically."""
    entries = []
    for post in POSTS:
        url = f"{SITE_URL}/blog/{post['slug']}.html"
        entries.append(f'''  <entry>
    <title>{esc(post['title'])}</title>
    <link href="{url}"/>
    <id>{url}</id>
    <published>{post['date']}T00:00:00Z</published>
    <updated>{post.get('updated') or post['date']}T00:00:00Z</updated>
    <summary>{esc(post['summary'])}</summary>
    <content type="html">{esc(rendered[post['slug']])}</content>
  </entry>''')
    updated = max((p.get("updated") or p["date"]) for p in POSTS)
    xml = f'''<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>{esc(DATA['name'])} — Blog</title>
  <link href="{SITE_URL}/blog.html"/>
  <link rel="self" href="{SITE_URL}/feed.xml"/>
  <id>{SITE_URL}/blog.html</id>
  <updated>{updated}T00:00:00Z</updated>
  <author><name>{esc(DATA['name'])}</name></author>
{chr(10).join(entries)}
</feed>
'''
    with open(os.path.join(ROOT, "feed.xml"), "w", encoding="utf-8") as f:
        f.write(xml)


def render_blog():
    if not POSTS:
        return
    os.makedirs(os.path.join(ROOT, "blog"), exist_ok=True)
    rendered = {}
    for post in POSTS:
        rendered[post["slug"]] = _markdown_to_html(post["body_md"])
        render_post(post, rendered[post["slug"]])
    render_blog_index()
    render_feed(rendered)


def render_slug_redirects():
    """A renamed paper keeps its old URL alive (links in READMEs, Scholar,
    chat history): papers/<old>.html points to the new page. Added
    2026-11-04 when the dissertation's 'msc-thesis' slug was corrected."""
    for p in DATA["papers"]:
        for old in p.get("old_slugs") or []:
            new_url = f"{SITE_URL}/papers/{p['slug']}.html"
            with open(os.path.join(ROOT, "papers", f"{old}.html"), "w", encoding="utf-8") as f:
                f.write(f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Moved</title>
<link rel="canonical" href="{new_url}"><meta name="robots" content="noindex">
<meta http-equiv="refresh" content="0; url={esc(p['slug'])}.html"></head>
<body><p>This page moved to <a href="{esc(p['slug'])}.html">{esc(p['title'])}</a>.</p></body></html>
''')


def render_paper_page(p):
    primary_title, _ = paper_display_titles(p)
    # English is the primary language across visible UI, citation metadata,
    # and exports. The source-language Korean title remains supporting data.
    meta_tags = [f'<meta name="citation_title" content="{esc(primary_title)}">']
    for author in [a.strip() for a in p["authors"].split(",")]:
        meta_tags.append(f'<meta name="citation_author" content="{esc(author)}">')
    if p.get("year"):
        meta_tags.append(f'<meta name="citation_publication_date" content="{p["year"]}">')
    if p.get("venue"):
        meta_tags.append(f'<meta name="citation_journal_title" content="{esc(p["venue"])}">')
    if p.get("doi"):
        meta_tags.append(f'<meta name="citation_doi" content="{esc(p["doi"])}">')
    if has_local_pdf(p):
        pdf_url = f"{SITE_URL}/{p['pdf']}"
        meta_tags.append(f'<meta name="citation_pdf_url" content="{esc(pdf_url)}">')

    # The original Korean title stays in the BibTeX note (needed to cite the
    # paper correctly); the page itself only says the paper is in Korean.
    secondary_html = '<p class="paper-title-secondary">Published in Korean (English title shown)</p>' if p.get("title_en") else ""
    abstract_html = f'<div class="abstract">{_render_abstract_body(p)}</div>' if p.get("abstract") else ""
    figure_html = ""
    figs = paper_figures(p)
    if figs:
        items = []
        for f in figs:
            w, h = _figure_size(f["src"])
            cap = esc(f.get("caption") or "")
            lang = ' lang="ko"' if re.search(r"[가-힣]", cap) else ""
            items.append(f'<figure class="paper-figure"{lang}><img src="../{esc(f["src"])}" alt="{cap}" width="{w}" height="{h}" '
                         f'loading="lazy" decoding="async">{f"<figcaption>{cap}</figcaption>" if cap else ""}</figure>')
        figure_html = (f'<div class="paper-figures n{len(figs)}">{"".join(items)}</div>'
                       '<p class="figure-credit">Figures and captions reproduced from the paper '
                       '(&copy; the authors and original publisher).</p>')
    year = p["year"] if p.get("year") else "n.d."
    scholar_search = f"https://scholar.google.com/scholar?q={quote_plus(primary_title)}"
    meta_description = f"{p['authors']} — {_venue_with_year(p['venue'], year)}. By {DATA['name']}."
    # Search results cut descriptions near 160 characters, and long author
    # lists pushed the venue past that point; the page itself keeps every author.
    if len(meta_description) > 160:
        first_author = p["authors"].split(",")[0].strip()
        meta_description = f"{first_author} et al. — {_venue_with_year(p['venue'], year)}. By {DATA['name']}."
        if len(meta_description) > 160:
            meta_description = meta_description.rsplit(" By ", 1)[0]
    # A conference paper and its later journal version can share a title; the
    # year keeps their browser tabs and search-result titles distinct.
    same_title = sum(paper_display_titles(q)[0] == primary_title for q in DATA["papers"]) > 1
    page_title = f"{primary_title} ({year})" if same_title else primary_title

    html_out = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
{THEME_INIT_SCRIPT}
<title>{esc(page_title)}</title>
<meta name="description" content="{esc(meta_description)}">
{render_common_head(f"papers/{p['slug']}.html", primary_title, meta_description, base="../", image=f"assets/figures/og/{p['slug']}.jpg", og_type="article")}
{render_article_jsonld(p, primary_title, figs)}
{chr(10).join(meta_tags)}
<link rel="stylesheet" href="../style.css?v={STYLE_VERSION}">
</head>
<body>
  <a class="skip-link" href="#main">Skip to content</a>
  {render_nav("Publications", base="../")}
  <main id="main" class="container">
    <p><a href="../publications.html">&larr; Back to Publications</a></p>
    <h1 class="paper-page-title">{esc(primary_title)}</h1>
    {secondary_html}
    <p class="paper-meta">{esc(p['authors'])}</p>
    <p class="paper-venue">{esc(_venue_with_year(p['venue'], year))}{f" &middot; {p['citations']} citations" if p['citations'] else ""}</p>
    {figure_html}
    {abstract_html}
    <div class="paper-badges large">{link_badges(p, paper_page=True)}</div>
    <p class="scholar-search"><a href="{esc(scholar_search)}" target="_blank" rel="noopener">Search on Google Scholar &rarr;</a></p>
  </main>
  {THEME_TOGGLE_SCRIPT}
</body>
</html>
'''
    with open(os.path.join(ROOT, "papers", f"{p['slug']}.html"), "w", encoding="utf-8") as f:
        f.write(html_out)


def render_bibtex():
    os.makedirs(os.path.join(ROOT, "bibtex"), exist_ok=True)

    # de-duplicate keys across the WHOLE collection (not just per-file) —
    # bibtex/all.bib concatenates every entry into one file, so two papers
    # sharing a base key like "Lee2018" would silently collide there even
    # though their individual bibtex/<slug>.bib files look fine on their own
    seen = Counter()
    keys = {}
    for p in DATA["papers"]:
        base = bibtex_key(p)
        seen[base] += 1
        keys[p["slug"]] = base if seen[base] == 1 else f"{base}{chr(ord('a') + seen[base] - 2)}"

    all_entries = []
    for p in DATA["papers"]:
        entry = to_bibtex(p, keys[p["slug"]])
        all_entries.append(entry)
        with open(os.path.join(ROOT, "bibtex", f"{p['slug']}.bib"), "w", encoding="utf-8") as f:
            f.write(entry + "\n")
    with open(os.path.join(ROOT, "bibtex", "all.bib"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(all_entries) + "\n")


def render_sitemap():
    urls = [f"{SITE_URL}/", f"{SITE_URL}/publications.html", f"{SITE_URL}/cv.html", f"{SITE_URL}/life.html"]
    if POSTS:
        urls.append(f"{SITE_URL}/blog.html")
        urls.extend(f"{SITE_URL}/blog/{p['slug']}.html" for p in POSTS)
    if WIKI_DATA.get("notes"):
        urls.append(f"{SITE_URL}/wiki.html")
    for note in WIKI_DATA.get("notes", []):
        urls.append(f"{SITE_URL}/wiki/{note['slug']}.html")
    for p in DATA["papers"]:
        urls.append(f"{SITE_URL}/papers/{p['slug']}.html")
    body = "\n".join(f"  <url><loc>{u}</loc></url>" for u in urls)
    xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{body}
</urlset>
'''
    with open(os.path.join(ROOT, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(xml)


def render_robots():
    txt = f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n"
    with open(os.path.join(ROOT, "robots.txt"), "w", encoding="utf-8") as f:
        f.write(txt)



# ---- Printable CV / resume (PDF built in CI) ------------------------------
# generate.py writes cv-print.html and resume-print.html; the deploy workflow
# prints them to cv.pdf / resume.pdf with headless Chrome. ASCII/Latin text
# only (the CI runner has no CJK fonts), so Korean titles use title_en.

PRINT_CSS = """
@page { size: A4; margin: 15mm 16mm 15mm 16mm; }
* { box-sizing: border-box; }
body { margin: 0; font: 9.6pt/1.42 "Helvetica Neue", Helvetica, Arial, "Liberation Sans", sans-serif; color: #111; }
header { border-bottom: 1.5pt solid #1f4fd1; padding-bottom: 6pt; margin-bottom: 8pt; }
h1 { font-size: 20pt; margin: 0; letter-spacing: -0.01em; }
.role { font-size: 11pt; color: #1f4fd1; font-weight: 600; margin: 1pt 0 4pt; }
.contact { font-size: 8.6pt; color: #333; }
.contact a { color: #333; text-decoration: none; }
.contact span + span::before { content: "  |  "; color: #999; }
h2 { font-size: 10.5pt; text-transform: uppercase; letter-spacing: 0.06em; color: #1f4fd1; margin: 11pt 0 4pt; padding-bottom: 2pt; border-bottom: 0.6pt solid #c9d3ea; }
h3 { font-size: 9.4pt; margin: 8pt 0 3pt; }
.entry { margin: 0 0 6pt; break-inside: avoid; }
.row { display: flex; justify-content: space-between; gap: 10pt; }
.row b { font-size: 9.8pt; }
.when { white-space: nowrap; color: #444; font-size: 8.8pt; }
.sub { color: #333; font-style: italic; }
ul { margin: 2pt 0 0; padding-left: 12pt; }
li { margin: 1pt 0; }
.skills { display: grid; grid-template-columns: 34mm 1fr; gap: 2pt 8pt; }
.skills dt { font-weight: 700; }
.skills dd { margin: 0; }
ol.pubs { margin: 2pt 0 0; padding-left: 16pt; }
ol.pubs li { margin: 0 0 3pt; break-inside: avoid; }
.pubs .t { font-weight: 600; }
.pubs .v { font-style: italic; }
.me { font-weight: 700; text-decoration: underline; }
.note { color: #555; font-size: 8.6pt; }
a { color: inherit; }
"""


def _print_authors(authors):
    me = DATA["name"]
    return ", ".join(f'<span class="me">{esc(a.strip())}</span>' if a.strip() == me else esc(a.strip())
                     for a in authors.split(","))


def _print_pub(p):
    title, _ = paper_display_titles(p)
    lang = " (in Korean)" if p.get("title_en") else ""
    year = p.get("year") or "n.d."
    venue = _venue_with_year(p.get("venue") or "", year)
    doi = f' doi:{esc(p["doi"])}' if p.get("doi") else ""
    cites = f' [{p["citations"]} citations]' if p.get("citations") else ""
    return (f'<li>{_print_authors(p["authors"])}, &ldquo;<span class="t">{esc(title)}</span>,&rdquo;{lang} '
            f'<span class="v">{esc(venue)}</span>.{doi}{cites}</li>')


def _render_print_doc(variant):
    d = DATA
    site = SITE_URL.replace("https://", "")
    contact = [f'<span><a href="mailto:{esc(d["email"])}">{esc(d["email"])}</a></span>',
               f'<span><a href="{SITE_URL}">{esc(site)}</a></span>',
               f'<span>{esc(d.get("location", ""))}</span>']
    for key, label in (("linkedin_url", "LinkedIn"), ("github_url", "GitHub"), ("scholar_url", "Google Scholar"), ("orcid_url", "ORCID")):
        if d.get(key):
            contact.append(f'<span><a href="{esc(d[key])}">{label}</a></span>')
    stats = d.get("citation_stats") or {}
    parts = [f'<header><h1>{esc(d["name"])}</h1><div class="role">{esc(d.get("tagline") or d.get("affiliation", ""))}</div>'
             f'<div class="contact">{"".join(contact)}</div></header>']
    parts.append(f'<h2>Summary</h2><p>{esc(d.get("bio", ""))}</p>')

    parts.append("<h2>Experience</h2>")
    for e in d.get("experience", []):
        bullets = e.get("highlights") or []
        if variant == "resume":
            bullets = bullets[:4]
        lis = "".join(f"<li>{esc(h)}</li>" for h in bullets)
        parts.append(f'<div class="entry"><div class="row"><b>{esc(e["organization"])}</b><span class="when">{esc(e.get("period", ""))}</span></div>'
                     f'<div class="sub">{esc(e.get("position", ""))}</div>{f"<ul>{lis}</ul>" if lis else ""}</div>')

    parts.append("<h2>Education</h2>")
    for e in d.get("education", []):
        parts.append(f'<div class="entry"><div class="row"><b>{esc(e["school"])}</b><span class="when">{esc(e.get("period", ""))}</span></div>'
                     f'<div>{esc(e.get("degree", ""))}</div></div>')

    skills = d.get("skills") or {}
    keep = list(skills) if variant == "cv" else [k for k in skills if k != "Methods"]
    rows = "".join(f"<dt>{esc(k)}</dt><dd>{esc(', '.join(skills[k]))}</dd>" for k in keep)
    parts.append(f'<h2>Skills</h2><dl class="skills">{rows}</dl>')

    if d.get("awards"):
        parts.append("<h2>Awards</h2>")
        for a in d["awards"]:
            parts.append(f'<div class="entry"><b>{esc(a["title"])}</b> &mdash; {esc(a.get("detail", ""))}</div>')

    papers = d.get("papers", [])
    counts = Counter(p["category"] for p in papers)
    summary = (f'{len(papers)} publications ({counts.get("int-journal", 0) + counts.get("domestic-journal", 0)} journal articles, '
               f'{counts.get("int-conference", 0) + counts.get("domestic-conference", 0)} conference papers, Ph.D. dissertation)')
    if stats.get("citations_all") is not None:
        summary += f'; {stats["citations_all"]} citations, h-index {stats.get("h_index_all")} (Google Scholar, {CITATION_STATS_UPDATED})'
    if variant == "cv" and d.get("projects"):
        parts.append("<h2>Research Projects</h2>")
        for pr in d["projects"]:
            parts.append(f'<div class="entry"><div class="row"><b>{esc(pr["title"])}</b><span class="when">{esc(pr.get("period", ""))}</span></div>'
                         f'<div class="sub">{esc(pr.get("sponsor", ""))}</div></div>')
    if variant == "resume":
        top = sorted(papers, key=lambda p: -(p.get("citations") or 0))[:5]
        parts.append(f'<h2>Selected Publications</h2><p class="note">{esc(summary)}. Full list: {esc(site)}/publications.html</p>'
                     f'<ol class="pubs">{"".join(_print_pub(p) for p in top)}</ol>')
    else:
        parts.append(f'<h2>Publications</h2><p class="note">{esc(summary)}.</p>')
        for cat in CATEGORY_ORDER:
            ps = sorted([p for p in papers if p["category"] == cat], key=lambda p: -(p.get("year") or 0))
            if ps:
                parts.append(f'<h3>{esc(CATEGORY_LABELS[cat])} ({len(ps)})</h3><ol class="pubs">{"".join(_print_pub(p) for p in ps)}</ol>')
    title = f'{d["name"]} - {"CV" if variant == "cv" else "Resume"}'
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><meta name="robots" content="noindex">'
            f'<title>{esc(title)}</title><style>{PRINT_CSS}</style></head><body>{"".join(parts)}</body></html>')


def render_print_docs():
    for variant in ("cv", "resume"):
        with open(os.path.join(ROOT, f"{variant}-print.html"), "w", encoding="utf-8") as f:
            f.write(_render_print_doc(variant))

if __name__ == "__main__":
    os.makedirs(os.path.join(ROOT, "papers"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "papers", "pdfs"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "wiki"), exist_ok=True)
    render_index()
    render_publications()
    render_cv()
    if WIKI_DATA.get("notes"):
        render_wiki_index()
    for note in WIKI_DATA.get("notes", []):
        render_wiki_page(note)
    render_life()
    for paper in DATA["papers"]:
        render_paper_page(paper)
    render_slug_redirects()
    render_blog()
    render_bibtex()
    render_sitemap()
    render_robots()
    render_404()
    render_print_docs()
    missing_pdf = [p["slug"] for p in DATA["papers"] if not p.get("official_link") and not has_local_pdf(p)]
    print(f"Site generated: {len(DATA['papers'])} papers.")
    if missing_pdf:
        print(f"\n{len(missing_pdf)} papers still have no official link / PDF:")
        for slug in missing_pdf:
            print(f"  - papers/pdfs/{slug}.pdf")
