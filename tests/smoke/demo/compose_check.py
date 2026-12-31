"""Start the sample company with the documented command and use it once.

    python -m tests.smoke.demo.compose_check
"""

import os
import subprocess
import time

import httpx

from tests.smoke import fake_upstream

URL = "http://localhost:8080"
FILES = ("-f", "docker-compose.demo.yml", "-f", "tests/smoke/demo/compose.fake-gemini.yml")
START_TIMEOUT_S = 180


def compose(*args: str) -> None:
    env = {**os.environ, "LANGCHAIN_API_KEY_GEMINI": "compose-key"}
    subprocess.run(["docker", "compose", *FILES, *args], check=True, env=env)


def wait_until_ready() -> dict:
    deadline = time.monotonic() + START_TIMEOUT_S
    while time.monotonic() < deadline:
        try:
            return httpx.get(f"{URL}/api/demo", timeout=2).raise_for_status().json()
        except httpx.HTTPError:
            time.sleep(2)
    raise RuntimeError(f"the demo was not ready after {START_TIMEOUT_S}s")


def ask(guide: dict) -> dict:
    step = guide["steps"][0]
    headers = {"X-User-Id": step["person_id"]}
    chat = f"{URL}/api/workspaces/{guide['workspace_id']}/conversations/{guide['conversation_id']}"
    body = {"message": step["prompt"], "output_kind": step["output"]}
    httpx.post(f"{chat}/messages", json=body, headers=headers).raise_for_status()
    for _ in range(30):
        answer = httpx.get(chat, headers=headers).raise_for_status().json()["messages"][-1]
        if answer["status"] != "running":
            return answer
        time.sleep(1)
    raise RuntimeError("the agent did not answer")


def main() -> None:
    fake = fake_upstream.start(port=8090, host="0.0.0.0")
    fake.reply_call("submit_answer", {"content": "Technical Support"})
    try:
        compose("up", "--build", "-d")
        guide = wait_until_ready()
        assert '<div id="root">' in httpx.get(f"{URL}/demo").text, "the page is not served"
        answer = ask(guide)
        assert (answer["status"], answer["content"]) == ("ok", "Technical Support"), answer
        print("sample company: all checks passed")
    except Exception:
        compose("logs", "--tail", "100")
        raise
    finally:
        compose("down", "-v")


if __name__ == "__main__":
    main()
