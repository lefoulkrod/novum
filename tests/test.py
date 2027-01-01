"""Tests the core in throwaway containers, with a fake model that runs the commands it is sent. Each group of tests has a novum of its own,
and all groups run at the same time.

  ./dev test                    all of it
  ./dev test models repair      only these groups. They are at the end of this file
  ./dev test keep ...           leave the containers running
"""
import json
import signal
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import test_apps as apps
import test_chat as chat
import test_commands as commands
import test_container as container
import test_models as models
import test_own as own
import test_page as page
import test_providers as providers
import test_repair as repair
import test_secrets as secrets
import test_setup as setup
from fakes import CLAUDE, COPIES, FAKE
from harness import (
    GROUP,
    GROUPS,
    IMAGE,
    NAME,
    PLACES,
    blank,
    check,
    compose,
    failed,
    inside,
    until,
    web,
)

# What each group runs: steps one after the other, and the tests of a step at the same time, the longest first.
STEPS: dict[str, list[tuple[Callable[[], None], ...]]] = {
    "together": [(apps.test_install, apps.test_logs, apps.test_log, apps.test_failing_start, commands.test_default_wait, apps.test_silent, chat.test_side,
                  chat.test_from_side, chat.test_waiting, chat.test_names, chat.test_history, chat.test_sent_files, chat.test_senders, apps.test_start, commands.test_background, commands.test_halt,
                  chat.test_side_by_side, apps.test_api, apps.test_sockets, page.test_layout, page.test_history_by_touch, apps.test_programs, commands.test_shell, commands.test_look, page.test_views,
                  chat.test_refused, chat.test_too_long, chat.test_nearly_full, chat.test_read_along, chat.test_hooks, chat.test_tools, chat.test_pictures, chat.test_edit, chat.test_for, commands.test_why,
                  commands.test_long), (chat.test_system_messages,)],
    "page": [(page.test_search,), (page.test_answers,), (page.test_links,), (page.test_steps,), (page.test_going_on,), (page.test_queue,), (page.test_quote,), (page.test_senders,), (page.test_can,), (page.test_looks,), (page.test_spaces,)],
    "secrets": [(secrets.test_fake_tokens, chat.test_help), (secrets.test_secrets_page, secrets.test_hosts, secrets.test_any_text, secrets.test_carried), (secrets.test_sign_in,), (secrets.test_renewed,), (secrets.test_saved,), (secrets.test_no_leak,), (secrets.test_rebuilt,)],
    "window": [(secrets.test_window, apps.test_failing_install), (secrets.test_no_leak,)],
    "restart": [(container.test_chat_restart,), (container.test_restart, secrets.test_silent_secrets)],
    "models": [(models.test_models,), (providers.test_providers,), (providers.test_remembered,), (providers.test_efforts,), (providers.test_connect,)],
    "own": [(own.test_told,), (own.test_own_programs,), (own.test_built_in_again,), (own.test_own_shell,), (own.test_damaged,)],
    "repair": [(repair.test_repair,), (repair.test_long_chat,)],
    "question": [(repair.test_question,)],
    "broken": [(repair.test_broken_chat,)],
    "no_answer": [(repair.test_no_answer,)],
    "stopping": [(page.test_blank,), (page.test_off,), (container.test_stopping,)],
    "user": [(container.test_user,), (container.test_pkill,)],
    "setup": [(setup.test_setup,)],
}


def attempt(test):
    try:
        test()
    except Exception as e:
        check(test.__name__, False, repr(e))


def run_group(keep):
    try:
        compose("up", "-d")
        for name, code in (("fake", FAKE), ("claude", CLAUDE), ("copies", COPIES)):
            subprocess.run(["docker", "exec", "-i", NAME, "sh", "-c", f"cat > /tmp/{name}.py"], input=code, text=True, check=True)
            subprocess.run(["docker", "exec", "-d", NAME, "/novum/bin/python3", f"/tmp/{name}.py"], check=True)
        assert until(lambda: web("/apps/Chat/api/chats")[0] == 200, 60), "the core did not start"
        inside("mkdir -p /home/agent/providers; " + "; ".join(f"""echo '{json.dumps({"address": a})}' > /home/agent/providers/{name}.json""" for name, a in PLACES.items()))
        if GROUP != "setup":
            inside("""echo '{"provider": "ollama", "model": "fake"}' | tee /home/agent/model.json > /home/agent/apps/repair/data/model.json""")
        assert until(lambda: "fake" in inside("curl -s http://127.0.0.1:9999/")), "the fake model did not start"
        blank.extend(inside("cd /home/agent; ls -A . apps tools apps/Chat").split())
        for step in STEPS[GROUP]:
            with ThreadPoolExecutor(12) as pool:
                list(pool.map(attempt, step))
    finally:
        if not keep:
            compose("down", "-v", "-t", "0")


def run_groups(names, keep):
    rules = subprocess.Popen(["nice", "-n", "19", sys.executable, "tests/check.py"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    compose("build")
    groups = {n: subprocess.Popen([sys.executable, __file__, "group", n, *keep]) for n in names}
    try:
        for name, group in groups.items():
            if group.wait():
                failed.append(name)
        said = rules.communicate()[0]
        check("the code keeps the rules in AGENTS.md", rules.returncode == 0, said)
    finally:
        for group in groups.values():       # when this is stopped, they still remove their containers
            if group.poll() is None:
                group.send_signal(signal.SIGINT)
                group.wait()
        if not keep:
            subprocess.run(["docker", "image", "rm", "-f", IMAGE, f"{IMAGE}-secrets"], check=False, capture_output=True)
    print(f"\nfailed: {', '.join(failed)}" if failed else "\nall passed")


if __name__ == "__main__":
    asked = [a for a in sys.argv[1:] if a != "keep"]
    if GROUP:
        run_group("keep" in sys.argv)
    elif unknown := {*asked} - {*GROUPS}:
        sys.exit(f"There is no group {', '.join(unknown)}. The groups are {', '.join(GROUPS)}")
    else:
        run_groups(asked or GROUPS, ["keep"] if "keep" in sys.argv else [])
    sys.exit(bool(failed))
