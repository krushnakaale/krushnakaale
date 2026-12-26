"""Generate light-mode SVG counterparts and GitHub-compatible picture tags."""
import hashlib
import re
from html import escape
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
SVG_NAMES = ("banner-v3", "typing", "identity-ring", "mission-radar",
             "identity-mission", "tech-snake", "tech-signal", "github-stats",
             "command-center", "push-streak", "language-breakdown", "activity-feed")
# Light paper surfaces, readable dark ink, deep emerald/cyan/purple accents.
PALETTE = {
    "030806":"f6fbf8","0c1a12":"e6f4eb","020a06":"ffffff","06140d":"ffffff","10311b":"dcefe2",
    "020a08":"f6fbf8","071b17":"e7f4ed","06140f":"ffffff","071a15":"ffffff",
    "0d1117":"f6f8fa","0b1020":"f0f4fa","040c0b":"f6fbf8","0b2119":"e5f2e9",
    "164d2c":"cdeed7","212b32":"e3e7eb","194330":"c0e2cd","235e46":"afcdbb",
    "075438":"b6dec5","28523f":"c1d7ca","123b2a":"d7e9de","116b48":"6aab87",
    "227a50":"469368","263b55":"a9bccb","17442a":"b7d1c0",
    "39ff88":"08783e","00ff8a":"08783e","00ff41":"08783e","63ff81":"08783e",
    "25f96c":"15803d","24d958":"27834a","26e664":"15803d","42e66c":"27834a",
    "75ff9d":"08783e","70ff94":"08783e","d8ffe6":"064e3b","00e5a0":"087c62",
    "22d3ee":"087e91","a78bfa":"7044b5","8bffd0":"08783e","b5ffda":"176a46",
    "9baab9":"425466","c5d1dd":"334155","9ac9b2":"426758","8dc7a9":"426758",
    "b6ebd0":"315d49","8da3be":"475569","a0b0bc":"475569","9db7aa":"426758",
    "719c88":"426758","dce8e4":"24513b","eaf2ff":"172b25","e1f8ec":"193b2b",
    "e2ffeb":"163b29","e6fff0":"163b29","e0ffea":"163b29","a6c8b2":"426758",
    "35e996":"0c8347","62ffb2":"128046","7bffbc":"15754a","40ff9a":"13804a",
    "50ffaa":"08783e","1fd18b":"16834e","36a77c":"237956","e7fff4":"effff7",
    "1fa449":"26834b","2c9d53":"26834b",
}
# Snake illustration has dark scales and pale fangs by design; retain them.
COLOR = re.compile(r"#([0-9a-fA-F]{6})(?![0-9a-fA-F])")
LOCAL_IMAGE = re.compile(r'<img\b[^>]*\bsrc="(assets/[^"]+)"[^>]*>', re.I)
LOCAL_MARKDOWN = re.compile(r'!\[([^\]\n]*)\]\((assets/[^)\s]+)\)')
THEMED = re.compile(r'<picture>\s*<source media="\(prefers-color-scheme: light\)" srcset="assets/[^"]+"\s*/?>\s*(<img\b[^>]*>)\s*</picture>', re.I)


def light_svg(svg):
    return COLOR.sub(lambda m: "#" + PALETTE.get(m[1].lower(), m[1]), svg).replace('stdDeviation="4"', 'stdDeviation="1.2"')


def light_path(path):
    return path.with_name(path.stem + "-light" + path.suffix)


def version(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def theme_readme(root, markdown):
    # Normalize our previous local picture tags; leave the contribution snake alone.
    markdown = THEMED.sub(r"\1", markdown)

    def picture(img, source):
        relative = source.split("?", 1)[0]
        dark = root / relative
        light = light_path(dark)
        if not dark.is_file() or not light.is_file():
            return img
        dark_url = relative + "?v=" + version(dark)
        light_url = light.relative_to(root).as_posix() + "?v=" + version(light)
        img = re.sub(r'\bsrc="assets/[^"]+"', f'src="{dark_url}"', img, count=1)
        return f'<picture><source media="(prefers-color-scheme: light)" srcset="{light_url}"/>{img}</picture>'

    # Convert Markdown and HTML separately, using placeholders so newly created
    # picture tags cannot be wrapped a second time.
    rendered = []
    def save(value):
        rendered.append(value)
        return f"\x00THEME{len(rendered)-1}\x00"
    markdown = LOCAL_MARKDOWN.sub(lambda m: save(picture(f'<img src="{m[2]}" alt="{escape(m[1], quote=True)}"/>', m[2])), markdown)
    markdown = LOCAL_IMAGE.sub(lambda m: save(picture(m[0], m[1])), markdown)
    return re.sub(r"\x00THEME(\d+)\x00", lambda m: rendered[int(m[1])], markdown)


def main():
    for name in SVG_NAMES:
        dark = ROOT / "assets" / (name + ".svg")
        output = light_svg(dark.read_text(encoding="utf-8"))
        ElementTree.fromstring(output)
        light_path(dark).write_text(output, encoding="utf-8")
    readme = ROOT / "README.md"
    readme.write_text(theme_readme(ROOT, readme.read_text(encoding="utf-8")), encoding="utf-8")


if __name__ == "__main__":
    main()
