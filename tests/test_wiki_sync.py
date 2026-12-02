"""tools/wiki/sync.py: the copy of docs/wiki into the GitHub wiki leaves the other pages alone."""

import importlib.util
from pathlib import Path

import pytest

SYNC = Path(__file__).resolve().parents[1] / "tools" / "wiki" / "sync.py"
if not SYNC.exists():
    pytest.skip("tools/wiki is not in this tree", allow_module_level=True)
spec = importlib.util.spec_from_file_location("wiki_sync", SYNC)
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


@pytest.fixture
def dirs(tmp_path):
    source, wiki = tmp_path / "source", tmp_path / "wiki"
    (source / "images").mkdir(parents=True)
    (wiki / ".git").mkdir(parents=True)
    (source / "Home.md").write_text("[Guide](Guide) [old](2.-Tutorial)\n")
    (source / "Guide.md").write_text("![x](images/x.png) [cfg](Old-page#a)\n")
    (source / "images" / "x.png").write_bytes(b"png")
    (wiki / "2.-Tutorial.md").write_text("MATLAB page\n")
    (wiki / "Old page.md").write_text("another MATLAB page, with spaces in its name\n")
    return source, wiki


def test_copy_keeps_the_other_pages_and_checks_links(dirs):
    source, wiki = dirs
    assert sync.sync(wiki, source=source) == 0
    assert (wiki / "Guide.md").read_text() == (source / "Guide.md").read_text()
    assert (wiki / "2.-Tutorial.md").read_text() == "MATLAB page\n"
    assert sync.sync(wiki, source=source) == 0          # nothing to do the second time
    (source / "Home.md").write_text("[gone](Missing)\n")
    assert sync.sync(wiki, source=source) == 1          # a link to no page


def test_edit_on_the_web_stops_the_copy(dirs):
    source, wiki = dirs
    sync.sync(wiki, source=source)
    (wiki / "Guide.md").write_text("edited on GitHub\n")
    assert sync.sync(wiki, source=source) == 1
    assert (wiki / "Guide.md").read_text() == "edited on GitHub\n"
    assert sync.sync(wiki, source=source, force=True) == 0
    assert (wiki / "Guide.md").read_text() == (source / "Guide.md").read_text()


def test_removed_page_is_removed_and_name_clashes_stop_the_copy(dirs):
    source, wiki = dirs
    sync.sync(wiki, source=source)
    (source / "Guide.md").unlink()
    (source / "Home.md").write_text("[old](2.-Tutorial)\n")
    (source / "images" / "x.png").unlink()
    assert sync.sync(wiki, source=source) == 0
    assert not (wiki / "Guide.md").exists() and not (wiki / "images" / "x.png").exists()
    (source / "old-page.md").write_text("same page as 'Old page.md' on GitHub\n")
    assert sync.sync(wiki, source=source) == 1


def test_a_heading_that_repeats_the_page_name_is_not_copied(dirs):
    """GitHub shows the page name as the title, so '# Getting started' on top would appear twice."""
    source, wiki = dirs
    (source / "Getting-started.md").write_text("# Getting started\n\nInstall it.\n")
    (source / "Models.md").write_text("# The models\n\nText.\n")      # a different heading stays
    (source / "One-study-two-versions.md").write_text("# One study, two versions\n\nText.\n")
    (source / "Results.md").write_bytes(b"# Results\r\n\r\nText.\r\n")   # a page with Windows line endings
    assert sync.sync(wiki, source=source) == 0
    assert (wiki / "Results.md").read_bytes() == b"Text.\r\n"
    assert (wiki / "Getting-started.md").read_text() == "Install it.\n"
    assert (wiki / "Models.md").read_text() == "# The models\n\nText.\n"
    assert (wiki / "One-study-two-versions.md").read_text() == "Text.\n"
    assert sync.sync(wiki, source=source) == 0                         # and the next copy sees no change
    (wiki / "Getting-started.md").write_text("Install it. Edited on GitHub.\n")
    assert sync.sync(wiki, source=source) == 1
