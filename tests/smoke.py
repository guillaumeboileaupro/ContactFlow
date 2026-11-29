import base64
import json
import re
import subprocess
from urllib.request import Request, urlopen

SMOKE_PASSPHRASE = "synthetic smoke passphrase"


def post(base_url: str, path: str, body: dict) -> bytes:
    request = Request(
        f"{base_url}{path}",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Origin": base_url},
        method="POST",
    )
    with urlopen(request, timeout=30) as response:  # noqa: S310 - loopback URL
        return response.read()


def main() -> None:
    config = subprocess.check_output(
        ["docker", "compose", "config", "--format", "json"],
        text=True,
    )
    ports = json.loads(config)["services"]["app"]["ports"]
    if len(ports) != 1 or ports[0]["host_ip"] != "127.0.0.1":
        raise RuntimeError("Compose must publish exactly one IPv4 loopback port")

    port = ports[0]["published"]
    binding = subprocess.check_output(
        ["docker", "compose", "port", "app", "8080"], text=True
    ).strip()
    host, bound_port = binding.rsplit(":", maxsplit=1)
    if host != "127.0.0.1" or (port != "0" and bound_port != port):
        raise RuntimeError(f"Unexpected running port binding: {binding}")

    base_url = f"http://127.0.0.1:{bound_port}"
    with urlopen(f"{base_url}/health", timeout=5) as response:
        if json.load(response) != {"status": "ok"}:
            raise RuntimeError("Unexpected health response")
    with urlopen(f"{base_url}/", timeout=5) as response:
        html = response.read()
        policy = response.headers.get("Content-Security-Policy", "")
        if "frame-ancestors 'none'" not in policy:
            raise RuntimeError("Content-Security-Policy header missing")
        if b"<contactflow-root>" not in html:
            raise RuntimeError("Angular entry point missing")
    script = re.search(rb'<script src="([\w.-]+\.js)" type="module">', html)
    if script is None:
        raise RuntimeError("Angular module script missing")
    script_name = script.group(1).decode("ascii")
    with urlopen(f"{base_url}/{script_name}", timeout=5) as response:
        if b"ContactFlow" not in response.read():
            raise RuntimeError("Angular application bundle missing")
    with urlopen(f"{base_url}/api/inbox", timeout=5) as response:  # noqa: S310
        if "files" not in json.load(response):
            raise RuntimeError("Inbox listing missing")
    backup = post(base_url, "/api/backup", {"passphrase": SMOKE_PASSPHRASE})
    restored = json.loads(
        post(
            base_url,
            "/api/restore",
            {
                "passphrase": SMOKE_PASSPHRASE,
                "backup": base64.b64encode(backup).decode(),
                "confirm": True,
            },
        )
    )
    if restored != {"restored": 0}:
        raise RuntimeError("Encrypted backup round trip failed")
    print(
        "Compose loopback, SQLite health, security headers, Angular entry point "
        "and encrypted backup round trip passed"
    )


if __name__ == "__main__":
    main()
