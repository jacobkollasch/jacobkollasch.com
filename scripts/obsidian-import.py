#!/usr/bin/env python3
"""Bring Obsidian notes into the Hugo site.

For each note it:
  1. adds Hugo front matter if the note has none. The title is the note's name,
     exactly as you wrote it ("OSPF - Theory").
     It also asks for an optional one-line description (press Enter to skip)
  2. names the page after the note, with hyphens for spaces and symbols so it
     works in a URL ("OSPF - Theory.md" -> "OSPF-Theory.md"). No words are dropped
  3. shifts every heading down one level (# -> ##, ## -> ###, ...) so the
     page title stays the only H1; code blocks are left alone
  4. copies the images the note shows (![[Pasted image ....png]] or ![alt](image.png))
     from your vault next to the page and rewrites them as normal markdown images.
     A page with images becomes a folder ("page bundle"):
     OSPF-Theory/index.md + OSPF-Theory/pasted-image-....png. The URL stays the same
  5. fills in note embeds: ![[GRE Tunnels - Theory#High-Level Breakdown]] is
     replaced with that section of the other note (![[Note]] with the whole note),
     the way Obsidian shows it. Re-import to pick up later edits to that section
  6. leaves out your private sections: a heading named in PRIVATE_SECTIONS
     ("Improvements", "How to improve") and everything under it, up to the next heading of the
     same or a higher level, stays in Obsidian only
  7. warns about the Obsidian-only syntax left ([[wikilinks]], ![[note embeds]])
     that Hugo won't render

Notes that already have front matter are only renamed, so running the
script twice never shifts headings twice.

Usage (from the repo root):
  # import by note name; the section comes from the vault folder the note is in
  # (Config & Verify, Theory or Labs) and the script asks which topic folder
  python3 scripts/obsidian-import.py "Basic Device Setup" ...

  # or name the section / topic folder yourself
  python3 scripts/obsidian-import.py config-verify/device-basics "Basic Device Setup"

  # re-import notes you edited in Obsidian (finds the page, keeps its front matter)
  python3 scripts/obsidian-import.py --update "Basic Device Setup"

  # list notes in those folders / search for the folders again
  python3 scripts/obsidian-import.py --list
  python3 scripts/obsidian-import.py --rescan

  # fix notes you already copied into content/ (in place)
  python3 scripts/obsidian-import.py --fix content/config-verify/*.md

Add --dry-run to see what would happen without changing anything.
"""
import argparse
import json
import os
import re
import shutil
import sys
from datetime import date
from pathlib import Path
from urllib.parse import unquote

REPO = Path(__file__).resolve().parent.parent
CONTENT = REPO / "content"
FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^(#{1,5})(\s)")
WIKILINK = re.compile(r"(!?)\[\[([^\]]+)\]\]")
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".avif"}
# ![[Pasted image 1.png]] or ![[Images/x.png|alt or width]]
EMBED = re.compile(r"!\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]")
# ![alt](path.png), ![alt](<path with spaces.png>) or ![alt](path.png "title")
MD_IMAGE = re.compile(r'!\[([^\]]*)\]\((?:<([^>]+)>|([^)\s]+))(\s+"[^"]*")?\)')

# Earlier versions of this script dropped these words from page names, so
# "OSPF - Theory" became ospf.md. Only used to find those older pages.
# Type words a note name may start or end with ("Theory - OSPF", "OSPF - Lab").
TYPE_WORDS = r"(?:config\s*(?:&|and)\s*verify|config|theory|labs?)"
TYPE_PREFIX = re.compile(rf"^\s*{TYPE_WORDS}\s*[-–—:]\s*", re.I)
TYPE_SUFFIX = re.compile(rf"\s*[-–—:]\s*{TYPE_WORDS}\s*$", re.I)


def old_page_name(name: str) -> str:
    """Page name earlier versions gave a note: "OSPF - Theory" -> "ospf"."""
    topic = TYPE_SUFFIX.sub("", TYPE_PREFIX.sub("", name)).strip()
    return slugify(topic or name)


# Vault folders the script searches for notes, found automatically under /mnt or $HOME.
# Each maps to the site section its notes go to (None: section must be given).
# "Theory" and "Labs" are common names, so they're only used when they sit
# next to "Config & Verify" (the first entry), in the same parent folder.
VAULT_FOLDERS = {
    "Config & Verify": "config-verify",
    "Theory": "theory",
    "Labs": "labs",
    # older layout, still searched while it exists
    "Cisco - Theory - Config - Verify": None,
    "Labbing": "labs",
}
ANCHOR = "Config & Verify"
SIBLINGS = ["Theory", "Labs"]
CACHE = Path(__file__).resolve().parent / ".vault-folders"
SKIP_DIRS = {"node_modules", "snap", "go", "jacobkollasch.com"}


def find_vault_folders(refresh: bool = False) -> list[Path]:
    """Locate VAULT_FOLDERS under /mnt and $HOME (or $OBSIDIAN_VAULT) and cache the result."""
    if not refresh and CACHE.exists():
        cached = [Path(l) for l in CACHE.read_text().splitlines() if l.strip()]
        if cached and all(p.is_dir() for p in cached):
            return cached
    if os.environ.get("OBSIDIAN_VAULT"):
        roots = [Path(os.environ["OBSIDIAN_VAULT"]).expanduser()]
    else:
        roots = [r for r in (Path("/mnt"), Path.home()) if r.is_dir()]
    searched = [n for n in VAULT_FOLDERS if n not in SIBLINGS]
    found = []
    for root in roots:
        print(f"Searching {root} for your vault folders (one-time)...", file=sys.stderr)
        for dirpath, dirnames, _ in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS]
            for d in dirnames:
                if d in searched:
                    found.append(Path(dirpath) / d)
                    if d == ANCHOR:
                        found += [Path(dirpath) / s for s in SIBLINGS if (Path(dirpath) / s).is_dir()]
            dirnames[:] = [d for d in dirnames if d not in searched]
        if found:
            break
    if not found:
        sys.exit("Couldn't find " + " or ".join(f"'{f}'" for f in searched)
                 + " under " + " or ".join(map(str, roots))
                 + ". Set OBSIDIAN_VAULT to your vault path and try again.")
    CACHE.write_text("\n".join(str(p) for p in found) + "\n")
    return found


def cache_outdated() -> bool:
    """True if the cached folders predate the Config & Verify / Theory / Labs layout."""
    if not CACHE.exists():
        return False
    names = {Path(l).name for l in CACHE.read_text().splitlines() if l.strip()}
    return ANCHOR not in names


def vault_section(note: Path, folders: list[Path]) -> str | None:
    """Site section for a vault note, from the top vault folder it sits in."""
    for f in folders:
        if note.resolve().is_relative_to(f.resolve()):
            return VAULT_FOLDERS.get(f.name)
    return None


def page_slug(page: Path) -> str:
    """A page's own name: OSPF-Theory.md and OSPF-Theory/index.md both give OSPF-Theory."""
    return page.parent.name if page.name == "index.md" else page.stem


def find_page(root: Path, slug: str) -> Path | None | bool:
    """The existing page with this name (any capitalization) anywhere under root.
    None if there is none; False (after printing them) if there are several."""
    hits = sorted(p for p in root.rglob("*.md")
                  if p.name != "_index.md" and page_slug(p).lower() == slug.lower())
    if len(hits) > 1:
        print(f"SKIP  more than one {slug} page in {root.relative_to(REPO)}; delete the extra one"
              " or give the folder, e.g. "
              + str(topic_dir(max(hits, key=lambda h: len(h.parts))).relative_to(CONTENT)) + ":",
              file=sys.stderr)
        for h in hits:
            print(f"        {h.relative_to(REPO)}", file=sys.stderr)
        return False
    return hits[0] if hits else None


def existing_page(root: Path, note: str, update: bool) -> Path | None | bool:
    """The page a note already has under root (see find_page for None / False).
    With --update, falls back to the shorter name earlier versions gave it."""
    page = find_page(root, page_name(note))
    old = old_page_name(note)
    if page is not None or old == slugify(note):
        return page
    page = find_page(root, old)
    if page and not update:
        print(f"      note: {page.relative_to(REPO)} may be an older import of this note."
              " Importing as a new page; use --update to update the old one instead.")
        return None
    return page


def topic_dir(page: Path) -> Path:
    """Folder a page sits in: gre-tunnels.md and gre-tunnels/index.md both give its topic folder."""
    return page.parent.parent if page.name == "index.md" else page.parent


def pick_topic(section: str, title: str) -> Path | None:
    """Ask which topic folder of the section a new page goes in."""
    root = CONTENT / section
    topics = sorted((d for d in root.iterdir() if (d / "_index.md").exists()),
                    key=lambda d: d.name)
    if not topics:
        return root
    if not sys.stdin.isatty():
        return None
    print(f'Which {section} folder for "{title}"?')
    for i, d in enumerate(topics, 1):
        print(f"  {i}) {d.name}")
    while True:
        try:
            answer = input("Number (Enter to skip this note): ").strip()
        except EOFError:
            return None
        if not answer:
            return None
        if answer.isdigit() and 1 <= int(answer) <= len(topics):
            return topics[int(answer) - 1]
        print(f"  Type a number from 1 to {len(topics)}.")


def find_note(name: str, folders: list[Path]) -> list[Path]:
    """Find notes matching NAME (exact file name first, then partial) in the vault folders."""
    wanted = name.lower().removesuffix(".md")
    notes = [p for f in folders for p in f.rglob("*.md")]
    exact = [p for p in notes if p.stem.lower() == wanted]
    if exact:
        return exact
    return [p for p in notes if wanted in p.stem.lower()]


def slugify(name: str) -> str:
    s = name.lower()
    s = re.sub(r"[&+]", " and ", s)
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def page_name(name: str) -> str:
    """Page file name for a note: its full name and capitals, hyphens for the
    rest: "OSPF - Theory" -> "OSPF-Theory"."""
    s = re.sub(r"[&+]", " and ", name)
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-")


def has_front_matter(text: str) -> bool:
    return text.startswith("---\n") or text.startswith("+++\n")


def shift_headings(text: str) -> str:
    out, in_code = [], False
    for line in text.splitlines(keepends=True):
        if FENCE.match(line):
            in_code = not in_code
        elif not in_code:
            line = HEADING.sub(lambda m: "#" + m.group(1) + m.group(2), line)
        out.append(line)
    return "".join(out)


def yaml_str(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def front_matter(title: str, description: str = "") -> str:
    fm = f"---\ntitle: {yaml_str(title)}\n"
    fm += f"date: {date.today().isoformat()}\n"
    if description:
        fm += f"description: {yaml_str(description)}\n"
    return fm + "---\n\n"


def ask_description(title: str) -> str:
    """Ask for a one-line description. Enter skips; no prompt when not run in a terminal."""
    if not sys.stdin.isatty():
        return ""
    try:
        answer = input(f'Description for "{title}" (one line, Enter to skip): ')
    except EOFError:
        return ""
    return " ".join(answer.split())


def add_description(fm: str, description: str) -> str:
    """Insert a description line just before the closing --- of a YAML front matter block."""
    head, sep, tail = fm.rstrip("\n").rpartition("\n---")
    if not sep:
        return fm
    return f"{head}\ndescription: {yaml_str(description)}{sep}{tail}\n\n"


DESC_LINE = re.compile(r"^description:", re.M)


def split_front_matter(text: str) -> tuple[str, str]:
    """Return (front matter block incl. delimiters and trailing blank line, body)."""
    if not has_front_matter(text):
        return "", text
    delim = text[:3]
    end = text.find("\n" + delim, 3)
    if end == -1:
        return "", text
    end = text.find("\n", end + 1)
    end = len(text) if end == -1 else end + 1
    return text[:end].rstrip("\n") + "\n\n", text[end:].lstrip("\n")


def vault_root(note: Path) -> Path | None:
    """The vault a note is in: the nearest folder above it with a .obsidian folder.
    For pages already in content/ (--fix), the vault the script found before."""
    for d in note.resolve().parents:
        if (d / ".obsidian").is_dir():
            return d
    if CACHE.exists():
        for line in CACHE.read_text().splitlines():
            for d in Path(line).parents:
                if (d / ".obsidian").is_dir():
                    return d
    return None


class ImageFinder:
    """Finds image files the way Obsidian does: the attachment folder from the
    vault settings, the note's own folder, then anywhere in the vault by name."""

    def __init__(self, note: Path):
        self.note = note
        self.vault = vault_root(note)
        self.attach = None
        self._by_name = None
        if self.vault:
            try:
                cfg = json.loads((self.vault / ".obsidian" / "app.json").read_text(encoding="utf-8"))
                folder = cfg.get("attachmentFolderPath", "") or ""
            except (OSError, ValueError):
                folder = ""
            if folder.startswith("./"):
                self.attach = note.parent / folder[2:]
            elif folder not in ("", "/"):
                self.attach = self.vault / folder

    def find(self, link: str) -> Path | None:
        link = link.strip()
        name = Path(link).name
        tries = [self.note.parent / link]
        if self.vault:
            tries.append(self.vault / link)
        if self.attach:
            tries.append(self.attach / name)
        tries.append(self.note.parent / name)
        for t in tries:
            if t.is_file():
                return t
        if self.vault:
            if self._by_name is None:
                self._by_name = {}
                for dirpath, dirnames, files in os.walk(self.vault):
                    dirnames[:] = [d for d in dirnames if not d.startswith(".")]
                    for f in files:
                        self._by_name.setdefault(f.lower(), Path(dirpath) / f)
            return self._by_name.get(name.lower())
        return None


# Sections that stay in Obsidian and never go on the site (heading text, any
# level; case, bold and punctuation around it don't matter, so "**Improvements:**"
# counts too). Add more names here to keep other notes-to-self private.
PRIVATE_SECTIONS = ["Improvements", "Improvement", "How to improve"]


def heading_key(heading: str) -> str:
    """Heading text for comparing: lowercase, without symbols around it."""
    return re.sub(r"^[\W_]+|[\W_]+$", "", heading).lower()


def drop_private_sections(text: str) -> tuple[str, list[str]]:
    """Remove PRIVATE_SECTIONS headings and their content. Returns (text, headings removed)."""
    private = {heading_key(h) for h in PRIVATE_SECTIONS}
    out, removed, in_code, skip_level = [], [], False, 0
    for line in text.splitlines(keepends=True):
        if FENCE.match(line):
            in_code = not in_code
        m = None if in_code else re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if m and skip_level and len(m.group(1)) <= skip_level:
            skip_level = 0
        if m and not skip_level and heading_key(m.group(2)) in private:
            skip_level = len(m.group(1))
            removed.append(m.group(2).strip())
        if not skip_level:
            out.append(line)
    return "".join(out), removed


NOTE_EMBED = re.compile(r"!\[\[([^\]|#]+)(#[^\]|]*)?(?:\|[^\]]*)?\]\]")


def note_section(text: str, heading: str) -> str | None:
    """The part of a note under HEADING (heading line included), up to the next
    heading of the same or a higher level, like Obsidian's ![[Note#Heading]]."""
    want = heading.strip().lower()
    lines, in_code, start, level = text.splitlines(keepends=True), False, None, 0
    for i, line in enumerate(lines):
        if FENCE.match(line):
            in_code = not in_code
            continue
        m = None if in_code else re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if not m:
            continue
        if start is None:
            if m.group(2).strip().lower() == want:
                start, level = i, len(m.group(1))
        elif len(m.group(1)) <= level:
            return "".join(lines[start:i])
    return "".join(lines[start:]) if start is not None else None


def expand_note_embeds(text: str, finder: "ImageFinder", depth: int = 0) -> tuple[str, list[str]]:
    """Replace ![[Note#Heading]] / ![[Note]] (not images) outside code blocks with
    that note's text. Returns (new text, embeds that couldn't be filled in)."""
    missing: list[str] = []
    if depth > 3:
        return text, missing

    def embed(m: re.Match) -> str:
        name, anchor = m.group(1).strip(), (m.group(2) or "")[1:]
        if Path(name).suffix.lower() in IMAGE_EXT or anchor.startswith("^"):
            return m.group(0)  # image, or a ^block reference: not handled here
        found = finder.find(name if name.lower().endswith(".md") else name + ".md")
        if not found:
            missing.append(m.group(0))
            return m.group(0)
        _, body = split_front_matter(found.read_text(encoding="utf-8"))
        part = note_section(body, anchor) if anchor else body
        if part is None:
            missing.append(m.group(0))
            return m.group(0)
        part, more = expand_note_embeds(part, finder, depth + 1)
        missing.extend(more)
        return "\n" + part.strip("\n") + "\n"

    out, in_code = [], False
    for line in text.splitlines(keepends=True):
        if FENCE.match(line):
            in_code = not in_code
        elif not in_code:
            line = NOTE_EMBED.sub(embed, line)
        out.append(line)
    return "".join(out), missing


def image_name(path: Path) -> str:
    """URL-friendly file name: "Pasted image 2026.png" -> "pasted-image-2026.png"."""
    return slugify(path.stem) + path.suffix.lower()


def convert_images(text: str, finder: "ImageFinder") -> tuple[str, dict[str, Path], list[str]]:
    """Rewrite image embeds outside code blocks as ![alt](file.png).
    Returns (new text, {file name in bundle: vault file}, images not found)."""
    images: dict[str, Path] = {}
    missing: list[str] = []

    def use(link: str) -> str | None:
        found = finder.find(link)
        if not found:
            missing.append(link)
            return None
        name = image_name(found)
        images[name] = found
        return name

    def embed(m: re.Match) -> str:
        link, extra = m.group(1), (m.group(2) or "").strip()
        if Path(link.strip()).suffix.lower() not in IMAGE_EXT:
            return m.group(0)  # a note embed, not an image
        name = use(link)
        if not name:
            return m.group(0)
        # "|300" or "|300x200" is a display size in Obsidian, not alt text
        alt = "" if re.fullmatch(r"\d+(x\d+)?", extra) else extra
        return f"![{alt}]({name})"

    def md_image(m: re.Match) -> str:
        alt, link, title = m.group(1), m.group(2) or m.group(3), m.group(4) or ""
        if re.match(r"^[a-z]+:", link, re.I) or link.startswith("/"):
            return m.group(0)  # web image or site path: leave it
        name = use(unquote(link))
        return f"![{alt}]({name}{title})" if name else m.group(0)

    out, in_code = [], False
    for line in text.splitlines(keepends=True):
        if FENCE.match(line):
            in_code = not in_code
        elif not in_code:
            line = EMBED.sub(embed, MD_IMAGE.sub(md_image, line))
        out.append(line)
    return "".join(out), images, missing


def process(src: Path, dest_dir: Path, copy: bool, dry: bool, update: bool = False,
            slug: str | None = None) -> None:
    """Turn src into a page in dest_dir. slug: name of the page it already has, if any."""
    if src.name == "_index.md":
        return
    title = page_slug(src)
    slug = slug or page_name(title)
    flat, bundle = dest_dir / (slug + ".md"), dest_dir / slug / "index.md"
    text = src.read_text(encoding="utf-8")
    finder = ImageFinder(src)
    # Before filling in embeds, so a heading inside an embed can't end a private
    # section early; and again after, for private sections of the embedded notes
    text, private = drop_private_sections(text)
    text, unfilled = expand_note_embeds(text, finder)
    text, more_private = drop_private_sections(text)
    private += more_private
    text, images, missing = convert_images(text, finder)
    # Pages with images (or already a folder) become a page bundle: slug/index.md
    is_bundle = bool(images) or bundle.exists() or src.resolve() == bundle.resolve()
    dest = bundle if is_bundle else flat
    old = flat if (is_bundle and flat.exists() and flat.resolve() != src.resolve()) else None
    if old and not dest.exists():
        dest = old  # treat the flat page as the existing copy; it moves into the folder

    if has_front_matter(text):
        new = text
        action = "rename only (already has front matter)"
    else:
        updating = update and dest.exists() and dest.resolve() != src.resolve()
        desc = "" if (dry or updating) else ask_description(title)
        new = front_matter(title, desc) + shift_headings(text).lstrip("\n")
        action = "front matter + headings"

    if dest.exists() and dest.resolve() != src.resolve():
        if not update:
            print(f"SKIP  {src.name}: {dest.relative_to(REPO)} already exists"
                  " (use --update to replace it with the vault version)", file=sys.stderr)
            return
        # Keep the site copy's front matter (title, date, description you added)
        # and replace only the body with the newer vault content.
        old_fm, _ = split_front_matter(dest.read_text(encoding="utf-8"))
        if old_fm and old_fm.startswith("---") and not DESC_LINE.search(old_fm) and not dry:
            # Page has no description yet: offer to add one.
            desc = ask_description(title)
            if desc:
                old_fm = add_description(old_fm, desc)
        if old_fm:
            _, new_body = split_front_matter(new)
            new = old_fm + new_body
        action = "update: body from vault, front matter kept"

    shown = bundle if is_bundle else dest
    print(f"{'DRY ' if dry else ''}{src.name} -> {shown.relative_to(REPO)}  [{action}]")
    prose = re.sub(r"^\s*(```|~~~).*?^\s*\1", "", new, flags=re.M | re.S)  # skip code blocks
    for bang, target in WIKILINK.findall(prose):
        if bang and (target.split("|")[0] in missing or f"![[{target}]]" in unfilled):
            continue  # reported below
        kind = "embed" if bang else "wikilink"
        print(f"      fix by hand: {kind} [[{target}]]")
    for link in missing:
        print(f"      image not found in your vault: {link}")
    for h in private:
        print(f"      left out: {h} (private section)")
    for e in unfilled:
        print(f"      couldn't fill in {e} (note or heading not found)")
    if is_bundle and dest != bundle:
        print(f"      moves into a folder for its images: {bundle.relative_to(REPO)}")
    for name in sorted(images):
        print(f"      image: {images[name].name} -> {name}")

    if dry:
        return
    target = bundle if is_bundle else dest
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(new, encoding="utf-8")
    for name, img in images.items():
        if img.resolve() != (target.parent / name).resolve():
            shutil.copy2(img, target.parent / name)
    if is_bundle:
        unused = [f.name for f in target.parent.iterdir()
                  if f.suffix.lower() in IMAGE_EXT and f.name not in images
                  and f"({f.name}" not in new]
        for name in sorted(unused):
            print(f"      no longer used on the page: {name} (delete it if you don't need it)")
    if dest != target and dest.exists() and dest.resolve() != src.resolve():
        dest.unlink()  # old flat page, now moved into the folder
    if not copy and src.resolve() != target.resolve():
        src.unlink()


def main() -> None:
    desc, _, examples = __doc__.partition("Usage (from the repo root):")
    p = argparse.ArgumentParser(
        prog="python3 scripts/obsidian-import.py",
        description=desc.strip(),
        epilog="examples (run from the repo root):" + examples.rstrip()
               + "\n\nsections: " + ", ".join(sorted(d.name for d in CONTENT.iterdir() if d.is_dir()))
               + "\nfull guide: scripts/README.md",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--fix", action="store_true", help="fix notes already inside content/ in place")
    p.add_argument("--dry-run", action="store_true", help="show what would change without touching any files")
    p.add_argument("--update", action="store_true",
                   help="replace pages already on the site with the vault version (keeps their front matter)")
    p.add_argument("--rescan", action="store_true", help="search for the vault folders again")
    p.add_argument("--list", action="store_true", help="list the notes in your vault folders")
    p.add_argument("args", nargs="*", metavar="[SECTION] NOTE",
                   help="optional section folder (e.g. theory or theory/layer-3), then one or"
                        " more note names (or files with --fix)")
    if len(sys.argv) == 1:
        p.print_help()
        return
    a = p.parse_args()

    if a.list or a.rescan:
        folders = find_vault_folders(refresh=a.rescan or cache_outdated())
        for f in folders:
            print(f"{f}")
            if a.list:
                for n in sorted(f.rglob("*.md")):
                    print(f"    {n.relative_to(f)}")
        if not a.args:
            return
    if not a.args:
        p.error("give a section and at least one note name")

    if a.fix:
        for f in map(Path, a.args):
            process(f, topic_dir(f.resolve()), copy=False, dry=a.dry_run)
        return

    # First argument is a section if it names a folder under content/.
    first = a.args[0].strip("/")
    if (CONTENT / first).is_dir() and not Path(a.args[0]).expanduser().is_file():
        section, files = first, a.args[1:]
    else:
        section, files = None, a.args
    if not files:
        sys.exit("Give at least one note to import.")
    folders = None
    for name in files:
        path = Path(name).expanduser()
        if not path.is_file():
            folders = folders or find_vault_folders(refresh=cache_outdated())
            matches = find_note(name, folders)
            if not matches:
                print(f"SKIP  no note matching '{name}' in your vault folders (try --list)", file=sys.stderr)
                continue
            if len(matches) > 1:
                print(f"SKIP  '{name}' matches more than one note, be more specific:", file=sys.stderr)
                for m in matches:
                    print(f"        {m}", file=sys.stderr)
                continue
            path = matches[0]
        folders = folders or find_vault_folders(refresh=cache_outdated())
        vsec = vault_section(path, folders)

        if section:
            top = section.split("/")[0]
            if vsec and vsec != top:
                print(f"SKIP  '{path.stem}' is in your vault's {vsec} folder, but you asked for"
                      f" {section}. Leave the section out and the script picks it.", file=sys.stderr)
                continue
            dest_dir = CONTENT / section
            existing = existing_page(dest_dir, path.stem, a.update)
            if existing is False:
                continue
            if existing:
                dest_dir = topic_dir(existing)
            elif section == top and not a.dry_run:
                dest_dir = pick_topic(top, path.stem)
                if dest_dir is None:
                    print(f"SKIP  '{path.stem}': no folder picked.", file=sys.stderr)
                    continue
        else:
            if not vsec:
                print(f"SKIP  can't tell the section for '{path.stem}' from its vault folder."
                      " Give one, e.g. theory/layer-3.", file=sys.stderr)
                continue
            existing = existing_page(CONTENT / vsec, path.stem, a.update)
            if existing is False:
                continue
            if existing:
                dest_dir = topic_dir(existing)
            elif a.dry_run:
                dest_dir = CONTENT / vsec
            else:
                dest_dir = pick_topic(vsec, path.stem)
                if dest_dir is None:
                    print(f"SKIP  '{path.stem}': no folder picked. Give one, e.g. {vsec}/layer-3.",
                          file=sys.stderr)
                    continue
        process(path, dest_dir, copy=True, dry=a.dry_run, update=a.update,
                slug=page_slug(existing) if existing else None)


if __name__ == "__main__":
    main()
