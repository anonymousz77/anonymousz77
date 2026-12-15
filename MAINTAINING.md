# Maintaining this profile

Everything personal lives in `profile.toml`. Change it there, never in the SVGs.

| You want to change | Edit | Then |
|---|---|---|
| Card text (OS, hobbies, languages, contact) | `profile.toml` | push: the Action redraws the card |
| Hide stars or followers on the card | `profile.toml` → `[stats] hide = ["stars"]` | push |
| Bio, badges, links, sections | `README.md` | push |
| Banner, project cards | `scripts/build_assets.py` | `python scripts/build_assets.py`, then push |
| Portrait | new photo in `private/` | `python scripts/make_ascii.py --src private/<cut-out>.png --bottom-trim 0` (a transparent-background PNG; `scripts/enhance_photo.py` makes one from a portrait photo), push |

## The daily card

`.github/workflows/update-card.yml` runs every day at 04:17 UTC, on demand (Actions tab → *Update profile card* → *Run workflow*), and whenever `profile.toml` or the portrait changes. It reads your numbers with the built-in Actions token (public repositories) and commits the new `assets/card-*.svg`. To count private repositories too, add a fine-grained read-only token as the repository secret `GH_STATS_TOKEN`; the workflow uses it when present.

`cache/stats.json` remembers per-repository counts, so only repositories with new commits are recounted. Repository names in it are hashed, so private names never appear.

Lines of code leave out any single commit that changes more than `loc_commit_cap` lines (default 5,000): datasets, lock files and generated code would otherwise swamp the number.

## Local setup

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt -r requirements-dev.txt
.venv/Scripts/python -m playwright install chromium
.venv/Scripts/python -m pytest
.venv/Scripts/python scripts/update_card.py --sample                # preview numbers
GH_STATS_TOKEN=... .venv/Scripts/python scripts/update_card.py      # live numbers
.venv/Scripts/python preview/build_preview.py <folder>             # mock profile screenshots
```

`private/` (your photo and working files) is git-ignored and never leaves your computer.
