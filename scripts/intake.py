#!/usr/bin/env python3
"""Turns a site request into data/sites/<site>.nac.yaml, or explains why it cannot.

A site request is the JSON object the "Network as Code for Meraki - Create Site PR" workflow
forwards as repository_dispatch client_payload (or that is pasted into workflow_dispatch):

    {
      "site": "leeds-01",                  # file name; network name is the upper-case form
      "intent": "free text the AI worked from",
      "yaml": "---\\nmeraki:\\n  domains: ...",  # the NaC site file, as YAML text
      "requested_by": "who or what asked",
      "request_id": "unique id chosen by the caller"
    }

This script only checks the scope of the file (one site network, approved shape, no
secrets). Schema and semantic validation is nac-validate's job, run right after.

Usage: intake.py <request.json>     writes outputs to $GITHUB_OUTPUT when set
Exit:  0 written, 1 rejected (reason on stderr and in outputs.error)
"""

import json
import os
import re
import sys
import uuid

import yaml

SITE = re.compile(r"^[a-z][a-z0-9]{1,15}-[0-9]{2}$")
REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
MAX_YAML_BYTES = 64 * 1024
DOMAIN = "nac-workflow"
ADMINISTRATOR = "Network as Code"
ORG_ENV = "MERAKI_ORG_NAME"
ALLOWED_NETWORK_KEYS = {
    "name", "time_zone", "notes", "tags", "product_types",
    "appliance", "wireless", "switch", "devices", "syslog_servers", "alerts_settings", "snmp",
}
SECRET_KEYS = {"psk", "secret", "password", "shared_secret", "passphrase"}


class Env(str):
    """A !env tag, kept as a marker so we can check it was used."""


class Loader(yaml.SafeLoader):
    pass


Loader.add_constructor("!env", lambda loader, node: Env(loader.construct_scalar(node)))


def outputs(**kv):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            for k, v in kv.items():
                v = str(v)
                if "\n" in v:
                    delim = f"EOF_{uuid.uuid4().hex}"  # random, so the value cannot end it early
                    f.write(f"{k}<<{delim}\n{v}\n{delim}\n")
                else:
                    f.write(f"{k}={v}\n")


def reject(msg):
    print(f"rejected: {msg}", file=sys.stderr)
    outputs(ok="false", error=msg)
    sys.exit(1)


def find_secrets(obj, path="network"):
    """Secret-looking keys must use !env, never a literal value."""
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}"
            if k in SECRET_KEYS and not isinstance(v, Env):
                found.append(p)
            found += find_secrets(v, p)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            found += find_secrets(v, f"{path}[{i}]")
    return found


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        with open(sys.argv[1], encoding="utf-8") as f:
            req = json.load(f)
    except (OSError, ValueError) as e:
        reject(f"request is not valid JSON: {e}")
    if not isinstance(req, dict):
        reject("request must be a JSON object")

    site = str(req.get("site", ""))
    if not SITE.match(site):
        reject(f"site {site!r} must look like 'leeds-01' (city or code, dash, two digits)")
    request_id = str(req.get("request_id") or os.environ.get("GITHUB_RUN_ID", "manual"))
    if not REQUEST_ID.match(request_id):
        reject("request_id may only contain letters, digits, '.', '_' and '-' (max 64)")
    text = req.get("yaml")
    if not isinstance(text, str) or not text.strip():
        reject("yaml is missing or empty")
    if len(text.encode()) > MAX_YAML_BYTES:
        reject(f"yaml is larger than {MAX_YAML_BYTES} bytes")

    try:
        doc = yaml.load(text, Loader=Loader)
    except yaml.YAMLError as e:
        reject(f"yaml does not parse: {e}")

    network_name = site.upper()
    if not isinstance(doc, dict) or set(doc) != {"meraki"}:
        reject("the file must have exactly one top-level key: meraki")
    if set(doc["meraki"] or {}) != {"domains"}:
        reject("meraki must contain only domains (defaults and anything outside the site are maintained by people)")
    domains = doc["meraki"]["domains"]
    if not isinstance(domains, list) or len(domains) != 1 or domains[0].get("name") != DOMAIN:
        reject(f"meraki.domains must be exactly one domain named {DOMAIN!r}")
    if set(domains[0]) - {"name", "administrator", "organizations"}:
        reject("the domain may only contain name, administrator and organizations")
    if domains[0].get("administrator") != {"name": ADMINISTRATOR}:
        reject(f"the domain administrator must be exactly {{name: {ADMINISTRATOR}}} (as in data/org.nac.yaml)")
    orgs = domains[0].get("organizations")
    if not isinstance(orgs, list) or len(orgs) != 1:
        reject("the domain must contain exactly one organization")
    org = orgs[0]
    if not isinstance(org.get("name"), Env) or str(org["name"]) != ORG_ENV:
        reject(f"the organization name must be '!env {ORG_ENV}'")
    if set(org) - {"name", "networks"}:
        reject("the organization may only contain name and networks")
    nets = org.get("networks")
    if not isinstance(nets, list) or len(nets) != 1:
        reject("the organization must contain exactly one network (one site per file)")
    net = nets[0]
    if net.get("name") != network_name:
        reject(f"the network must be named {network_name!r} to match site {site!r}")
    extra = set(net) - ALLOWED_NETWORK_KEYS
    if extra:
        reject(f"network keys not allowed in site files: {sorted(extra)}")
    secrets = find_secrets(net)
    if secrets:
        reject(f"secrets must use !env tags, never literal values: {secrets}")

    path = f"data/sites/{site}.nac.yaml"
    intent = str(req.get("intent", "")).strip()
    requested_by = str(req.get("requested_by", "")).strip() or "unknown"
    header = (
        "# Generated from a site request via Network as Code for Meraki.\n"
        f"# request_id: {request_id}\n# requested_by: {requested_by.replace(chr(10), ' ')}\n"
    )
    body = text if text.startswith("---") else "---\n" + text
    os.makedirs("data/sites", exist_ok=True)
    existed = os.path.exists(path)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(header + body.rstrip("\n") + "\n")

    branch = f"nac/site/{site}/{request_id}"
    print(f"wrote {path} ({'update' if existed else 'new site'}); branch {branch}")
    outputs(
        ok="true", error="", site=site, network=network_name, path=path, branch=branch,
        request_id=request_id, requested_by=requested_by, action="Update" if existed else "Add",
        intent=intent or "(no intent given)",
    )


if __name__ == "__main__":
    main()
