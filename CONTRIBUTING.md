# Contributing to WiLabV2Xsim

Thank you for helping. Bug reports, questions, new models and corrections
are all welcome. AI coding agents: read [AGENTS.md](AGENTS.md), the short form
of this file.

## Which branch

This repository holds WiLabV2Xsim in two versions, on separate branches:

- **Python**: the branch `Python-version`, which is the default one, and the
  official version from 7.0. Open Python issues and pull requests here.
- **MATLAB**: the branch `Matlab-version`, described in its README, kept for
  parity and backward compatibility. Pull requests for the MATLAB code go to
  that branch. The branch `Octave-version` runs an older MATLAB code with
  GNU Octave.

Please label an issue `python` or `matlab` when you open it (`matlab` for
Octave too). The wiki page
[Versions and porting](https://github.com/V2Xgithub/WiLabV2Xsim/wiki/Versions-and-porting)
says how the versions relate.

## Reporting a bug

Open an issue with the bug template. The most useful report contains the
command or the Python call, the `config.yaml` and `manifest.json` of the run
folder (they record the configuration, the version and the seed), what you
expected and what happened. `wilabv2xsim check your_config.yaml` often shows
the cause before running.

## Proposing a change

1. Fork the repository and create a branch from the default branch.
2. Install in development mode: `pip install -e ".[dev]"`.
3. Make one change per pull request, with tests. A model change needs a
   test that fails without it; a new model needs a reference (a 3GPP or IEEE
   clause, a paper, or a closed-form result) cited in its docstring.
4. Run `pytest` and make sure every test passes. `tests/test_golden.py`
   fixes the outputs of every preset bit for bit: if your change is meant to
   alter them, run `python tests/test_golden.py` to record the new ones.
5. Open the pull request with the template, and say whether the change
   alters the results of existing presets.

A new mobility model is a `MobilityProvider` and must pass
`wilabv2xsim.mobility.check_provider`; a new channel model is a
`LinkGainProvider`.

Code, comments, docstrings and commit messages are in English. New
parameters go in `src/wilabv2xsim/config.py` with a type, a default, a range
when meaningful and a description: that file is the reference of the
parameters.

## Documentation

The pages of the [wiki](https://github.com/V2Xgithub/WiLabV2Xsim/wiki) are
written in `docs/wiki/`, one Markdown file per page, and reviewed in pull
requests like the code: all of them, the shared **Models** pages included,
except the five under **MATLAB version** in the sidebar, which are edited
on the wiki itself. The Wiki workflow publishes `docs/wiki/` when a release
is published, so the wiki describes the latest release. Please do not edit
the pages of `docs/wiki/` on the wiki itself: the next publication stops
until the edit is brought into `docs/wiki/`.

A change that touches parameters, diagnostics, presets or commands usually
needs a change to the pages too:

```bash
python tools/wiki/build.py              # regenerate Parameter-reference.md and Changelog.md, check the pages
python tools/wiki/build.py --examples   # also run every Python example of the wiki (a few minutes)
python tools/wiki/figures.py            # redraw the figures in docs/wiki/images/
```

`Parameter-reference.md` and `Changelog.md` are generated from `config.py`
and `CHANGELOG.md`: do not edit them by hand. `build.py` checks the pages
against the code: parameter paths, diagnostic codes, presets, commands,
links, anchors and images. CI runs it with `--check --examples`.

## Sign-off (DCO)

Contributions are accepted under the project licence, GPL-3.0-only. To
certify that you wrote the change or have the right to submit it, sign off
every commit according to the [Developer Certificate of Origin
1.1](https://developercertificate.org/):

```bash
git commit -s -m "Explain what changes and why"
```

This adds a `Signed-off-by: Your Name <your@address>` line to the message.

## Conduct

Everyone taking part follows the [code of conduct](CODE_OF_CONDUCT.md).
