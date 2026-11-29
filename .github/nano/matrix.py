#!/usr/bin/env python3
"""Which extensions to build since BASE_SHA, as chunks for the build matrix.

Reuses the upstream script's diff logic (changed files -> modules, including everything that depends on a changed
lib or theme, and a full rebuild when core files change). Extensions on a newer extensions-lib than the host
mirrors can't be loaded, so they're left out of the build and listed for removal from the index.
"""
import importlib.util
import itertools
import json
import os
import re
import sys
from pathlib import Path

MAX_LIB = int(os.getenv("NANO_MAX_LIB", "14"))

# Loading the upstream script must not leave a .pyc in .github/scripts, which upstream treats as a core change.
sys.dont_write_bytecode = True

spec = importlib.util.spec_from_file_location("upstream_matrix", Path(__file__).parent.parent / "scripts" / "generate-build-matrices.py")
upstream = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upstream)


def lib_version(module: str) -> int:
    _, _, lang, ext = module.split(":")
    text = (Path("src") / lang / ext / "build.gradle.kts").read_text("utf-8")
    m = re.search(r'libVersion\s*=\s*"(\d+)', text)
    return int(m.group(1)) if m else 14


def main() -> None:
    base = sys.argv[1]
    modules, deleted, full = upstream.get_module_list(base)
    buildable = [m for m in modules if lib_version(m) <= MAX_LIB]
    skipped = sorted(set(modules) - set(buildable))
    for m in skipped:
        # Remove it from the index in case an older, lower-lib version was published.
        _, _, lang, ext = m.split(":")
        deleted.append(f"{lang}.{ext}")
    size = int(os.getenv("CI_CHUNK_SIZE", "15"))
    chunks = {"chunk": [{"number": i + 1, "modules": list(batch)} for i, batch in enumerate(itertools.batched(sorted(buildable), size))]}
    print(f"{len(buildable)} to build in {len(chunks['chunk'])} chunks, {len(skipped)} skipped for a newer extensions-lib, full rebuild: {full}")
    if os.getenv("CI") == "true":
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            out.write(f"matrix={json.dumps(chunks)}\n")
            out.write(f"delete={json.dumps(sorted(set(deleted)))}\n")
            out.write(f"full_rebuild={'true' if full else 'false'}\n")
    else:
        print(json.dumps(chunks, indent=1)[:2000])


if __name__ == "__main__":
    main()
