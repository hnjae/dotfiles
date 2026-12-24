---
date: 2026-12-14T12:32:05+0900
lastmod: 2026-12-24T02:05:46+0900
authors:
    - hermes
models:
    - deepseek-v4.1-flash
---

## Sandbox

Hermes runs terminal commands in a separate podman container that sees the current directory as `/workspace`, not in the gateway container.

- Commands in the sandbox run as `root` (`0:0`), and your files in `/workspace` appear as `root:root`. This is expected: rootless podman maps the container's `0:0` to your host user (`1000:100`), so new files belong to you on the host. Host files that belong to the real root, such as `/nix/store`, appear as `65534` (`nobody`).
- Do not set `docker_run_as_host_user: true` to avoid `root`. The container's uid 1000 is the host's subordinate uid 100999, not your user. The Docker CLI that Hermes uses also rejects `--userns=keep-id`.
- The sandbox reaches the host's Nix daemon only through `hermes-nix-daemon.socket`, which strips the trust that the host user has. Do not mount `/nix/var/nix/daemon-socket` instead: a trusted client can turn off the build sandbox and read host files.
- The gateway holds the podman socket, so code that runs in the gateway process (a plugin, an MCP server) has the full authority of the host user. Only terminal commands are isolated.
- Hermes can open only directories under `~/Projects`. To add another root, mount it in `files/hermes-gateway.container` under its host path, and add the same path to `files/hermes`.
- `hermes-sandbox-image.timer` rebuilds the sandbox image daily from the latest stable nixpkgs. A sandbox that is already running keeps the old image.
- A linked git worktree has no usable repository in the sandbox, because its `.git` file points outside the mounted directory.
- The `terminal` and `webapp` settings come from `files/hermes-managed-config.yaml`, which overrides `~/.hermes/config.yaml`. Change them there, run the playbook, then restart the gateway. A backend that the desktop app starts on the host does not read this file.
- Before you restart the gateway, close the desktop app. While the gateway is down, the app may start its own backend, which takes port 9120 and outlives the app.

## Bootstrap

### 왜 토큰이 필요한가 (추측 아님, 코드 확인)

loopback 바인드라 sign-in gate는 꺼져 있지만(`auth_required: false`), `/api/*` 라우트는 별도의 토큰 미들웨어가 검사합니다 (`hermes_cli/web_server.py:474-493`): `auth_required`가 False인 경로에서는 `/api/status` 같은 공개 경로를 빼고 **세션 토큰이 없으면 401**입니다. 브라우저는 `hermes webapp`이 발급한 one-use 링크로 이 토큰을 받아서 통과하는 것이고, Desktop 앱은 그 링크를 쓸 수 없습니다.

그 토큰은 `HERMES_DASHBOARD_SESSION_TOKEN`이 없으면 `secrets.token_urlsafe(32)`로 **프로세스마다 새로 생성**됩니다 (`web_server_session_token.py:16-19`). 즉 재시작마다 바뀌고 외부에서 알아낼 수 없습니다 → 고정 토큰을 unit에서 주입해야 합니다.

### 토큰 발급

#### 1) 호스트에서 토큰 파일 생성

playbook이 `~/.hermes/.webapp-token`이 없을 때만 생성합니다. 새로 생성했다면 gateway를 재시작해야 적용됩니다.

```sh
systemctl --user restart hermes-gateway.service
cat ~/.hermes/.webapp-token   # 나중에 앱에 붙여넣을 값
```

`~/.hermes`는 컨테이너의 `/opt/data`로 마운트되므로, 토큰 파일이 컨테이너 안에서 `/opt/data/.webapp-token`으로 보입니다. `file:` 프리픽스를 쓰면 비밀이 unit 파일에 남지 않습니다.

#### 2) 검증 (호스트에서)

```sh
hermes webapp --status
# Serving at http://127.0.0.1:9120

curl -s http://127.0.0.1:9120/api/status | jq '.auth_required, .auth_providers'
# false
# ["session-token"]

curl -s -H "Authorization: Bearer $(cat ~/.hermes/.webapp-token)" \
  http://127.0.0.1:9120/api/auth/me
# {"user_id":"local","email":"","display_name":"Local","org_id":"","provider":"loopback","expires_at":0}
```

`auth_required`는 계속 `false`가 맞습니다(게이트는 loopback에서 안 켜짐). 토큰 없이 `/api/auth/me`를 부르면 401 — 이게 앱이 지금 401을 맞는 이유입니다.

#### 3) 앱에서 연결

**Settings → Machines**:

- **Primary machine → Connection mode → Remote machine**
    - **Remote URL**: `http://127.0.0.1:9120`
    - 인증: **Session token** → 위 토큰 값 붙여넣기
    - **Test remote → Save and reconnect**

(또는 **Saved connections → Add connection → Remote machine**, Name 예: `homelab`, 같은 URL/토큰)

**중요: "Local machine"으로 두면 안 됩니다.** 앱은 패키징된 자체 백엔드를 띄우려 하는데, 그 백엔드도 `HERMES_HOME=~/.hermes` — 즉 컨테이너가 마운트한 **바로 그 디렉터리**를 봅니다 (`~/.hermes/gateway-connections.json`에 앱이 이미 import한 기록이 남아 있는 걸 확인했습니다). 그 상태로 로컬 백엔드를 띄우면 같은 `config.yaml`/`state.db`/`gateway.pid`/`gateway.sock`을 공유한 채로 9120 포트를 두고 두 번째 게이트웨이가 충돌합니다. Remote로 지정하면 앱은 로컬 게이트웨이를 건드리지 않습니다.

부수 효과로 좋은 점: 같은 홈을 공유하므로 앱에서도 **같은 세션·스킬·메모리·API 키**가 그대로 보입니다.

비대화형으로 띄우고 싶으면(패널을 read-only env override로):

```sh
HERMES_DESKTOP_REMOTE_URL=http://127.0.0.1:9120 \
HERMES_DESKTOP_REMOTE_TOKEN="$(cat ~/.hermes/.webapp-token)" \
./Hermes-*.AppImage
```

## 참고

- `hermes webapp --sign-out`은 브라우저 탭 세션만 끊습니다. 이 토큰은 살아 있으니, 노출됐다고 판단되면 토큰 파일을 지우고 playbook을 실행한 뒤 unit을 재시작해 교체하세요.
- 이 토큰은 사실상 셸 권한입니다(에이전트가 `~/.hermes/.env`를 읽고 쓰고 명령을 실행). 채팅에 붙여넣거나 저장소에 커밋하지 마세요.
