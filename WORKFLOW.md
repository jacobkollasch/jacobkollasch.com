# Site update workflow

How to go from a note in Obsidian to a live page on www.jacobkollasch.com.
Run every command from the repo folder (`~/jacobkollasch.com`) unless noted.

> The live site deploys from the `master` branch. Every push to `master` goes live.

## Every time

### 1. Write in Obsidian
Write or edit the note in your vault, inside **Config & Verify**, **Theory** or
**Labs** (any vendor or topic folders below those are fine). The top folder
decides the site section. No front matter needed; the script adds it.

### 2. Get the latest repo
```bash
cd ~/jacobkollasch.com
git checkout master
git pull
```
Always pull before you start, so you're building on the newest version.

### 3. Start the local site
In its own terminal tab:
```bash
hugo server
```
Leave it running. Open **http://localhost:1313** in your browser.
It reloads by itself when files change.

### 4. Bring the note in
In a second terminal tab:
```bash
# new note
python3 scripts/obsidian-import.py "Note Name"

# note that's already on the site and you edited it in Obsidian
python3 scripts/obsidian-import.py --update "Note Name"
```
The section comes from the vault folder the note is in (Config & Verify, Theory or Labs), and for a new note the script asks which topic folder. Forgot the syntax? `python3 scripts/obsidian-import.py -h`

- **No `--rescan` needed for new notes.** The script searches your vault folders
  every run, so new notes are found automatically. Only run `--rescan` if you
  move the vault or rename the Config & Verify, Theory or Labs folders.
- Fix any `[[wikilinks]]` or image embeds the script lists (see `scripts/README.md`).
- Page names: the script gives each page a full `title` with its type
  (`OSPF Theory`, `OSPF Config & Verify`, `OSPF Lab`) for the page heading and
  browser tab, and a short `linkTitle` (`OSPF`) for cards, lists and the sidebar.
  It takes the topic from the note name and drops a type word like `Theory - `,
  so name notes however helps you in Obsidian. The file and URL use the topic (`ospf`).
- The script asks for a one-line description (Enter to skip). It shows under the title in the home page's recent and pinned lists, and in search results and link previews.

#### Adding a photo or screenshot
Phone photos carry hidden location data (GPS) and device info. Strip it before
the image goes into the repo:
```bash
exiftool -all= -overwrite_original photo.jpg
```
Check that nothing is left (no GPS lines should print):
```bash
exiftool photo.jpg | grep -i gps
```

### 5. Check it locally
Look at the page at http://localhost:1313. Check headings, code blocks and links.
- Page missing or stale? Ctrl+C the server and run `hugo server` again.
- Red `ERROR` lines in the server terminal mean the build broke; fix that first.
- Not ready to publish yet? Add `draft: true` to its front matter. Drafts only
  show with `hugo server -D` and never go live.

### 6. Commit and push to GitHub
```bash
git status                        # see what changed
git add content/                  # or name specific files
git commit -m "Add Basic Device Setup config page"
git push
```
`git status` should only show files you meant to change. Don't commit stray
files (installers, downloads) that end up in the folder.

### 7. Netlify builds it
Netlify watches the repo. A push to the **production branch** (`master`)
rebuilds and publishes the live site automatically in a minute or two. Build
settings come from `netlify.toml` in the repo, so there's nothing to click.

Want to preview a bigger change online before it goes live? Work on a separate
branch and open a pull request; Netlify builds a deploy preview for it (below).

### 8. Check the live site
Open www.jacobkollasch.com (or the branch preview URL) and give the page a quick look.
If a build fails, the Netlify dashboard under **Deploys** shows the error log,
and the previous version stays live.

## One-time setup

### Git identity (first commit only)
```bash
git config --global user.name "Jacob Kollasch"
git config --global user.email "your-github-email@example.com"
```
Use the email on your GitHub account so commits link to you. You already
signed in with `gh auth login`, so pushes won't ask for a password.

### exiftool (for stripping photo location data)
```bash
sudo apt install libimage-exiftool-perl
```

### Netlify
In the Netlify dashboard for the site, under **Site configuration → Build & deploy**:
- **Repository:** `jacobkollasch/jacobkollasch.com`.
- **Production branch:** `master`.
- **Build command / publish directory:** leave as they are; `netlify.toml` overrides them
  (`hugo --gc --minify`, publish `public`, Hugo extended 0.170.1).
- **Branch deploys (optional):** add a branch name here and every push to it
  builds a preview at `https://<branch>--<your-site-name>.netlify.app` without
  touching the live site.
- **Deploy previews:** on by default; every pull request gets its own preview link.

## Bigger changes (optional)

For a redesign or anything you want to try online first:

1. `git checkout -b my-change`, make the changes, then `git push -u origin my-change`.
2. On GitHub, open a pull request from `my-change` into `master`.
3. Check the Netlify deploy preview linked on the pull request.
4. Merge it, then `git checkout master && git pull`.

## Quick reference

| Task | Command |
|---|---|
| Get latest | `git pull` |
| Local site | `hugo server` → http://localhost:1313 |
| Include drafts | `hugo server -D` |
| Import new note | `python3 scripts/obsidian-import.py "Note Name"` |
| Update edited note | `python3 scripts/obsidian-import.py --update "Note Name"` |
| List vault notes | `python3 scripts/obsidian-import.py --list` |
| Script help | `python3 scripts/obsidian-import.py -h` |
| Strip photo metadata | `exiftool -all= -overwrite_original photo.jpg` |
| Publish | `git add content/ && git commit -m "..." && git push` |
