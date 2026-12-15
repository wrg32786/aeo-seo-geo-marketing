# Installation

Requirements: Python 3.11 or newer and git. There are no Python packages to install and no browser to download.

Pick one path. They install the same files.

## 1. Claude Code plugin

Inside Claude Code:

```text
/plugin marketplace add wrg32786/aeo-seo-geo-marketing
/plugin install organic-discovery@theaigent
```

On Claude Code 2.1.275 or later, one line does both:

```text
/plugin install organic-discovery --marketplace wrg32786/aeo-seo-geo-marketing
```

Then run `/od doctor`. The plugin adds the `od` command hub, 12 other sub-skills and 6 subagents. Update or remove it from the `/plugin` menu, or from a terminal with `claude plugin update organic-discovery` and `claude plugin uninstall organic-discovery`.

## 2. Installer script

The script clones the repository into `~/.claude/skills/organic-discovery` and runs the doctor. It changes nothing else.

macOS and Linux:

```bash
curl -fsSL https://raw.githubusercontent.com/wrg32786/aeo-seo-geo-marketing/main/install.sh | bash
```

Windows PowerShell:

```powershell
irm https://raw.githubusercontent.com/wrg32786/aeo-seo-geo-marketing/main/install.ps1 | iex
```

To read the script before running it, clone first:

```bash
git clone https://github.com/wrg32786/aeo-seo-geo-marketing.git
bash aeo-seo-geo-marketing/install.sh
```

```powershell
git clone https://github.com/wrg32786/aeo-seo-geo-marketing.git
.\aeo-seo-geo-marketing\install.ps1
```

| Option | `install.sh` | `install.ps1` | Environment |
|---|---|---|---|
| Install folder | `--dir PATH` | `-Dir PATH` | `OD_DIR` |
| Tag or branch (default `main`) | `--ref v0.6.0` | `-Ref v0.6.0` | `OD_REF` |
| Also link for Codex | `--codex` | not available | |
| Remove | `--uninstall` | `-Uninstall` | |

Running the installer again updates an existing install with a fast-forward pull. It refuses to overwrite or remove a folder that is not an Organic Discovery clone.

If PowerShell blocks the script with an execution policy error, run it for this session only:

```powershell
powershell -ExecutionPolicy Bypass -File .\aeo-seo-geo-marketing\install.ps1
```

## 3. One-line git clone

This is the original install and it still works.

```bash
git clone https://github.com/wrg32786/aeo-seo-geo-marketing.git ~/.claude/skills/organic-discovery && python3 ~/.claude/skills/organic-discovery/scripts/validate_skill.py
```

Windows PowerShell:

```powershell
git clone https://github.com/wrg32786/aeo-seo-geo-marketing.git "$HOME\.claude\skills\organic-discovery"
python "$HOME\.claude\skills\organic-discovery\scripts\od.py" doctor
```

For one project only, clone into `.claude/skills/organic-discovery/` inside the project.

## ChatGPT and Codex

Ask `$skill-installer` to install `https://github.com/wrg32786/aeo-seo-geo-marketing`, or:

```bash
bash install.sh --codex        # clones, then links ~/.agents/skills/organic-discovery
```

Codex loads the root `SKILL.md`. The files in `agents/*.md` are Claude Code subagent definitions and Codex does not load them; the sub-skills still work because the root skill routes to them by path.

## Without any agent

```bash
git clone https://github.com/wrg32786/aeo-seo-geo-marketing.git
cd aeo-seo-geo-marketing
python scripts/od.py doctor
python scripts/od.py site https://your-site.example --output output/site
```

## Check the install

```bash
python scripts/od.py doctor
```

Every line should start with `[  ok]`. `[warn]` lines are optional features. `[fail]` lines stop the command with exit code 1. `--network` adds one outbound request to `https://example.com/`.

## Optional: PageSpeed API key

`od.py psi` and `site --psi` work without a key at a low daily quota. For more, enable the PageSpeed Insights API in a Google Cloud project, create an API key, and set it:

```bash
export PAGESPEED_API_KEY=your-key          # macOS, Linux
```

```powershell
$env:PAGESPEED_API_KEY = "your-key"        # this PowerShell session
setx PAGESPEED_API_KEY "your-key"          # every new session
```

## What gets written, and where

| Where | What | Undo |
|---|---|---|
| The install folder | The git clone | `install.sh --uninstall`, `install.ps1 -Uninstall`, or delete the folder |
| `~/.agents/skills/organic-discovery` | A symlink, only with `--codex` | Removed by `--uninstall` |
| The `--output` path you pass | Reports | Delete it |
| `.validation-output/` in the clone | Scratch space for the validators, removed when they exit | Nothing to undo |

Nothing is added to your PATH, your shell profile or your Python environment.
