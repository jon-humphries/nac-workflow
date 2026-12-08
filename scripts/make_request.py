#!/usr/bin/env python3
"""Packages a site file as the Site Request JSON the Meraki workflow takes as input.

    python scripts/make_request.py leeds-01 site.nac.yaml "standard retail site in Leeds" > request.json

Prints one line of JSON. Paste it into the Site Request input of
"Network as Code for Meraki - Create Site PR", or test without Meraki:
    gh workflow run site-request.yml -f request="$(cat request.json)"
"""

import datetime
import getpass
import json
import secrets
import sys


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    site, path = sys.argv[1], sys.argv[2]
    intent = sys.argv[3] if len(sys.argv) > 3 else ""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d%H%M%S")
    print(json.dumps({
        "site": site,
        "intent": intent,
        "yaml": text,
        "requested_by": f"{getpass.getuser()} via AI agent",
        "request_id": f"{stamp}-{secrets.token_hex(3)}",
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
