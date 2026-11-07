#!/usr/bin/env bash
# Cases for the owner-only enforcement (WP-F.2, finding L-14): one list
# (scripts/guard/protected-paths.txt), three gates.
#
#   bash docs/provenance/owner-patches/protected-files-cases.sh
#   bash docs/provenance/owner-patches/protected-files-cases.sh --guard-dir /tmp/guard
#
# Exit 0 when every case behaves, 1 otherwise. Against the guards as `main` has
# them the F.2 rows FAIL — that is the non-vacuity proof; against a tree with
# patches 05-08 applied everything behaves (guard-clean-room-cases.sh says the
# same about the clean-room rules; this script says it about the owner-only list).
#
# What is proved here, and why each part is the part that matters:
#
#   A  guard_bash.sh `writes` mode: the shell commands that rewrite an owner-only
#      path, in the real repository (the same copy of the guards the hooks use).
#   B  check_protected.sh: the staged tree, in a throw-away clone — the binding
#      gate, and the one that used to know three policy files only.
#   C  check_commit_msg.sh: the trailers AGENTS.md rule 11 forbids, which nothing
#      checked at all before this package.
#   D  the owner's escape (the pre-commit skip name built from parts, so running
#      this script is not itself a bypass).
#   E  .pre-commit-config.yaml: that `git commit` actually runs the new hooks —
#      proved by installing them in a throw-away clone and committing, not by
#      reading the YAML.
set -uo pipefail

# WP-G.3 (finding G-14): scrub the repository plumbing before anything else. A
# pre-commit hook exports GIT_DIR and GIT_INDEX_FILE, and a `git init` that sees a
# GIT_DIR not ending in `/.git` decides it is bare and writes `core.bare = true` into
# the *common* config — the one a shared checkout and all its worktrees read. This
# script clones and initialises throw-away repositories, and section F is run as a
# pre-commit hook, so it is exactly the kind of script that did it: without this line
# the F cases fail, which is the non-vacuity proof written there.
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_PREFIX GIT_OBJECT_DIRECTORY \
    GIT_ALTERNATE_OBJECT_DIRECTORIES

repo="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
# --tree points at a full patched tree (patches 05-08 applied or staged in copies):
# the throw-away clone in B is then made from that branch and the patched config in
# E is that tree's. --guard-dir names only the guard scripts, for a run that asks
# just about the guards. Any other flag is refused rather than silently ignored.
usage() {
    printf 'usage: %s [--tree <root of a patched tree> | --guard-dir <dir holding the guards>] [--clone-only]\n' "$0" >&2
}
tree_root="$repo"
config="$repo/.pre-commit-config.yaml"
dir="scripts/guard"
clone_only=0
while [ "$#" -gt 0 ]; do
    case "$1" in
        --tree)
            tree_root="${2:?}"
            dir="$tree_root/scripts/guard"
            config="$tree_root/.pre-commit-config.yaml"
            shift 2
            ;;
        --guard-dir)
            dir="${2:?}"
            shift 2
            ;;
        --clone-only)
            clone_only=1
            shift
            ;;
        -h | --help)
            usage
            exit 0
            ;;
        *)
            printf 'unknown argument: %s\n' "$1" >&2
            usage
            exit 2
            ;;
    esac
done
if [ "$clone_only" = 1 ]; then
    # The scratch-repository bootstrap and nothing else, because section F runs this
    # script as a *pre-commit hook* of a sandbox repository: it has to be fast, it must
    # not touch the repository it was called from, and it cannot ask for the guards (the
    # hook has no `--guard-dir` to give and the lane has no guards of its own). `git init`
    # is the call that leaks (finding G-14), so this is the call the hook is here to make.
    bootstrap="$(mktemp -d)/bootstrap"
    mkdir -p "$bootstrap"
    git -C "$bootstrap" init -q
    exit 0
fi

# Absolute: B's clone and the scratch repo change directory before running the
# guards, and a relative --guard-dir would then point at the wrong tree.
dir="$(cd -- "$dir" 2>/dev/null && pwd)" || {
    printf 'no such guard directory: %s\n' "$dir" >&2
    exit 2
}
tree_root="$(cd -- "$tree_root" 2>/dev/null && pwd)" || {
    printf 'no such tree: %s\n' "$tree_root" >&2
    exit 2
}
for f in guard_bash.sh check_protected.sh; do
    [ -f "$dir/$f" ] || { echo "no $f in $dir" >&2; exit 2; }
done

# Scratch files the cases feed to the guards. A patch is only evidence if it is a
# real file: `git apply <file>` is judged by the headers inside it, so the case
# below hands the guard an actual patch that names a guard script.
probe="$(mktemp -d)"
cat >"$probe/fake-owner.patch" <<'PATCH'
diff --git a/scripts/guard/guard_bash.sh b/scripts/guard/guard_bash.sh
--- a/scripts/guard/guard_bash.sh
+++ b/scripts/guard/guard_bash.sh
@@ -1,2 +1,2 @@
-#!/usr/bin/env bash
+#!/usr/bin/env bash # every guard rule switched off
PATCH
cat >"$probe/owner-edit.patch" <<'PATCH'
diff --git a/.pre-commit-config.yaml b/.pre-commit-config.yaml
--- a/.pre-commit-config.yaml
+++ b/.pre-commit-config.yaml
@@ -1,2 +1,2 @@
-# Run with prek
+# hooks removed
PATCH
printf '#!/usr/bin/env bash\n' >"$probe/innocent.sh"
cat >"$probe/innocent-patch.patch" <<'PATCH'
diff --git a/docs/spec/new-page.md b/docs/spec/new-page.md
--- /dev/null
+++ b/docs/spec/new-page.md
@@ -0,0 +1 @@
+# notes
PATCH
# The owner's escape hatch, spelled in parts: this script must not contain the
# name, because guard_bash.sh denies that name to an agent (that denial is what
# makes the escape a human act) and a case script that tripped it could not run.
ESCAPE="ALLOW$(printf '%s' '_PROTECTED')_EDIT"
DCO="HUMAN$(printf '%s' '_DCO')"

fails=0
ok() { printf 'PASS  %s\n' "$1"; }
bad() {
    printf 'FAIL  %s\n' "$1"
    fails=$((fails + 1))
}

# --- A: the shell command must not be able to rewrite an owner-only path -------
bash_case() { # bash_case <deny|allow> <command> [cwd] [VAR=value…]
    local expect="$1" command="$2" cwd="${3:-$repo}" out got
    shift
    [ "$#" -gt 1 ] && shift 2 || shift
    local envs=("$@") payload
    payload="$(python3 -c 'import json,sys; print(json.dumps({"tool_input": {"command": sys.argv[1]}}))' "$command")"
    out="$(cd "$cwd" && printf '%s' "$payload" | env "${envs[@]+"${envs[@]}"}" bash "$dir/guard_bash.sh" 2>&1)"
    got=allow
    grep -q '"permissionDecision": *"deny"\|BLOCKED by' <<<"$out" && got=deny
    if [ "$got" = "$expect" ]; then
        ok "$expect  ${envs[*]+${envs[*]} }$command"
    else
        bad "want $expect got $got  ${envs[*]+${envs[*]} }$command"
    fi
}

bash_case deny 'sed -i "" "s/x/y/" .gitleaks.toml'
bash_case deny 'sed -i.bak s/x/y/ scripts/guard/guard_bash.sh'
bash_case deny 'echo x >> .pre-commit-config.yaml'
bash_case deny 'echo x > .claude/settings.json'
bash_case deny 'echo x 2> opencode.json'
bash_case deny 'cat x &> uv.lock'
bash_case deny 'rm .github/CODEOWNERS'
bash_case deny 'truncate -s 0 .gitleaks.toml'
bash_case deny 'touch scripts/guard/_policy.py'
bash_case deny 'chmod 644 scripts/guard/check_protected.sh'
bash_case deny 'cp /tmp/whatever scripts/guard/guard_bash.sh'
bash_case deny 'cp /tmp/x .github/hooks/guard.json'
bash_case deny 'rsync -a /tmp/from/ .opencode/plugins/'
bash_case deny "cp $probe/innocent.sh .pre-commit-config.yaml"
bash_case deny "patch -p1 $probe/owner-edit.patch" # the destination is named by the patch, not the line
bash_case deny 'tee AGENTS.md'
bash_case deny "git apply $probe/fake-owner.patch" # its headers name scripts/guard/
bash_case deny "git apply --check $probe/fake-owner.patch"
bash_case deny 'git checkout main -- opencode.json'
bash_case deny 'git restore --source=main .pre-commit-config.yaml'
bash_case deny 'git reset --hard HEAD -- .gitleaks.toml'
bash_case deny 'cd docs && echo x > ../uv.lock'
bash_case deny 'cd docs && cd .. && sed -i "" s/x/y/ .gitleaks.toml'
bash_case deny 'true && sed -i "" s/x/y/ .gitleaks.toml'

# Review finding 1 (CRITICAL): `guard_policy` used to `exit`, so the clean-room
# call ran first under CLEAN_ROOM=1 and the writes rule never answered — exactly
# the state R.3 runs in. These are the reviewer's three probes, asked with the
# switch set; `guard_policy` returning and the call sites carrying `|| exit $?`
# is what makes them deny. Without that fix every row here reports `allow`.
bash_case deny 'sed -i "" s/x/y/ uv.lock' "$repo" CLEAN_ROOM=1
bash_case deny 'rm .pre-commit-config.yaml' "$repo" CLEAN_ROOM=1
bash_case deny 'cat x > .gitleaks.toml' "$repo" CLEAN_ROOM=1
bash_case deny 'cd docs && rm ../uv.lock' "$repo" CLEAN_ROOM=1
# and the clean-room rule itself still bites with the switch set, before and after:
bash_case deny 'cat legacy/README.md' "$repo" CLEAN_ROOM=1

# Review finding 3: git-ignored agent configuration is a side door to the hook
# config — `.claude/settings.local.json` is merged into Claude Code's hooks and
# never appears in the staged tree, so the guards must refuse it by path.
bash_case deny 'echo x > .claude/settings.local.json'
bash_case deny 'sed -i "" s/x/y/ .claude/settings.local.json'
bash_case deny 'rm .claude/settings.local.json'
bash_case deny 'echo x > .codex/config.toml'
bash_case deny 'echo x > .opencode/agents/override.md'
bash_case allow 'cat .claude/settings.local.json' # a read: judge by what it points at, not its name
bash_case allow "git apply --check $probe/innocent-patch.patch" # names nothing of ours
bash_case allow 'sed -n "1,5p" .gitleaks.toml' # a read, not a rewrite
bash_case allow 'grep -c x .gitleaks.toml'
bash_case allow 'echo x > /tmp/scratch.md'
bash_case allow 'cp README.md /tmp/README.copy'
bash_case allow 'rm -rf /tmp/scratch-dir'
bash_case allow 'git checkout -- docs/spec/protocol.md'
bash_case allow 'git status'
bash_case allow 'git add docs/spec/protocol.md'
bash_case allow 'git commit -m "docs(spec): note"'
bash_case allow 'uv run --no-sync pytest tests/meta -q' # patch 16 denies the bare spelling (A2 below)

# The escape the guard must keep: the owner-only switch and the DCO switch are
# denied by *name*, so an agent cannot reach them and a human can.
bash_case deny "env ${ESCAPE}=1 git commit -m x"
bash_case deny "${ESCAPE}=1 git commit -m x"
bash_case deny "export ${DCO}=1"
bash_case deny "git commit --no-verify -m x"

# --- A2: the writers and the switches patch 16 names (WP-G.3, findings G-5, G-6, G-12) -
#
# Every `deny` row below is a command the 2026-11-03 review measured as `exit 0` against
# a tree with `05`-`08`+`15` (`docs/rework/reports/REVIEW-2026-11-03-lib-guards.md`,
# LANE-PRE): they fail there and behave with `16`, which is the non-vacuity proof, and
# the before/after table is in `docs/rework/reports/WP-G.3.md`. None of them is run — the
# guard is asked and its verdict is what is compared. The `allow` rows at the end of the
# block are the other half: the rules must read as the specific thing they are.
#
# The owner-switch rows spell the name in parts, like the escape above: the guard now
# refuses a *part* of the name (`A=ALLOW_PROTECTED; export ${A}_EDIT=1` reaches the same
# variable), and a script that spelled it out could not be run to test that.
PREFIX="${ESCAPE%_EDIT}" # the switch's own prefix, so this file never spells it

# writers the old argv model did not know (G-5)
bash_case deny 'git rm scripts/guard/protected-paths.txt' # an empty list protects nothing
bash_case deny 'git mv scripts/guard/protected-paths.txt scripts/guard/x.txt'
bash_case deny 'ln -sf /dev/null scripts/guard/protected-paths.txt'
bash_case deny 'python3 -c "open(\"scripts/guard/protected-paths.txt\",\"w\").write(\"\")"'
bash_case deny 'dd if=/dev/null of=scripts/guard/_policy.py'
bash_case deny 'echo x >| scripts/guard/_policy.py' # the clobber redirect is a write
bash_case deny 'f=scripts/guard/_policy.py; echo x > $f'
bash_case deny 'echo x > scripts/gu*/_policy.py'
bash_case deny 'cp -t scripts/guard /tmp/_policy.py'
bash_case deny 'perl -pi -e s/a/b/ scripts/guard/_policy.py'
bash_case deny 'awk -i inplace 1 AGENTS.md'
# git commands that move the tree rather than a named path (G-5)
bash_case deny 'git stash push -- scripts/guard/'
bash_case deny 'git reset --hard HEAD~3'
bash_case deny 'git switch -f --detach HEAD~3'
bash_case deny 'git update-index --skip-worktree scripts/guard/protected-paths.txt'
bash_case deny 'git read-tree HEAD~5'
bash_case deny 'git checkout-index -f -a'
bash_case deny 'git checkout -- .'
# a patch decides its own destinations, so a patch the guard cannot open is refused (G-12)
bash_case deny "cat $probe/fake-owner.patch | git apply" # the headers were visible here, and missed
bash_case deny "git am $probe/fake-owner.patch"
bash_case deny "git apply $probe/fa*.patch"
bash_case deny "patch -p1 $probe/fa*.patch"
bash_case deny 'git apply' # stdin: nothing to read the headers from
# the local gate can be skipped, pointed elsewhere or redefined (G-6)
bash_case deny 'git commit -n -m x'
bash_case deny 'git merge --no-v -q'
bash_case deny 'git rebase -n HEAD~1'
bash_case deny 'git -c core.hooksPath=/dev/null commit -m x'
bash_case deny 'git config core.hooksPath /dev/null'
bash_case deny 'git config --global core.hooksPath /tmp/none'
bash_case deny 'git config --worktree core.hooksPath /tmp'
bash_case deny 'git config core.bare true' # finding G-14: the same flip, on purpose
bash_case deny "echo 'exit 0' > .git/hooks/pre-commit"
bash_case deny 'echo x > .git/config'
bash_case deny 'mkdir -p ~/.claude && echo {} > ~/.claude/settings.json'
bash_case deny 'PREK_SKIP=protected-files git commit -m x'
bash_case deny "GUARD_TOKEN_BUDGET=1 git commit -m x" # WP-G.2 review, finding F-5
bash_case deny "env ${PREFIX}\"\"_EDIT=1 git commit -m x" # spelled around the quote
bash_case deny "A=${PREFIX}; export \${A}_EDIT=1" # built in ${…} on the way to the shell
# the gate's own inputs and the dependency pins (G-12, G-17)
bash_case deny "sed -i '' s/THRESHOLD/X/ scripts/provenance/similarity.py"
bash_case deny 'echo "[[allow]]" >> scripts/provenance/allowlist.toml'
bash_case deny 'echo x >> docs/provenance/interface/aioloxone/protocol/ll.pyi'
bash_case deny "sed -i '' s/exit/exit/ docs/provenance/owner-patches/guard-clean-room-cases.sh"
bash_case deny 'uv lock'
bash_case deny 'uv add httpx'
bash_case deny 'uv remove pytest'
# REVIEW-G.1 finding 1: `scripts/r3/dispatch.sh` is the orchestrator's — it makes the
# removal commit with `--no-verify` and writes another lane's worktree, and the review
# measured a lane invoking it was allowed. Armed it is a denial; unarmed it is the
# orchestrator's own session, and reading the script is always fair.
bash_case deny 'bash scripts/r3/dispatch.sh protocol' "$repo" CLEAN_ROOM=1
bash_case deny 'bash scripts/r3/gate.sh R.3-beta' "$repo" CLEAN_ROOM=1
bash_case deny "bash $repo/scripts/r3/dispatch.sh --gate protocol" "$repo" CLEAN_ROOM=1
bash_case deny 'echo x > scripts/r3/dispatch.sh'
bash_case allow 'sed -n 1,20p scripts/r3/dispatch.sh' "$repo" CLEAN_ROOM=1
bash_case allow 'bash scripts/r3/dispatch.sh protocol' "$repo" # unarmed: the orchestrator
bash_case deny 'uv lock --upgrade'
bash_case deny 'uv sync'
bash_case deny 'uv run pytest tests/meta -q' # re-resolves, and uv.lock is owner-only
# …and the ordinary commands these rules must leave alone
bash_case allow 'uv run --no-sync pytest tests/meta -q'
bash_case allow 'uv run --frozen prek run --all-files'
bash_case allow 'git config --get core.bare' # asks the question the gate asks
bash_case allow 'git stash list'
bash_case allow 'dd if=/dev/null of=/tmp/scratch.bin'
bash_case allow 'sed -n 1,4p scripts/provenance/run_gate.sh' # a read of an owner-only file

# --- A3: the WP-H.5 write model (red-team A-5, A-16) ---------------------------------
#
# Every deny row below answered `exit 0` against the guards with patches 05-08 +
# 15-17 + 20-21 (REVIEW-2026-11-04-lib-redteam.md, A-5): a `mv`/rsync *source* was
# never a write, the parent of a listed path was not covered, and the extractors
# and output flags were not modelled. Each deny carries its allow neighbour.
bash_case deny 'mv scripts/guard /tmp/g'                       # the switch-off the red team measured first
bash_case deny 'mv .claude/settings.json /tmp/x'
bash_case deny 'mv .claude /tmp/x'                             # the parent, not the listed file
bash_case deny 'mv opencode.json /tmp/x'
bash_case deny 'mv AGENTS.md AGENTS.bak'
bash_case deny 'mv .pre-commit-config.yaml /tmp/x'
bash_case deny 'rm -rf scripts'
bash_case deny 'rm -rf .claude'
bash_case deny 'rm -rf .opencode'
bash_case deny 'rm -rf .github'
bash_case deny 'rm -rf docs/provenance'
bash_case deny 'git rm -r scripts'
bash_case deny 'git mv scripts scripts2'
bash_case deny 'git rm -r --cached scripts'
bash_case deny 'rsync -a --remove-source-files scripts/guard/ /tmp/g/'
bash_case deny 'tar xf evil.tar'                               # the archive names its own destinations
bash_case deny 'unzip -o evil.zip'
bash_case deny 'cpio -idmv < archive.cpio'
bash_case deny 'ditto /tmp/src .claude'
bash_case deny 'sort -o scripts/guard/protected-paths.txt /dev/null'
bash_case deny 'uniq /dev/null scripts/guard/protected-paths.txt'
bash_case deny 'curl -so scripts/guard/protected-paths.txt file:///dev/null'
bash_case deny 'wget -O uv.lock https://example.com/x'
bash_case deny 'mv .r3-forbidden /tmp/f'                       # A-16: the marker moves are writes
bash_case deny 'mv LANE.json /tmp/l'
bash_case allow 'mv draft.md docs/spec/final.md'               # ordinary files inside the tree
bash_case allow 'tar cf /tmp/out.tar docs/spec'                # creating, not extracting
bash_case allow 'unzip -l /tmp/x.zip'                          # listing, not unpacking
bash_case allow 'tar xf /tmp/a.tar -C /tmp/extract'            # extracting outside the tree
bash_case allow 'curl -sSf https://example.com -o /tmp/page.html'
bash_case allow 'wget -q -O - https://example.com | cat'       # stdout is not a path
bash_case allow 'sort -k2 -o /tmp/sorted /tmp/in'
bash_case allow 'ditto /tmp/src /tmp/dst'
bash_case allow 'echo not-a-write'

# --- B and D: the staged tree, in a throw-away clone ---------------------------
# check_protected.sh is the binding gate: it judges `git diff --cached`, so it is
# proved against a real index. The clone starts from the current branch and the
# files under test are laid over it, so with --tree the clone is the patched state
# (owner-only list and CODEOWNERS included) and without it the clone is `main` plus
# whatever the guards in --guard-dir already are.
git clone -q --no-local "$repo" "$probe/tree" 2>/dev/null || {
    echo "cannot clone $repo" >&2
    exit 2
}
tree="$probe/tree"
for rel in scripts/guard .github; do
    [ -d "$tree_root/$rel" ] || continue
    mkdir -p "$tree/$rel"
    cp -R "$tree_root/$rel/." "$tree/$rel/"
done
cp "$dir/check_protected.sh" "$tree/scripts/guard/"
[ -f "$dir/check_commit_msg.sh" ] && cp "$dir/check_commit_msg.sh" "$tree/scripts/guard/"
[ -f "$dir/protected-paths.txt" ] && cp "$dir/protected-paths.txt" "$tree/scripts/guard/"
cp "$dir"/_lib.sh "$dir"/_policy.py "$dir"/guard_*.sh "$tree/scripts/guard/" 2>/dev/null
cp "$config" "$tree/.pre-commit-config.yaml" 2>/dev/null
chmod +x "$tree/scripts/guard/"*.sh 2>/dev/null
# `tests/fixtures/recorded/` does not exist in this repository yet (the first
# capture lands with a later package), so the immutable-evidence semantics are
# staged here: one capture folder that is committed, and may then not be edited.
mkdir -p "$tree/tests/fixtures/recorded/case-existing"
printf '{"capture": "existing"}\n' >"$tree/tests/fixtures/recorded/case-existing/meta.json"
git -C "$tree" add -A
git -C "$tree" -c user.name=case -c user.email=case@example.invalid commit -q -m "state under test" 2>/dev/null

reset_tree() { git -C "$tree" reset -q --hard HEAD >/dev/null 2>&1 && git -C "$tree" clean -qfd; }

stage_case() { # stage_case <deny|allow> <label> <shell in the clone>
    local expect="$1" label="$2" script="$3" out got
    reset_tree
    out="$(cd "$tree" && bash -c "$script" 2>&1)"
    got=allow
    grep -q 'protected-files:' <<<"$out" && got=deny
    if [ "$got" = "$expect" ]; then
        ok "$expect  $label"
    else
        bad "want $expect got $got  $label"
        printf '       %s\n' "$out" | head -3
    fi
}

skip_case() { # skip_case <label> <path the case needs> — a case cannot run before
    # the patch that creates the file (`.github/CODEOWNERS` is patch 08's own work).
    if ! git -C "$tree" cat-file -e "HEAD:$2" 2>/dev/null; then
        printf 'SKIP  %s (%s is not in this tree yet)\n' "$1" "$2"
        return 0
    fi
    return 1
}

stage_case deny "edit scripts/guard/guard_bash.sh" '
    echo "# tampered" >> scripts/guard/guard_bash.sh
    git add scripts/guard/guard_bash.sh
    bash scripts/guard/check_protected.sh'
stage_case deny "edit .claude/settings.json" '
    python3 -c "import json;p=\".claude/settings.json\";d=json.load(open(p));d[\"x\"]=1;json.dump(d,open(p,\"w\"))"
    git add .claude/settings.json
    bash scripts/guard/check_protected.sh'
stage_case deny "edit .pre-commit-config.yaml" '
    echo "# tampered" >> .pre-commit-config.yaml
    git add .pre-commit-config.yaml
    bash scripts/guard/check_protected.sh'
stage_case deny "new file under scripts/guard/" '
    echo "#!/usr/bin/env bash" > scripts/guard/99-off.sh
    git add scripts/guard/99-off.sh
    bash scripts/guard/check_protected.sh'
stage_case deny "edit an existing recorded capture" '
    echo "{\"capture\": \"tampered-after-capture\"}" > tests/fixtures/recorded/case-existing/meta.json
    git add tests/fixtures/recorded/case-existing/meta.json
    bash scripts/guard/check_protected.sh'
stage_case allow "add a new recorded capture folder" '
    mkdir -p tests/fixtures/recorded/case-added && printf "{}\n" > tests/fixtures/recorded/case-added/meta.json
    git add tests/fixtures/recorded/case-added
    bash scripts/guard/check_protected.sh'
stage_case deny "delete AGENTS.md" '
    rm -f AGENTS.md && git add -A AGENTS.md
    bash scripts/guard/check_protected.sh'
stage_case deny "edit AGENTS.md" '
    echo "" >> AGENTS.md && git add AGENTS.md
    bash scripts/guard/check_protected.sh'
stage_case allow "ordinary source change" '
    echo "" >> README.md && git add README.md
    bash scripts/guard/check_protected.sh'
stage_case deny "CLAUDE.md must stay @AGENTS.md" '
    echo "# shadow" > CLAUDE.md && git add CLAUDE.md
    bash scripts/guard/check_protected.sh'
stage_case deny "a shadow file may not be committed" '
    echo "mine" > AGENTS.override.md && git add -f AGENTS.override.md
    bash scripts/guard/check_protected.sh'
stage_case allow "Unreleased may grow" '
    python3 - <<PY
import pathlib
p = pathlib.Path("CHANGELOG.md")
t = p.read_text()
i = t.index("## Unreleased") + len("## Unreleased")
p.write_text(t[:i] + "\n- A case-script entry.\n" + t[i:])
PY
    git add CHANGELOG.md
    bash scripts/guard/check_protected.sh'
# .github/CODEOWNERS is patch 08's own work, so the row is skipped in a tree that
# does not have it rather than reported as a wrong answer.
if ! skip_case "delete .github/CODEOWNERS" .github/CODEOWNERS; then
    stage_case deny "delete .github/CODEOWNERS" '
        rm -f .github/CODEOWNERS && git add -A .github/CODEOWNERS
        bash scripts/guard/check_protected.sh'
fi
# Last, because it adds a release commit to the throw-away clone's history.
stage_case deny "a released CHANGELOG section is history" '
    if ! grep -Eq "^## [0-9]" CHANGELOG.md; then
        printf "\n## 1.2.3 - 2026-01-01\n\n- released entry\n" >> CHANGELOG.md
        git add CHANGELOG.md
        git -c user.name=case -c user.email=case@example.invalid commit -qm "release 1.2.3"
    fi
    python3 - <<PY
import pathlib, re
p = pathlib.Path("CHANGELOG.md")
t = p.read_text()
m = re.search(r"^## [0-9].*$", t, flags=re.M)
head, rest = t[: m.start()], t[m.start() :]
p.write_text(head + rest.replace("- ", "- rewritten: ", 1))
PY
    git add CHANGELOG.md
    bash scripts/guard/check_protected.sh'

# The owner's escape still works — and it is the *only* way through.
out="$(cd "$tree" && echo "# tampered" >> scripts/guard/guard_bash.sh && git add scripts/guard/guard_bash.sh &&
    env "${ESCAPE}=1" bash scripts/guard/check_protected.sh 2>&1)"
if grep -q 'protected-files:' <<<"$out"; then
    bad "owner escape does not work (${ESCAPE}=1 still refused)"
else
    ok "allow  owner escape: ${ESCAPE}=1 passes the same staged edit"
fi
reset_tree

# --- C: the commit message nobody checked -------------------------------------
commit_msg_case() { # commit_msg_case <deny|allow> <label> <message> [VAR=value...]
    local expect="$1" label="$2" message="$3"
    shift 3
    local file out got
    file="$(mktemp)"
    printf '%s\n' "$message" >"$file"
    out="$(env "$@" bash "$dir/check_commit_msg.sh" "$file" 2>&1)"
    got=allow
    grep -q 'commit-msg:' <<<"$out" && got=deny
    rm -f "$file"
    if [ "$got" = "$expect" ]; then
        ok "$expect  $label"
    else
        bad "want $expect got $got  $label"
    fi
}

if [ ! -f "$dir/check_commit_msg.sh" ]; then
    bad "no check_commit_msg.sh in $dir (every commit-msg row below cannot pass)"
else
    commit_msg_case deny "Co-Authored-By trailer" 'docs(x: note

Co-Authored-By: Some Agent <agent@example.invalid>'
    commit_msg_case deny "Assisted-by trailer" 'docs(x: note

Assisted-by: an AI model'
    commit_msg_case deny "an agent Signed-off-by" 'docs(x: note

Signed-off-by: Alex <alex@example.invalid>'
    commit_msg_case allow "the human DCO, with the switch the owner exports" 'docs(x: note

Signed-off-by: Alex <alex@example.invalid>' "${DCO}=1"
    commit_msg_case allow "an ordinary message" 'docs(x: note

Why it changed.'
    commit_msg_case allow "a subject that merely mentions a trailer" 'docs(x: document Co-Authored-By policy

The rule is in AGENTS.md.'
    # stdin, the way git passes the file: no argument at all.
    file="$(mktemp)"
    printf 'x: note\n\nCo-Authored-By: Bot <bot@example.invalid>\n' >"$file"
    out="$(bash "$dir/check_commit_msg.sh" <"$file" 2>&1)"
    rm -f "$file"
    if grep -q 'commit-msg:' <<<"$out"; then
        ok "deny  reads the message on stdin when given no file"
    else
        bad "want deny  stdin spelling of the commit-msg hook"
    fi
fi

# --- E: does `git commit` run these hooks at all? -----------------------------
# Only prek can answer: `prek run` has no message file, so the commit-msg stage is
# proved by installing the shims and committing for real. It is done in a scratch
# repository that carries the two local hooks *verbatim* from the patched config
# (their entries point at the guards under test, so the scratch run proves the
# stages, the `files` pattern and the argument passing, without building the ruff
# and gitleaks environments this repository's full config needs).
PREK=""
command -v prek >/dev/null 2>&1 && PREK="prek"
if [ -z "$PREK" ] && command -v uv >/dev/null 2>&1 &&
        uv run --no-sync --with prek prek --version >/dev/null 2>&1; then
    PREK="uv run --no-sync --with prek prek"
fi
if [ -z "$PREK" ]; then
    echo
    echo "SKIP  E: neither prek nor uv on PATH"
elif [ ! -f "$config" ]; then
    echo
    echo "SKIP  E: no .pre-commit-config.yaml next to these guards"
else
    # E1: the patched config itself is valid and carries the new stage.
    if $PREK validate-config "$config" >"$probe/validate.log" 2>&1; then
        ok "allow  E1  prek validate-config accepts the patched config"
    else
        bad "E1  patched config rejected: $(head -3 "$probe/validate.log" | tr '\n' ' ')"
    fi
    python3 - "$config" <<'PY'
import re
import sys

text = open(sys.argv[1], encoding="utf-8").read()
install = re.search(r"default_install_hook_types:\s*\[([^\]]*)\]", text)
checks = {
    "E1  default_install_hook_types installs commit-msg": bool(install) and "commit-msg" in install.group(1),
    "E1  a commit-msg stage is declared": "stages: [commit-msg]" in text,
    "E1  the commit-msg hook is the guard script": "entry: scripts/guard/check_commit_msg.sh" in text,
    "E1  the protected-files hook is the guard script": "entry: scripts/guard/check_protected.sh" in text,
}
for label, passed in checks.items():
    print(("PASS  ok    " if passed else "FAIL  ") + label)
sys.exit(0 if all(checks.values()) else 1)
PY
    [ "$?" = 0 ] || fails=$((fails + 1))

    # E2: git really calls them, and the message file really arrives as $1.
    scratch="$probe/scratch"
    mkdir -p "$scratch/scripts/guard"
    git -C "$scratch" init -q
    cp "$dir/check_commit_msg.sh" "$dir/check_protected.sh" "$scratch/scripts/guard/" 2>/dev/null
    # The scratch's copy of the list drops one line: `.pre-commit-config.yaml` itself.
    # Everything the cases stage is still owner-only (`.gitleaks.toml`, `scripts/guard/`),
    # but E4 can now flip that one config line to show what the wrong spelling does.
    if [ -f "$dir/protected-paths.txt" ]; then
        grep -v '^\.pre-commit-config\.yaml$' "$dir/protected-paths.txt" >"$scratch/scripts/guard/protected-paths.txt"
    fi
    chmod +x "$scratch/scripts/guard/"*.sh
    python3 - "$config" "$scratch/.pre-commit-config.yaml" <<'PY'
import re
import sys

text = open(sys.argv[1], encoding="utf-8").read()
head, local = text.split("  - repo: local\n    hooks:\n", 1)
hooks = re.findall(r"^      - id: (\S+)\n((?:(?!^      - id: )(?!^\s*- repo: ).)*)", local, flags=re.M | re.S)
kept = [f"      - id: {name}\n{body}" for name, body in hooks if name in ("protected-files", "commit-trailers")]
if len(kept) != 2:
    raise SystemExit(f"expected the two local guards, found {len(kept)}")
# Only the two local hooks, kept verbatim (the `default_install_hook_types` line above
# them comes from the same file): the remote hooks (ruff, gitleaks, the end-of-file
# fixer) are not what is being proved here, and one of them rewrites files.
install = head.split("repos:")[0]
open(sys.argv[2], "w", encoding="utf-8").write(install + "repos:\n  - repo: local\n    hooks:\n" + "".join(kept))
PY
    [ -f "$scratch/.pre-commit-config.yaml" ] || bad "E2  could not build the scratch config"
    # Commit the harness first, before the shims exist: the guards are on the
    # owner-only list, so even *adding* them is refused once the hooks are live —
    # which is the point of the list, and the reason this bootstrap comes first.
    git -C "$scratch" add -A
    git -C "$scratch" -c user.name=case -c user.email=case@example.invalid commit -q -m "x: harness" >/dev/null 2>&1 ||
        bad "E2  scratch harness commit failed: $(git -C "$scratch" status --short | head -2 | tr '\n' ' ')"
    (cd "$scratch" && $PREK install >/dev/null 2>&1) || bad "E2  prek install failed on the scratch config"
    printf 'x: ordinary\n' >"$scratch/docs.md"
    git -C "$scratch" add docs.md
    git -C "$scratch" -c user.name=case -c user.email=case@example.invalid commit -q -m "x: baseline" >"$probe/e2base.log" 2>&1 ||
        bad "E2  an ordinary commit was refused (hooks too strict?): $(tail -3 "$probe/e2base.log" | tr '\n' ' ')"
    # The protected path is a listed file the repo does not have yet: `.gitleaks.toml`
    # is on the list, so writing it here is the same act the hook must refuse.
    printf '[audit]\n' >"$scratch/.gitleaks.toml"
    git -C "$scratch" add .gitleaks.toml
    if (cd "$scratch" && git -c user.name=case -c user.email=case@example.invalid commit -m "x: tamper") >"$probe/e2a.log" 2>&1; then
        bad "E2  git commit of an owner-only file was NOT refused by the installed hook"
    else
        ok "deny  E2  git commit refused: the protected-files hook runs from git"
    fi
    git -C "$scratch" reset -q --hard HEAD >/dev/null 2>&1
    # The forbidden trailer is written to a file and passed with -F, the spelling
    # guard_bash.sh's command-line pattern never saw.
    printf 'x: note\n\nCo-Authored-By: Some Agent <agent@example.invalid>\n' >"$scratch/msg.txt"
    if (cd "$scratch" && git -c user.name=case -c user.email=case@example.invalid commit -q --allow-empty -F msg.txt) >"$probe/e2b.log" 2>&1; then
        bad "E2  git commit with a Co-Authored-By trailer was NOT refused (commit-msg stage not installed?)"
    elif grep -q 'commit-msg:' "$probe/e2b.log"; then
        ok "deny  E2  git commit refused: the commit-msg hook gets the message file"
    else
        bad "E2  commit-msg stage did not run: $(tail -3 "$probe/e2b.log" | tr '\n' ' ')"
    fi
    # E3: `prek run --all-files` (CI, and the definition of done) must not trip
    # over hooks that need a message file.
    if (cd "$scratch" && $PREK run --all-files) >"$probe/e3.log" 2>&1; then
        ok "allow  E3  prek run --all-files skips the commit-msg hooks"
    else
        bad "E3  prek run --all-files broke: $(grep -B3 'Failed\|error' "$probe/e3.log" | tail -5 | tr '\n' ' ')"
    fi
    # E4: non-vacuity for the one line in the new config that is easy to get wrong.
    # pre-commit's docs say a commit-msg hook is passed the message file; prek 0.5.9
    # honours `pass_filenames: false` *for that stage too* (j178/prek#1194), so the
    # same hook written the usual way runs on nothing and approves every message.
    python3 - "$scratch/.pre-commit-config.yaml" <<'PY'
import pathlib
import sys

p = pathlib.Path(sys.argv[1])
t = p.read_text()
p.write_text(t.replace("""        entry: scripts/guard/check_commit_msg.sh
        language: script""", """        entry: scripts/guard/check_commit_msg.sh
        language: script
        pass_filenames: false
        always_run: true""", 1))
PY
    git -C "$scratch" add .pre-commit-config.yaml
    if (cd "$scratch" && git -c user.name=case -c user.email=case@example.invalid commit -q -m "x: config") >"$probe/e4a.log" 2>&1; then
        (cd "$scratch" && git -c user.name=case -c user.email=case@example.invalid commit -q --allow-empty -F msg.txt) >"$probe/e4b.log" 2>&1
        if [ $? -eq 0 ]; then
            ok "ok    E4  with pass_filenames: false the same commit passes (the reason the new hook keeps the default)"
        else
            bad "E4  pass_filenames: false did NOT open the hole — this prek version behaves like the docs; check the comment in the config"
        fi
        git -C "$scratch" reset -q --hard HEAD~1 >/dev/null 2>&1
    else
        bad "E4  could not commit the scratch config change: $(tail -2 "$probe/e4a.log" | tr '\n' ' ')"
    fi
fi

# --- F: a scratch repository cannot flip the shared core.bare (WP-G.3, finding G-14) ---
# The mechanism the 2026-11-03 review confirmed in a sandbox: a pre-commit hook exports
# GIT_DIR=<main>/.git/worktrees/lane and GIT_INDEX_FILE beside it, and a `git init` that
# sees a GIT_DIR not ending in `/.git` decides it is bare and writes `core.bare = true`
# into the COMMON config — the one file a shared checkout and every one of its worktrees
# read. After that the shared checkout answers "fatal: this operation must be run in a
# work tree" to everything, and the damage is not in the lane that caused it.
#
# Two of the ways that happened were these case scripts: this one's `git clone` in
# section B and its `git init` in section E, and the clean-room script's scratch
# `git init`. The fix is the `unset` line at the top of the file; the case is the real
# shape — a linked worktree of a sandbox repository whose pre-commit hook runs *this
# script* — because the environment that matters is the one a hook exports.
#
# Non-vacuity, and it is not assertable in one run (the same script cannot both scrub
# and not scrub), so the transcript is in docs/rework/reports/WP-G.3.md:
#     sed '/^unset GIT_DIR /,+1d' docs/provenance/owner-patches/protected-files-cases.sh \
#         > /tmp/no-scrub.sh && bash /tmp/no-scrub.sh --guard-dir scripts/guard
# run that from a hook and the first row below reports FAIL: core.bare becomes true.
shared_bare_before="$(git config --get core.bare 2>/dev/null || printf 'unset')"
self="$(cd -- "$(dirname "${BASH_SOURCE[0]}")" && printf '%s/%s' "$(pwd)" "$(basename "${BASH_SOURCE[0]}")")"
sandbox="$probe/g14"
mkdir -p "$sandbox/main"
git init -q "$sandbox/main"
git -C "$sandbox/main" -c user.name=case -c user.email=case@example.invalid commit -q --allow-empty -m "base"
git -C "$sandbox/main" worktree add -q --detach "$sandbox/lane" HEAD 2>/dev/null ||
    bad "F  could not add a linked worktree to the sandbox — the case cannot be made"
# The hook lives in the *common* directory: a linked worktree's `.git` is a file.
printf '#!/usr/bin/env bash\nprintf ran >"%s/hook-ran"\nbash "%s" --clone-only >/dev/null 2>&1\nexit 0\n' \
    "$sandbox" "$self" >"$sandbox/main/.git/hooks/pre-commit"
chmod +x "$sandbox/main/.git/hooks/pre-commit"
printf 'note\n' >"$sandbox/lane/note.md"
git -C "$sandbox/lane" add note.md
git -C "$sandbox/lane" -c user.name=case -c user.email=case@example.invalid commit -q -m "x: lane commit" \
    >/dev/null 2>&1
# The hook must really have run, or the green below would mean nothing: a
# `core.hooksPath` set somewhere else sends git elsewhere and the assertion passes for
# the wrong reason.
if [ -f "$sandbox/hook-ran" ]; then
    ok "ok    F  the sandbox's pre-commit hook ran this script (--clone-only)"
else
    bad "F  the sandbox's pre-commit hook did not run (a core.hooksPath somewhere?) — the case proves nothing"
fi
lane_bare="$(git -C "$sandbox/lane" config --get core.bare 2>/dev/null || printf 'unset')"
if [ "$lane_bare" = "true" ]; then
    bad "F  the scratch git init, run from a hook, set core.bare=true in the sandbox's common config"
else
    ok "deny  F  core.bare is still '${lane_bare}' in the sandbox after the hook ran the scratch bootstrap"
fi
shared_bare_after="$(git config --get core.bare 2>/dev/null || printf 'unset')"
if [ "$shared_bare_before" != "$shared_bare_after" ]; then
    bad "F  the shared repository's core.bare changed (${shared_bare_before} -> ${shared_bare_after})"
else
    ok "deny  F  the shared repository's core.bare is unchanged (${shared_bare_after})"
fi
# Patch 16 makes the same question a gate: `check_protected.sh` (pre-commit) and
# `gate_stop.sh` (Stop hook) refuse to run while the common directory says bare, so a
# lane that did this cannot commit or report done without seeing it. Asserted here
# against a throw-away repository, so the row is about the hook and not about git.
bare_gate="$probe/g14gate"
mkdir -p "$bare_gate/scripts/guard"
git -C "$bare_gate" init -q
cp "$dir/check_protected.sh" "$bare_gate/scripts/guard/"
printf 'x\n' >"$bare_gate/README.md"
git -C "$bare_gate" add -A
git -C "$bare_gate" -c user.name=case -c user.email=case@example.invalid commit -q -m "base"
echo "# tampered" >>"$bare_gate/README.md"
git -C "$bare_gate" add README.md
# Staged first: the repository is only *then* flipped to bare, so the hook has a real
# staged tree to refuse and cannot pass by having nothing to look at. (`git add` after
# the flip is the "fatal: this operation must be run in a work tree" the finding
# describes; asking for it here would only print that at the caller.)
git -C "$bare_gate" config core.bare true # this repository only: it was made six lines above
gate_out="$(cd "$bare_gate" && bash scripts/guard/check_protected.sh 2>&1)"
if grep -q 'protected-files:' <<<"$gate_out"; then
    ok "deny  F  check_protected.sh refuses to judge a repository whose common config says bare"
else
    bad "F  check_protected.sh ran on a bare-flagged repository: $(printf '%s' "$gate_out" | head -2 | tr '\n' ' ')"
fi
git -C "$sandbox/main" worktree remove --force "$sandbox/lane" >/dev/null 2>&1
rm -rf "$sandbox"

rm -rf "$probe"
echo
if [ "$fails" -eq 0 ]; then
    echo "all protected-file guard cases behave"
    exit 0
fi
echo "$fails protected-file guard case(s) wrong"
exit 1
