#!/usr/bin/env python3
"""Copy the wiki pages of docs/wiki/ into a checkout of the GitHub wiki.

The wiki of a GitHub repository is a separate git repository
(``<repository>.wiki.git``). Its pages of the Python version are written and reviewed in
``docs/wiki/`` of the main repository, next to the code they describe, and
copied to the wiki by this script; other pages of the wiki (those of the
MATLAB simulator) are left as they are.

Usage:
    sync.py WIKI_DIR [--dry-run] [--force]     copy docs/wiki into the wiki checkout WIKI_DIR
    sync.py --live URL                         check the published pages, e.g.
                                               https://github.com/OWNER/REPO/wiki

The copy:

1. reads ``.wilabv2xsim-pages.json`` in the wiki, the list of the files this
   script wrote last time with their SHA-256;
2. stops if one of them was edited or deleted on GitHub since then, or if a
   new page would overwrite a page it did not write: port the edit to
   docs/wiki first, or pass ``--force`` to overwrite;
3. writes the pages and images of docs/wiki, removes the files it wrote
   before that docs/wiki no longer has, and records the new list. A page
   loses its first heading when it repeats the page name, which GitHub
   already shows as the title;
4. checks that every relative link of its pages leads to a page or file of
   the wiki, the pages it does not manage included (broken links in those
   are reported, and do not stop it).

It does not commit: the caller does (``git -C WIKI_DIR add -A`` and commit),
so the change can be read first with ``git -C WIKI_DIR diff``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SOURCE = REPO / "docs" / "wiki"
MANIFEST = ".wilabv2xsim-pages.json"
PATTERNS = ("*.md", "images/*")
# extensions GitHub renders as wiki pages
MARKUP = {".md", ".markdown", ".mdown", ".mkdn", ".mediawiki", ".wiki", ".textile", ".rdoc", ".org",
          ".creole", ".rst", ".asciidoc", ".adoc", ".asc", ".pod"}
LINK = re.compile(r"\]\(([^)#\s]*)(?:#[^)]*)?\)")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_files(source: Path = SOURCE) -> dict[str, Path]:
    files = {}
    for pattern in PATTERNS:
        for p in source.glob(pattern):
            if p.is_file():
                files[p.relative_to(source).as_posix()] = p
    return dict(sorted(files.items()))


def published(rel: str, src: Path) -> bytes:
    """What the wiki gets for ``rel``: the file, without a first ``# heading`` that repeats the page name.

    GitHub shows the page name (the file name with hyphens as spaces) as the title of a wiki
    page, so a first heading with the same words, punctuation aside, would appear twice. In
    docs/wiki the heading stays, for whoever reads the pages there. The blank lines after the heading
    go with it, whether the page has the line endings of Unix or of Windows.
    """
    data = src.read_bytes()
    if "/" not in rel and rel.endswith(".md"):
        first, _, rest = data.decode("utf-8").partition("\n")
        same = re.sub(r"[^0-9a-z]", "", first[2:].lower()) == re.sub(r"[^0-9a-z]", "", Path(rel).stem.lower())
        if first.startswith("# ") and same:   # "One study, two versions" repeats One-study-two-versions
            return rest.lstrip("\r\n").encode("utf-8")
    return data


def page_key(name: str) -> str:
    """The page a link names: GitHub shows spaces of file names as hyphens."""
    return name.replace(" ", "-").lower()


def wiki_files(wiki: Path) -> set[str]:
    return {p.relative_to(wiki).as_posix() for p in wiki.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(wiki).parts}


def broken_links(wiki: Path) -> list[str]:
    """Relative links of the wiki's Markdown pages that lead to no page and no file of the wiki."""
    files = wiki_files(wiki)
    pages = {page_key(Path(f).stem) for f in files if "/" not in f and Path(f).suffix in MARKUP}
    problems = []
    for f in sorted(files):
        if "/" in f or Path(f).suffix != ".md":
            continue
        for target in LINK.findall((wiki / f).read_text(encoding="utf-8", errors="replace")):
            if not target or "://" in target or target.startswith(("mailto:", "/")):
                continue
            # a file (images/x.png, files/x.pdf) or a page, whose name may hold dots (2.-Tutorial)
            if target not in files and page_key(target) not in pages:
                problems.append(f"{f}: no page or file {target!r}")
    return problems


def sync(wiki: Path, *, dry_run: bool = False, force: bool = False, source: Path = SOURCE) -> int:
    if not (wiki / ".git").exists():
        print(f"{wiki} is not a git checkout of the wiki", file=sys.stderr)
        return 2
    manifest_path = wiki / MANIFEST
    before = json.loads(manifest_path.read_text())["files"] if manifest_path.exists() else {}
    new = source_files(source)
    content = {rel: published(rel, src) for rel, src in new.items()}
    digest_of = {rel: hashlib.sha256(data).hexdigest() for rel, data in content.items()}
    conflicts = []
    for rel, digest in before.items():
        target = wiki / rel
        if not target.exists():
            if rel in new:
                conflicts.append(f"{rel}: deleted in the wiki since the last copy")
        elif sha256(target) != digest:
            conflicts.append(f"{rel}: edited in the wiki since the last copy")
    others = {page_key(Path(f).stem): f for f in wiki_files(wiki)
              if "/" not in f and Path(f).suffix in MARKUP and f not in before}
    for rel in new:
        if rel in before:
            continue
        if (wiki / rel).exists() and sha256(wiki / rel) != digest_of[rel]:
            conflicts.append(f"{rel}: a page this script did not write has the same name")
        elif "/" not in rel and others.get(page_key(Path(rel).stem), rel) != rel:
            conflicts.append(f"{rel}: same page name as {others[page_key(Path(rel).stem)]!r}")
    if conflicts:
        print("the wiki changed outside docs/wiki:")
        for c in conflicts:
            print("  " + c)
        if not force:
            print("port those changes to docs/wiki, or pass --force to overwrite them")
            return 1
    added = [r for r in new if r not in before]
    removed = [r for r in before if r not in new]
    changed = [r for r in new if r in before and (not (wiki / r).exists() or sha256(wiki / r) != digest_of[r])]
    for label, items in (("add", added), ("update", changed), ("remove", removed)):
        for r in items:
            print(f"  {label:6s} {r}")
    print(f"{len(added)} added, {len(changed)} updated, {len(removed)} removed, "
          f"{len(new) - len(added) - len(changed)} unchanged")
    if dry_run:
        return 0
    for rel, data in content.items():
        (wiki / rel).parent.mkdir(parents=True, exist_ok=True)
        (wiki / rel).write_bytes(data)
    for rel in removed:
        (wiki / rel).unlink(missing_ok=True)
    manifest_path.write_text(json.dumps(
        {"source": "docs/wiki of the main repository, copied by tools/wiki/sync.py; edit the pages there",
         "files": digest_of}, indent=1) + "\n")
    # broken links stop the copy only in the pages it writes; in the others they are reported
    problems, notes = [], []
    for p in broken_links(wiki):
        (problems if p.split(":", 1)[0] in new else notes).append(p)
    for p in problems:
        print("  " + p)
    for p in notes:
        print("  note, in a page this script does not manage: " + p)
    print(f"links: {len(problems)} problem(s)")
    return 1 if problems else 0


def live(url: str, *, source: Path = SOURCE, attempts: int = 3) -> int:
    """Fetch every page and image of docs/wiki from the published wiki.

    GitHub answers a missing page with a redirect to the list of pages, so a page counts as
    published when it is served at its own address; an image when it is served as an image.
    """
    url = url.rstrip("/")
    failed = []
    targets = [rel for rel in source_files(source) if not rel.startswith("_")]
    for rel in targets:
        page = rel.endswith(".md")
        address = f"{url}/{rel[:-3]}" if page else f"{url}/{rel}"
        expected = {address, url} if rel == "Home.md" else {address}
        ok = False
        for attempt in range(attempts):
            if attempt:
                time.sleep(10)
            try:
                request = urllib.request.Request(address, headers={"User-Agent": "wiki-check"})
                with urllib.request.urlopen(request, timeout=30) as r:
                    final, kind = r.geturl().rstrip("/"), r.headers.get_content_type()
            except urllib.error.URLError:
                continue
            ok = final in expected if page else kind.startswith("image/")
            if ok:
                break
        if not ok:
            failed.append(address)
            print(f"  FAILED {address}")
    print(f"{len(targets) - len(failed)} of {len(targets)} pages and images published")
    return 1 if failed else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("wiki", nargs="?", type=Path, help="checkout of OWNER/REPO.wiki.git")
    ap.add_argument("--dry-run", action="store_true", help="say what would change, write nothing")
    ap.add_argument("--force", action="store_true", help="overwrite pages edited in the wiki")
    ap.add_argument("--live", metavar="URL", help="check the published wiki at URL instead")
    args = ap.parse_args(argv)
    if args.live:
        return live(args.live)
    if args.wiki is None:
        ap.error("give the wiki checkout, or --live URL")
    return sync(args.wiki, dry_run=args.dry_run, force=args.force)


if __name__ == "__main__":
    sys.exit(main())
