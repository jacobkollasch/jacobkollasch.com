#!/usr/bin/env python3
"""Bring Obsidian notes into the Hugo site.

For each note it:
  1. adds Hugo front matter if the note has none: a full title with the page
     type ("OSPF Theory", used for the page heading and browser tab) and a
     short linkTitle ("OSPF", used on cards, lists and the sidebar). The topic
     comes from the file name, minus any type prefix like "Theory - ".
     It also asks for an optional one-line description (press Enter to skip)
  2. renames the file to a URL-friendly slug from the topic
     ("Theory - OSPF.md" -> "ospf.md", "Basic Device Setup.md" -> "basic-device-setup.md")
  3. shifts every heading down one level (# -> ##, ## -> ###, ...) so the
     page title stays the only H1; code blocks are left alone
  4. warns about Obsidian-only syntax ([[wikilinks]], ![[embeds]]) that Hugo won't render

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
import os
import re
import shutil
import sys
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CONTENT = REPO / "content"
FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^(#{1,5})(\s)")
WIKILINK = re.compile(r"(!?)\[\[([^\]]+)\]\]")

# Page type added to the full title, by site section ("OSPF" -> "OSPF Theory").
TYPE_LABEL = {
    "config-verify": "Config & Verify",
    "theory": "Theory",
    "labs": "Lab",
}
# Type words a note name may start or end with ("Theory - OSPF", "OSPF - Lab").
TYPE_WORDS = r"(?:config\s*(?:&|and)\s*verify|config|theory|labs?)"
TYPE_PREFIX = re.compile(rf"^\s*{TYPE_WORDS}\s*[-–—:]\s*", re.I)
TYPE_SUFFIX = re.compile(rf"\s*[-–—:]\s*{TYPE_WORDS}\s*$", re.I)


def topic_of(name: str) -> str:
    """Topic from a note name: "Theory - OSPF" -> "OSPF", "OSPF - Lab" -> "OSPF"."""
    topic = TYPE_SUFFIX.sub("", TYPE_PREFIX.sub("", name)).strip()
    return topic or name.strip()


def section_of(dest_dir: Path) -> str:
    """Site section (config-verify, theory, labs) a content folder belongs to."""
    try:
        return dest_dir.resolve().relative_to(CONTENT.resolve()).parts[0]
    except (ValueError, IndexError):
        return ""


def full_title(topic: str, section: str) -> str:
    label = TYPE_LABEL.get(section)
    return f"{topic} {label}" if label else topic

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


def find_page(section: str, slug: str) -> Path | None | bool:
    """The existing page with this slug anywhere in the section.
    None if there is none; False (after printing them) if there are several."""
    hits = sorted((CONTENT / section).rglob(slug + ".md"))
    if len(hits) > 1:
        print(f"SKIP  more than one {slug}.md in content/{section}; delete the extra one"
              " or give the folder, e.g. "
              + str(max(hits, key=lambda h: len(h.parts)).parent.relative_to(CONTENT)) + ":",
              file=sys.stderr)
        for h in hits:
            print(f"        {h.relative_to(REPO)}", file=sys.stderr)
        return False
    return hits[0] if hits else None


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


def front_matter(title: str, link_title: str, description: str = "") -> str:
    fm = f"---\ntitle: {yaml_str(title)}\n"
    if link_title != title:
        fm += f"linkTitle: {yaml_str(link_title)}\n"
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


def process(src: Path, dest_dir: Path, copy: bool, dry: bool, update: bool = False) -> None:
    if src.name == "_index.md":
        return
    topic = topic_of(src.stem)
    title = full_title(topic, section_of(dest_dir))
    dest = dest_dir / (slugify(topic) + ".md")
    text = src.read_text(encoding="utf-8")

    if has_front_matter(text):
        new = text
        action = "rename only (already has front matter)"
    else:
        updating = update and dest.exists() and dest.resolve() != src.resolve()
        desc = "" if (dry or updating) else ask_description(title)
        new = front_matter(title, topic, desc) + shift_headings(text).lstrip("\n")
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

    print(f"{'DRY ' if dry else ''}{src.name} -> {dest.relative_to(REPO)}  [{action}]")
    for bang, target in WIKILINK.findall(new):
        kind = "embed" if bang else "wikilink"
        print(f"      fix by hand: {kind} [[{target}]]")

    if dry:
        return
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest.write_text(new, encoding="utf-8")
    if not copy and src.resolve() != dest.resolve():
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
            process(f, f.resolve().parent, copy=False, dry=a.dry_run)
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
        slug = slugify(topic_of(path.stem))

        if section:
            top = section.split("/")[0]
            if vsec and vsec != top:
                print(f"SKIP  '{path.stem}' is in your vault's {vsec} folder, but you asked for"
                      f" {section}. Leave the section out and the script picks it.", file=sys.stderr)
                continue
            dest_dir = CONTENT / section
            if section == top:
                # Only the section given: use the page's current folder if it exists.
                existing = find_page(top, slug)
                if existing is False:
                    continue
                if existing:
                    dest_dir = existing.parent
                elif not a.dry_run:
                    dest_dir = pick_topic(top, path.stem)
                    if dest_dir is None:
                        print(f"SKIP  '{path.stem}': no folder picked.", file=sys.stderr)
                        continue
        else:
            if not vsec:
                print(f"SKIP  can't tell the section for '{path.stem}' from its vault folder."
                      " Give one, e.g. theory/layer-3.", file=sys.stderr)
                continue
            existing = find_page(vsec, slug)
            if existing is False:
                continue
            if existing:
                dest_dir = existing.parent
            elif a.dry_run:
                dest_dir = CONTENT / vsec
            else:
                dest_dir = pick_topic(vsec, path.stem)
                if dest_dir is None:
                    print(f"SKIP  '{path.stem}': no folder picked. Give one, e.g. {vsec}/layer-3.",
                          file=sys.stderr)
                    continue
        process(path, dest_dir, copy=True, dry=a.dry_run, update=a.update)


if __name__ == "__main__":
    main()
