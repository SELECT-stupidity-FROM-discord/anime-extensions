#!/usr/bin/env python3
"""Posts one message to the Discord webhook in WEBHOOK. The text comes from the environment, so a failure
alert can't be broken by quotes in a module name.

FAILED: space-separated extensions that failed to build.  RUN_FAILED: set when the whole run failed.
"""
import json
import os
import urllib.request

run_url = os.environ["RUN_URL"]
ref = os.environ.get("GITHUB_REF_NAME", "")
if os.environ.get("RUN_FAILED"):
    text = f"**Nano JARs run failed** on `{ref}`\n{run_url}"
else:
    names = os.environ["FAILED"].split()
    listed = ", ".join(names)
    if len(listed) > 1500:
        listed = listed[:1500] + "…"
    text = f"**{len(names)} extension(s) failed to build** on `{ref}`, after one retry\n{listed}\n{run_url}"

request = urllib.request.Request(
    os.environ["WEBHOOK"],
    json.dumps({"content": text, "allowed_mentions": {"parse": []}}).encode(),
    # Discord turns away the default Python user agent.
    {"Content-Type": "application/json", "User-Agent": "nano-jars"},
)
urllib.request.urlopen(request, timeout=20).read()
print("alert sent")
