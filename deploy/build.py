"""Build the single-page site from an explicit set of static files."""
from pathlib import Path
from html.parser import HTMLParser
import re
import shutil

class Page(HTMLParser):
    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        ids.add(values.get("id"))
        href = values.get("href", "")
        if tag == "a":
            if href.startswith("#"):
                anchors.add(href[1:])
            elif not href.startswith(("mailto:", "tel:", "https://")):
                raise ValueError(f"Unpublished link: {href}")
        elif href:
            assets.add(href)
        if "src" in values:
            assets.add(values["src"])
        if "srcset" in values:
            for candidate in values["srcset"].split(","):
                assets.add(candidate.split()[0])

ids, anchors = set(), set()
assets = {"index.html", "styles.css", "script-min.js"}
html = Path("index.html").read_text()
if "visapenguin" in html or "t.me/" in html:
    raise ValueError("Unexpected Telegram link")
page = Page()
page.feed(html)
page.close()
if anchors - ids:
    raise ValueError(f"Broken navigation: {anchors - ids}")
assets.update(re.findall(r"""url\(['"]?([^'")]+)""", Path("styles.css").read_text()))
assets.update(str(p) for p in Path("favicon").glob("*") if p.is_file())
out = Path("dist")
out.mkdir()
for name in sorted(assets):
    source = Path(name)
    if not re.fullmatch(r"(index\.html|styles\.css|script-min(-async)?\.js|(?:fonts|favicon|img)/[\w./-]+\.(?:avif|webp|svg|ico|png|xml|webmanifest|woff2?|otf|eot|ttf))", name):
        raise ValueError(f"Not a publishable asset: {name}")
    if ".." in source.parts or source.resolve() != Path.cwd() / source or not source.is_file() or source.stat().st_size == 0:
        raise ValueError(f"Missing or invalid asset: {name}")
    dest = out / source
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, dest)
print(f"Verified {len(anchors)} anchors and staged {len(assets)} files")
