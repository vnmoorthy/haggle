"""Turn src/ into one self-contained file per agent in dist/: python build.py"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).parent
AGENTS = ("seller", "buyer", "desk")


def build(addresses: dict) -> dict:
    core = re.sub(r'\A""".*?"""\n', "", (ROOT / "src/core.py").read_text(), flags=re.S)
    constants = "\n".join(f'{name.upper()}_ADDRESS = "{addresses.get(name, "")}"' for name in AGENTS)
    built = {}
    for name in AGENTS:
        docstring, body = re.match(r'\A(""".*?"""\n)(.*)', (ROOT / f"src/{name}.py").read_text(), flags=re.S).groups()
        built[name] = f"{docstring}{core}\n\n{constants}\n\n{body.lstrip()}"
        compile(built[name], name, "exec")
    return built


if __name__ == "__main__":
    addresses = json.loads((ROOT / "addresses.json").read_text())
    (ROOT / "dist").mkdir(exist_ok=True)
    for name, code in build(addresses).items():
        (ROOT / f"dist/{name}.py").write_text(code)
        print(f"dist/{name}.py  {len(code.splitlines())} lines")
