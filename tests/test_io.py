"""Run provenance recorded in the manifest."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from wilabv2xsim import io
from wilabv2xsim.simulation import run

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git not on PATH")


def _repo(path):
    git = ["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@t",
           "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "init"], check=True)


def _source_tree(root):
    fake = root / "src" / "wilabv2xsim" / "io.py"
    fake.parent.mkdir(parents=True)
    fake.write_text("")
    (root / "pyproject.toml").write_text("")
    return fake


@needs_git
def test_installed_copy_does_not_report_the_enclosing_repository(tmp_path, monkeypatch):
    # a wheel installed in the .venv of someone else's git project
    _repo(tmp_path)
    fake = tmp_path / ".venv" / "lib" / "python3.12" / "site-packages" / "wilabv2xsim" / "io.py"
    fake.parent.mkdir(parents=True)
    fake.write_text("")
    monkeypatch.setattr(io, "__file__", str(fake))
    assert io._git_state() == {"commit": None, "dirty": None}


@needs_git
def test_source_tree_inside_another_repository_is_not_attributed_to_it(tmp_path, monkeypatch):
    # an sdist unpacked in someone else's project and installed in editable mode
    _repo(tmp_path)
    monkeypatch.setattr(io, "__file__", str(_source_tree(tmp_path / "vendor" / "wilabv2xsim-0.1.0")))
    assert io._git_state() == {"commit": None, "dirty": None}


@needs_git
def test_own_checkout_reports_its_commit(tmp_path, monkeypatch):
    root = tmp_path / "wilabv2xsim"
    fake = _source_tree(root)
    _repo(root)
    monkeypatch.setattr(io, "__file__", str(fake))
    state = io._git_state()
    assert len(state["commit"]) == 40
    assert state["dirty"] is True      # the source tree is not committed


def test_manifest_records_the_code_state_at_the_start_of_the_run(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(io, "_git_state", lambda: calls.append(1) or {"commit": f"call{len(calls)}", "dirty": False})
    r = run("validation_aloha", {"simulation.duration_s": 0.3, "simulation.warmup_s": 0.1,
                                 "simulation.output_dir": str(tmp_path)}, write=True)
    manifest = json.loads((Path(r.folder) / "manifest.json").read_text())
    assert manifest["commit"] == "call1" and len(calls) == 1


# ---------------------------------------------------------------- run folders

FAST = {"simulation.duration_s": 0.3, "simulation.warmup_s": 0.1}


def test_two_runs_in_the_same_second_keep_both_results(tmp_path):
    """A campaign with a fixed seed: the second run must not be lost."""
    over = {**FAST, "simulation.output_dir": str(tmp_path)}
    a = run("validation_aloha", over, write=True)
    b = run("validation_aloha", over, write=True)
    assert a.folder != b.folder and a.folder.is_dir() and b.folder.is_dir()
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted([a.folder.name, b.folder.name])


def test_generated_name_tells_seed_and_configuration(tmp_path):
    over = {**FAST, "simulation.output_dir": str(tmp_path), "simulation.seed": 4}
    a = run("validation_aloha", over, write=True)
    b = run("validation_aloha", {**over, "technology.mcs": 5}, write=True)
    assert "-s4-" in a.folder.name
    assert a.folder.name.split("-s4-")[1][:8] != b.folder.name.split("-s4-")[1][:8]


def test_existing_explicit_run_id_fails_before_running(tmp_path, monkeypatch):
    (tmp_path / "mine").mkdir()
    from wilabv2xsim import simulation
    monkeypatch.setattr(simulation.Simulation, "run", lambda self: pytest.fail("the simulation ran"))
    with pytest.raises(FileExistsError):
        run("validation_aloha", {**FAST, "simulation.output_dir": str(tmp_path),
                                 "simulation.run_id": "mine"}, write=True)


@pytest.mark.parametrize("bad", ["a/b", "..", ".", "a\\b"])
def test_run_id_is_a_plain_folder_name(bad):
    from pydantic import ValidationError
    from wilabv2xsim.config import load_config
    with pytest.raises(ValidationError):
        load_config(overrides={"simulation.run_id": bad})


def test_cli_reports_an_existing_run_folder(tmp_path):
    import sys
    (tmp_path / "mine").mkdir()
    out = subprocess.run([sys.executable, "-m", "wilabv2xsim.cli", "run", "validation_aloha",
                          "--set", f"simulation.output_dir={tmp_path}", "--set", "simulation.run_id=mine",
                          "--set", "simulation.duration_s=0.3", "--set", "simulation.warmup_s=0.1"],
                         capture_output=True, text=True)
    assert out.returncode == 2 and "already exists" in out.stderr
