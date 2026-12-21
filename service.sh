#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cd "$root"
target=${1:-}
action=${2:-}
usage() {
    echo "用法: $0 {frontend|backend|all} {start|stop|restart|status|logs}" >&2
    echo "      $0 {frontend|backend} run" >&2
    exit 2
}
[[ $# == 2 ]] || usage
case "$target" in
    all) services=(backend frontend) ;;
    frontend|backend) services=("$target") ;;
    *) usage ;;
esac

run="$root/.run"
mkdir -p "$run"
exec 9>"$run/service.lock"
flock 9

python="$root/.venv/bin/python"
if [[ ! -x $python ]]; then
    python="$root/server/.venv/bin/python"
fi

# 停止与查看日志仍可在配置文件损坏时使用。
if [[ $action == start || $action == restart || $action == run || $action == status ]]; then
    if [[ $target == backend || $target == all ]]; then
        if [[ ! -x $python ]]; then
            echo "请先运行 uv sync --project server --locked" >&2
            exit 1
        fi
        backend_addresses=$(PYTHONPATH="$root/server" "$python" -c 'from app.core.listen import service_url; print(service_url("server", probe=False), service_url("server"))')
        read -r backend_listen_url backend_url <<< "$backend_addresses"
    fi
    if [[ $target == frontend || $target == all ]]; then
        command -v node >/dev/null || { echo "请先使用 fnm 加载 Node.js" >&2; exit 1; }
        frontend_addresses=$(node --input-type=module -e 'import { frontendUrl } from "./frontend/config.js"; console.log(frontendUrl(false), frontendUrl())')
        read -r frontend_listen_url frontend_url <<< "$frontend_addresses"
    fi
fi

configure() {
    name=$1
    pidfile="$run/$name.pid"
    log="$run/$name.log"
    if [[ $name == backend ]]; then
        url="${backend_url:-}/api/v1/health"
        listen_url="${backend_listen_url:-}"
        command_line=("$python" "$root/server/main.py")
    else
        url="${frontend_url:-}/"
        listen_url="${frontend_listen_url:-}"
        command_line=(node "$root/frontend/node_modules/vite/bin/vite.js" "$root/frontend")
    fi
}

# 核对进程启动时间，避免 PID 被复用后误停其他程序。
identity() {
    awk '$3 != "Z" {print $22}' "/proc/$1/stat" 2>/dev/null
}

running() {
    [[ -s $pidfile ]] && read -r pid born < "$pidfile" &&
        [[ $pid =~ ^[1-9][0-9]*$ && -n $born && $(identity "$pid") == "$born" ]]
}

probe() {
    curl --noproxy '*' --max-time 2 -fs "$1" >/dev/null
}

stop_service() {
    if running; then
        kill -TERM "$pid" 2>/dev/null || true
        for ((i=0; i<100; i++)); do
            running || break
            sleep 0.1
        done
        if running; then
            echo "$name 停止超时，PID $pid" >&2
            return 1
        fi
    fi
    rm -f "$pidfile"
    echo "$name 已停止"
}

start_service() {
    if running; then
        echo "$name 已运行，PID $pid，监听 $listen_url"
        probe "$url"
        return
    fi
    if probe "$url"; then
        echo "$url 已有其他服务响应" >&2
        return 1
    fi
    nohup "${command_line[@]}" 9>&- </dev/null >>"$log" 2>&1 &
    pid=$!
    echo "$pid $(identity "$pid")" > "$pidfile"
    for ((i=0; i<100; i++)); do
        running || break
        if probe "$url" && running; then
            echo "$name 已就绪，PID $pid，监听 $listen_url"
            return
        fi
        sleep 0.2
    done
    echo "$name 启动失败，请检查 $log" >&2
    stop_service
    return 1
}

if [[ $action == run || $action == start || $action == restart ]]; then
    if [[ $action == run && $target == all ]]; then usage; fi
    for service in "${services[@]}"; do
        configure "$service"
        if [[ $service == backend && ! -x $python ]]; then
            echo "请先运行 uv sync --project server --locked" >&2
            exit 1
        fi
        if [[ $service == frontend ]]; then
            command -v node >/dev/null || { echo "请先使用 fnm 加载 Node.js" >&2; exit 1; }
            if [[ ! -f ${command_line[1]} ]]; then
                echo "请先运行 pnpm --dir frontend install --frozen-lockfile" >&2
                exit 1
            fi
        fi
    done
fi

if [[ $action == run ]]; then
    if running || probe "$url"; then
        echo "$name 已在运行或端口被占用" >&2
        exit 1
    fi
    echo "$name 前台启动，监听 $listen_url"
    exec "${command_line[@]}" 9>&-
fi

if [[ $action == stop || $action == restart ]]; then
    for ((idx=${#services[@]}-1; idx>=0; idx--)); do
        configure "${services[idx]}"
        stop_service
    done
    if [[ $action == stop ]]; then exit 0; fi
fi

result=0
for service in "${services[@]}"; do
    configure "$service"
    case "$action" in
        start|restart) start_service ;;
        status)
            if running && probe "$url"; then
                echo "$name 正常，PID $pid，监听 $listen_url"
            elif running; then
                echo "$name 进程存在，HTTP 检查失败"
                result=1
            else
                echo "$name 未运行"
                result=1
            fi ;;
        logs)
            if [[ -f $log ]]; then tail -n 60 -v "$log"; else echo "$name 暂无日志"; fi ;;
        *) usage ;;
    esac
done
if [[ $target == all && $action != logs && $result == 0 ]]; then
    if ! probe "$frontend_url/api/v1/health"; then
        echo "前端代理连接后端失败" >&2
        exit 1
    fi
    echo "前后端联通正常"
fi
exit "$result"
