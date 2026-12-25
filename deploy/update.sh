#!/usr/bin/env bash
# Updates this checkout to origin/main and restarts the service, or puts the
# previous commit back when the new one does not come up. Run by
# ecuador-mcp-update.timer, or by hand; docs/ORACLE_INSTANCE.md has the setup.
#
# It only ever fast-forwards. A remote history that was rewritten, a local
# commit or an edited file stops it with a message: a person decides then.
# Only the restart uses sudo, with the exact command in ecuador-mcp-update.sudoers.
#
# Exit codes: 0 updated or nothing to do; 1 stopped or rolled back, the service
# is on the previous commit; 2 the rollback did not come up either; 75 another
# run holds the lock.
#
# Settings (environment): UPDATE_REPO_DIR, UPDATE_SERVICE, UPDATE_HEALTH_URL,
# UPDATE_HEALTH_TIMEOUT (seconds). UPDATE_RETRY=1 tries again a commit that was
# rolled back before.
set -uo pipefail

export GIT_TERMINAL_PROMPT=0 # a private or mistyped remote must fail, not wait

BRANCH=main
REPO_DIR=${UPDATE_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}
SERVICE=${UPDATE_SERVICE:-ecuador-mcp}
HEALTH_URL=${UPDATE_HEALTH_URL:-http://127.0.0.1:8000/health}
HEALTH_TIMEOUT=${UPDATE_HEALTH_TIMEOUT:-120}

log() { printf '%s\n' "$*"; }
fail() {
    log "ERROR: $*" >&2
    exit 1
}

running_commit() {
    curl --silent --fail --noproxy '*' --max-time 5 "$HEALTH_URL" 2>/dev/null |
        sed -nE 's/.*"commit": *"([0-9a-f]{40})".*/\1/p'
}

# --locked: without it uv may rewrite uv.lock, and the next run would refuse
# the dirty tree. 9>&- keeps children from holding the lock after this ends.
sync_deps() { uv sync --no-dev --locked 9>&-; }

restart_and_check() {
    local want=$1 deadline
    sudo -n /usr/bin/systemctl restart "$SERVICE" 9>&- || {
        log "systemctl restart $SERVICE falló"
        return 1
    }
    deadline=$((SECONDS + HEALTH_TIMEOUT))
    while :; do
        [ "$(running_commit)" = "$want" ] && return 0
        [ "$SECONDS" -ge "$deadline" ] && break
        sleep 2
    done
    log "$HEALTH_URL no respondió con el commit ${want:0:12} en ${HEALTH_TIMEOUT} s"
    return 1
}

# Moves the checkout back to $prev. --keep, not --hard: it refuses to touch a
# file edited while this ran.
checkout_prev() {
    git reset --quiet --keep "$prev" || {
        log "ERROR: no se pudo volver a ${prev:0:12}; revisa $REPO_DIR a mano" >&2
        exit 2
    }
    sync_deps || log "AVISO: uv sync falló al volver a ${prev:0:12}"
}

rollback() {
    log "Volviendo a ${prev:0:12}"
    checkout_prev
    if restart_and_check "$prev"; then
        rm -f "$PENDING"
        fail "${target:0:12} no arrancó; el servicio volvió a ${prev:0:12}. No se reintenta hasta que $BRANCH avance (UPDATE_RETRY=1 lo fuerza)"
    fi
    log "ERROR: tampoco arrancó ${prev:0:12}; el servicio necesita atención: journalctl -u $SERVICE" >&2
    exit 2
}

main() {
    cd "$REPO_DIR" || fail "no existe $REPO_DIR"
    local git_dir head
    git_dir=$(git rev-parse --absolute-git-dir) || fail "$REPO_DIR no es un clon de git"
    # Kept inside .git, where they never make the tree dirty.
    PENDING=$git_dir/ecudata-update.pending # commit to go back to, while a deploy is under way
    FAILED=$git_dir/ecudata-update.failed   # last commit that did not come up

    exec 9>"$git_dir/ecudata-update.lock"
    flock --nonblock 9 || {
        log "Ya hay otra actualización en curso"
        exit 75
    }

    [ "$(git symbolic-ref --quiet --short HEAD)" = "$BRANCH" ] ||
        fail "el clon no está en la rama $BRANCH; no se tocó nada"
    # Untracked files do not count: git itself refuses to overwrite one.
    local changes
    changes=$(git status --porcelain --untracked-files=no) || fail "git status falló"
    [ -z "$changes" ] || fail "hay cambios locales sin confirmar; no se tocó nada:"$'\n'"$changes"

    git fetch --quiet origin "+refs/heads/$BRANCH:refs/remotes/origin/$BRANCH" 9>&- ||
        fail "git fetch falló; no se tocó nada"
    target=$(git rev-parse "refs/remotes/origin/$BRANCH") || fail "no existe origin/$BRANCH"
    head=$(git rev-parse HEAD) || fail "no se pudo leer HEAD"
    prev=$head

    # A run cut short (reboot, timeout) leaves the checkout ahead of the service.
    if [ -s "$PENDING" ]; then
        prev=$(cat "$PENDING")
        log "La actualización anterior quedó a medias; se retoma (punto de vuelta: ${prev:0:12})"
        if [ "$(cat "$FAILED" 2>/dev/null)" = "$head" ]; then
            target=$head
            rollback
        fi
    elif [ "$head" = "$target" ]; then
        local running
        running=$(running_commit)
        # Someone pulled without restarting. Say so instead of "up to date".
        [ -z "$running" ] || [ "$running" = "$head" ] ||
            fail "el clon está al día (${head:0:12}) pero el servicio corre ${running:0:12}; falta uv sync --no-dev y reiniciar $SERVICE"
        log "Al día: ${head:0:12}"
        exit 0
    fi

    git merge-base --is-ancestor "$head" "$target" ||
        fail "origin/$BRANCH (${target:0:12}) no desciende del commit local (${head:0:12}): la historia remota se reescribió o hay commits locales. No se tocó nada; hay que decidir a mano"

    if [ "$(cat "$FAILED" 2>/dev/null)" = "$target" ] && [ "${UPDATE_RETRY:-}" != 1 ]; then
        fail "${target:0:12} ya falló antes y se deshizo; se espera a que $BRANCH avance (UPDATE_RETRY=1 lo fuerza)"
    fi

    log "Actualizando ${prev:0:12} -> ${target:0:12}"
    echo "$prev" >"$PENDING" || fail "no se pudo escribir en $git_dir"
    if ! git merge --quiet --ff-only "$target"; then
        [ "$prev" != "$head" ] || rm -f "$PENDING"
        fail "git no pudo avanzar a ${target:0:12}; el clon sigue en ${head:0:12}"
    fi

    # The service has not been restarted yet, so these two failures cost no
    # downtime. A failed sync may be the network: it is tried again next time.
    if ! sync_deps; then
        checkout_prev
        rm -f "$PENDING"
        fail "uv sync falló con ${target:0:12}; el servicio sigue en ${prev:0:12} y se reintentará"
    fi
    if ! .venv/bin/python -c 'import main' 9>&-; then
        echo "$target" >"$FAILED"
        checkout_prev
        rm -f "$PENDING"
        fail "${target:0:12} no se puede importar; el servicio sigue en ${prev:0:12}"
    fi

    if ! restart_and_check "$target"; then
        echo "$target" >"$FAILED"
        rollback
    fi
    rm -f "$PENDING" "$FAILED"
    log "Actualizado: el servicio corre ${target:0:12}"
}

# Read whole before it runs: the merge can replace this very file.
main "$@"
exit
