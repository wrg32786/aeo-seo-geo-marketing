#!/usr/bin/env bash
# Organic Discovery installer for macOS and Linux.
#
#   curl -fsSL https://raw.githubusercontent.com/wrg32786/aeo-seo-geo-marketing/main/install.sh | bash
#   bash install.sh [--dir PATH] [--ref TAG_OR_BRANCH] [--codex] [--uninstall]
#
# It clones this repository into a skills folder and runs the doctor. It
# installs no Python packages and edits no shell profile.
# The main() wrapper (so a cut-off download runs nothing) follows install.sh in
# AgriciDaniel/claude-seo (MIT License).
set -euo pipefail

main() {
    local repo="${OD_REPO_URL:-https://github.com/wrg32786/aeo-seo-geo-marketing.git}"
    local ref="${OD_REF-main}"
    local dir="${OD_DIR:-${HOME}/.claude/skills/organic-discovery}"
    local codex_link="${HOME}/.agents/skills/organic-discovery"
    local codex=0 uninstall=0

    while [ $# -gt 0 ]; do
        case "$1" in
            --dir) dir="${2:?--dir needs a path}"; shift 2 ;;
            --ref) ref="${2:?--ref needs a tag or branch}"; shift 2 ;;
            --codex) codex=1; shift ;;
            --uninstall) uninstall=1; shift ;;
            -h|--help) sed -n '2,9p' "$0" 2>/dev/null || true; return 0 ;;
            *) echo "Unknown option: $1" >&2; return 2 ;;
        esac
    done

    # Only ever touch a folder that is this skill.
    is_ours() { [ -f "$1/SKILL.md" ] && grep -q '^name: organic-discovery$' "$1/SKILL.md"; }

    if [ "${uninstall}" -eq 1 ]; then
        # Remove the Codex link only when it points at an install of this skill.
        if [ -L "${codex_link}" ] && is_ours "${codex_link}"; then rm -f -- "${codex_link}"; echo "Removed ${codex_link}"; fi
        if [ ! -e "${dir}" ]; then echo "Nothing installed at ${dir}"; return 0; fi
        if ! is_ours "${dir}"; then echo "Refusing to remove ${dir}: it is not an Organic Discovery install." >&2; return 1; fi
        rm -rf -- "${dir}"
        echo "Removed ${dir}"
        return 0
    fi

    command -v git >/dev/null 2>&1 || { echo "git is required and was not found." >&2; return 1; }
    local python=""
    for candidate in python3 python; do
        if command -v "${candidate}" >/dev/null 2>&1 && "${candidate}" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
            python="${candidate}"; break
        fi
    done
    [ -n "${python}" ] || { echo "Python 3.11 or newer is required and was not found." >&2; return 1; }

    if [ -e "${dir}" ]; then
        if ! is_ours "${dir}" || [ ! -d "${dir}/.git" ]; then
            echo "Refusing to overwrite ${dir}: it exists and is not a git clone of Organic Discovery." >&2
            echo "Move it away, or choose another folder with --dir." >&2
            return 1
        fi
        echo "Updating ${dir}"
        git -C "${dir}" fetch --quiet --tags origin
        if [ -n "${ref}" ]; then git -C "${dir}" checkout --quiet "${ref}"; fi
        git -C "${dir}" pull --quiet --ff-only 2>/dev/null || echo "Not on a branch that can fast-forward; left at ${ref}."
    else
        # Clone to a temp folder first so a failed download leaves nothing behind.
        local tmp
        tmp="$(mktemp -d)"
        # Expanded now: the trap runs after main returns, when the local is gone.
        trap "rm -rf -- '${tmp}'" EXIT
        echo "Downloading Organic Discovery${ref:+ (${ref})}"
        if [ -n "${ref}" ]; then
            git clone --quiet --branch "${ref}" "${repo}" "${tmp}/od"
        else
            git clone --quiet "${repo}" "${tmp}/od"
        fi
        is_ours "${tmp}/od" || { echo "The download is not an Organic Discovery checkout. Nothing was installed." >&2; return 1; }
        mkdir -p -- "$(dirname -- "${dir}")"
        mv -- "${tmp}/od" "${dir}"
    fi

    dir="$(cd -- "${dir}" && pwd)"  # absolute, so the link and the printed commands work from anywhere
    if [ "${codex}" -eq 1 ]; then
        mkdir -p -- "$(dirname -- "${codex_link}")"
        ln -sfn -- "${dir}" "${codex_link}"
        echo "Linked ${codex_link}"
    fi

    echo "Installed at ${dir}"
    "${python}" "${dir}/scripts/od.py" doctor
    cat <<NEXT

Next:
  ${python} "${dir}/scripts/od.py" site https://your-site.example --output ./od-audit
  In Claude Code, ask: "Use Organic Discovery to audit https://your-site.example"
Uninstall: bash "${dir}/install.sh" --uninstall
NEXT
}

main "$@"
