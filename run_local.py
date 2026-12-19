"""Run the three agents on this computer, connected to Agentverse through mailboxes.

    python run_local.py

They share one process, so they can talk to each other directly. The computer has to
stay awake and online while people use the agents.
"""
import asyncio
import os
import secrets
import signal
import subprocess
import sys
import time
import types
from pathlib import Path

from uagents_core.identity import Identity

from build import AGENTS, build
from deploy import PROFILES, SECRETS, setting

ROOT = Path(__file__).parent
HOME = ROOT / ".agents"  # storage and logs, ignored by git
PORTS = {"seller": 8001, "buyer": 8002, "desk": 8003}


def seed(name: str) -> str:
    """Each agent's address comes from its seed, so make one the first time and keep it in .env."""
    key = f"SEED_{name.upper()}"
    if not setting(key):
        with (ROOT / ".env").open("a") as env:
            env.write(f"{key}={secrets.token_hex(24)}\n")
    return setting(key)


def addresses() -> dict:
    return {name: Identity.from_seed(seed(name), 0).address for name in AGENTS}


def load(name: str, code: str):
    """Load one built agent with its own settings, so no agent can see another's keys."""
    title, description = PROFILES[name]
    own = {variable: setting(source) for source, variable in SECRETS[name].items() if setting(source)}
    if setting("ASI1_API_KEY"):
        own["ASI1_API_KEY"] = setting("ASI1_API_KEY")
    module = types.ModuleType(f"haggle_{name}")
    module.LOCAL = dict(name=title, seed=seed(name), port=PORTS[name], mailbox=True, publish_agent_details=True,
                        description=description, readme_path=str(ROOT / f"profiles/{name}.md"))
    module.LOCAL_SETTINGS = own
    code = code.replace("agent = Agent()", "agent = Agent(**LOCAL)", 1).replace("SETTINGS = os.environ", "SETTINGS = LOCAL_SETTINGS", 1)
    sys.modules[module.__name__] = module
    exec(compile(code, name, "exec"), module.__dict__)
    return module.agent


async def run_agents() -> None:
    code = build(addresses())
    HOME.mkdir(exist_ok=True)
    os.chdir(HOME)
    agents = [load(name, code[name]) for name in AGENTS]
    # The framework can hang while shutting down, so stop at once when asked to.
    for stop in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(stop, os._exit, 0)
    await asyncio.gather(*(agent.run_async() for agent in agents))


def keep_running() -> None:
    while True:  # restart if it ever stops, because a demo can't
        with (HOME / "agents.log").open("a") as log:
            subprocess.run([sys.executable, "-u", __file__, "once"], cwd=ROOT, stdout=log, stderr=log)
        print("The agents stopped. Restarting them.", flush=True)
        time.sleep(2)


if __name__ == "__main__":
    if sys.argv[1:] == ["once"]:
        asyncio.run(run_agents())
    else:
        HOME.mkdir(exist_ok=True)
        for name, address in addresses().items():
            print(f"{PROFILES[name][0]}: {address}", flush=True)
        keep_running()
