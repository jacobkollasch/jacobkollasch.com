# Scripts

## obsidian-import.py

Turns Obsidian notes into Hugo pages. Run it from the repo root
(`~/jacobkollasch.com`). Needs only Python 3, which ships with Pop!_OS.

Quick help in the terminal (syntax, options and examples):

```bash
python3 scripts/obsidian-import.py -h
```

Running it with no arguments shows the same help.

### What it does to each note

1. **Front matter**: adds a `title` and today's `date` if the note doesn't
   already have front matter. The title is the note's name exactly as you wrote
   it: `OSPF - Theory` stays `OSPF - Theory`. It's used everywhere the page is
   named (heading, browser tab, cards, sidebar). To show something else, edit
   `title:` on the page; `--update` keeps your edit.
2. **File name**: the note's full name and capitals, with hyphens in place of
   spaces and symbols so it works in a URL (`&` becomes `and`).
   `OSPF - Theory.md` becomes `OSPF-Theory.md`. Hugo lowercases URLs, so the
   page is at `/theory/layer-3/ospf-theory/`. You can have as many OSPF notes
   as you like, as long as their names differ.
3. **Headings**: moves every heading down one level (`#` to `##`, `##` to `###`, ...)
   so the page title is the only top-level heading. Lines inside code blocks
   are left alone, so `#` comments in configs are safe.
4. **Images**: finds every image the note shows (`![[Pasted image ....png]]`,
   `![[diagram.png|300]]` or `![alt](diagram.png)`), copies it from your vault
   and rewrites the link as a normal markdown image. The script looks where
   Obsidian does: the attachment folder set in your vault settings
   (`.obsidian/app.json`, yours is `Images`), the note's own folder, then
   anywhere in the vault by file name. File names get the same URL-friendly
   rename (`Pasted image 20261208063102.png` becomes
   `pasted-image-20261208063102.png`). Your vault isn't changed.

   A page with images is saved as a folder (a Hugo "page bundle") with its
   images inside:

   ```
   content/config-verify/network-virtualization/gre-tunnels/
       index.md
       pasted-image-20261207051539.png
       pasted-image-20261208055635.png
   ```

   Hugo requires the page file in such a folder to be called `index.md`, so the
   folder carries the note's name instead (`OSPF-Theory/index.md`). The URL is
   the same as for a single `OSPF-Theory.md` file. If the page was a single file
   before, the script moves it into the folder and deletes the old file.
   `|300` size hints are dropped (the image shows at full width, up to the page
   width); any other text after `|` becomes the image's alt text.
5. **Note embeds**: `![[GRE Tunnels - Theory#High-Level Breakdown]]` is
   replaced with that section of the other note: the heading and everything
   under it, up to the next heading of the same level, the same part Obsidian
   shows. `![[Some Note]]` pulls in the whole note. Images inside the section
   come along too. The site page gets a copy, so after you edit the section in
   the theory note, re-import the config page with `--update` to refresh it.
6. **Private sections**: an `Improvements` (or `Improvement`, or
   `How to improve`) heading at any level and everything nested under it, up to the next heading of the same or a higher level,
   is left off the site page. It stays in your Obsidian note. This also applies
   to embedded notes. Capital letters, bold and a trailing colon don't matter, but
   the spelling does. To keep other notes-to-self private, add their heading
   names to `PRIVATE_SECTIONS` near the top of the script.
7. **Warnings**: lists any `[[wikilinks]]`, any embed it couldn't fill in
   (note or heading not found) and any image it couldn't find. Hugo can't
   render these, so fix them by hand (see below).

A note that already has front matter is only renamed, never shifted again,
so running the script twice on the same file is safe.

### Import from the vault by note name (copies; your vault is untouched)

```bash
python3 scripts/obsidian-import.py "<note name>" [more notes...]
```

The script works out the section from the vault folder the note is in:

| Vault folder      | Site section    |
|-------------------|-----------------|
| `Config & Verify` | `config-verify` |
| `Theory`          | `theory`        |
| `Labs`            | `labs`          |

Anything below that (vendor folders like `Cisco`, topic folders like `L3`) is
ignored, so you can rename or reorganize those freely. For a new page, the
script lists the section's topic folders on the site and asks which one it goes
in. For a page that's already on the site, it finds it wherever it is.

```bash
python3 scripts/obsidian-import.py "Basic Device Setup"
python3 scripts/obsidian-import.py "ospf" "eigrp"
```

You don't need the full path or the `.md`, and case doesn't matter. A partial
name works if only one note matches.

You can still name the section, or the section and topic folder, yourself.
The script refuses if it doesn't match the note's vault folder, so a theory
note can't land in Config & Verify by accident:

```bash
python3 scripts/obsidian-import.py theory/layer-3 "OSPF"
```

Notes in the old **Cisco - Theory - Config - Verify** folder (while it still
exists) need the section given this way, since that folder mixes sections.

A full path to a file still works too.

#### Finding the vault folders

- The first run searches `/mnt` (where the NFS share with your vault is
  mounted), then your home folder, for a `Config & Verify` folder, and uses the
  `Theory` and `Labs` folders next to it. It also picks up the old folders if
  they still exist. It remembers where they are in `scripts/.vault-folders`
  (not committed to git).
- `--list` shows the folders it found and every note in them.
- `--rescan` searches again, for example after you move your vault.
- If the search can't find them, point it at your vault:
  `OBSIDIAN_VAULT=~/path/to/vault python3 scripts/obsidian-import.py --rescan`
- Folder names and their sections are in `VAULT_FOLDERS` near the top of the script.

### Update a page after editing the note in Obsidian

By default the script skips a note whose page already exists on the site, so it
never overwrites anything by accident. Add `--update` to replace the page with
the newer vault version:

```bash
python3 scripts/obsidian-import.py --update "Basic Device Setup"
```

The page's existing front matter (title, date, any `description` you added) is
kept (if it has no description yet, the script offers to add one); only the body is replaced with the vault content, with headings shifted
as usual. Anything you edited by hand in the site copy's body, such as fixed
wikilinks, is replaced, so fix those in the vault note instead if you can.
Use `--dry-run` with it to check first.

Pages imported before the script kept full note names have shorter ones
(`ospf`, `gre-tunnels`). `--update` still finds those and updates them where
they are, without renaming. If you rename a page yourself, use the note's name
(`OSPF-Theory`), or `--update` won't find it.

### Fix notes already copied into `content/` (in place)

```bash
python3 scripts/obsidian-import.py --fix "content/config-verify/Basic Device Setup.md"
python3 scripts/obsidian-import.py --fix content/theory/*.md
```

### Preview first

Add `--dry-run` to either form to see what would change without touching files.

```bash
python3 scripts/obsidian-import.py --dry-run "Basic Device Setup"
```

### After running it

- **Wikilinks**: change `[[Basic Device Security]]` to a normal link using the
  page's new slug: `[Basic Device Security](/config-verify/basic-device-security/)`.
- **Note embeds it couldn't fill in**: check the note name and heading match
  exactly in Obsidian (`![[Note#Heading]]`). Block embeds (`![[Note#^abc123]]`)
  aren't supported; embed the heading instead.
- **Images**: handled by the script. When you re-import with `--update`, images
  are copied again; one you removed from the note is listed as "no longer used",
  so delete that file from the page folder if you don't need it.
- **Commit the images too**: `git add` the whole page folder so the `.png` files
  go up with `index.md`, or the live site shows broken images.
- **Description (optional)**: the script asks for a one-line description when
  it imports a new note (press Enter to skip). It shows under the page's title
  in the home page's recent and pinned lists, and in search results and link
  previews. To add or change one later, edit the `description: ...` line in the
  front matter.
- Check it with `hugo server`, then commit and push.
