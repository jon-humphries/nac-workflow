---
name: nac-site-request
description: Turn a free-text request for a new or changed Meraki branch site ("standard retail site in Leeds with guest WiFi") into a validated Network as Code for Meraki site file and a Site Request for the "Network as Code for Meraki - Create Site PR" workflow. Use when someone asks to add, change or describe a site in this repository.
---

# Network as Code for Meraki: site request

You turn intent into **one site file** in the official netascode Meraki data model, prove it
passes `nac-validate`, and hand it to the Meraki workflow, which forwards it to GitHub. A pull
request with a Terraform plan comes back; merging it is the only thing that changes Meraki.
You never call the Meraki Dashboard API to change config and never commit to `main`.

## 1. Understand the request

Work out, and ask only for what you cannot infer:

- **Site name**: `CITY-NN`, e.g. `LEEDS-01`. File/site id is the lower-case form `leeds-01`.
  If the city already has sites in `data/sites/`, use the next free number.
- **Profile**: every site follows the standard branch profile enforced by
  `rules/202_standard_branch.py`: VLAN 10 Data, 20 Voice, 30 Guest (DHCP on the MX); SSID 0
  `<site_code>-Corp` (PSK, WPA2/3, VLAN 10); SSID 1 `<site_code>-Guest` (open, click-through
  splash, LAN isolation, VLAN 30); tag `nac`. You may add things the official schema allows
  (more tags, extra VLANs or SSIDs, syslog servers), but never remove or change the
  profile. If the request conflicts with the profile, say so instead of working around it.
- **site_code**: 3 letters + 2 digits, e.g. `LDS01`.
- **Addressing**: three private `/24`s that overlap nothing in `data/sites/`. Unless told
  otherwise, take the lowest free `10.X.0.0/16` (X from 40 upward, skipping any X already
  used) and use `10.X.10.0/24`, `10.X.20.0/24`, `10.X.30.0/24` with `.1` gateways.
- **time_zone** (IANA, e.g. `Europe/London`), **notes** (one line, from the intent), optional
  **tags** (`^[A-Za-z0-9._-]+$`).

## 2. Write the site file

Copy `examples/sites/leeds-01.nac.yaml` and change the site-specific values (name, site code, subnets, notes, tags, time zone). The intake check rejects anything else:

- top level `meraki.domains` → one domain `nac-workflow` → one organization named
  `!env MERAKI_ORG_NAME` → exactly one network named after the site
- network keys limited to: name, time_zone, notes, tags, product_types, appliance,
  wireless, switch, devices, syslog_servers, alerts_settings, snmp
- only keys and values from the official schema (`.nac/v<version>/schema.yaml` after the
  first `scripts/validate.sh` run); never guess a key name
- **no secrets**: never write a PSK, password or key. The corporate PSK is always
  `!env NAC_CORPORATE_PSK`. If a request needs a new secret, stop and tell the user to add it
  as a repository secret first.

Save it as `data/sites/<site>.nac.yaml` in a scratch copy, or anywhere outside the repo; the
pipeline writes the real file.

## 3. Validate before sending

```bash
pip install -r requirements.txt          # once
scripts/validate.sh path/to/<site>.nac.yaml
```

This runs `nac-validate` with the official schema and rules of the pinned module version plus
`rules/` (naming, the standard branch profile, non-overlapping private subnets,
appliance IPs inside subnets). Fix every error and re-run until it exits 0. Never send a file that
fails; the pipeline would only open a `needs-fix` pull request.

If Python is not available, say that you could not pre-validate and that the pipeline will.

## 4. Build the Site Request and deliver it

```bash
python scripts/make_request.py <site> path/to/<site>.nac.yaml "<the user's intent, verbatim>" > request.json
```

Then, in the order the user prefers:

1. **Meraki workflow (normal path)**: give the user the one-line JSON to paste into the
   **Site Request** input of *Network as Code for Meraki - Create Site PR* (Run), or run it for
   them if you have dashboard access and they asked you to.
2. **Direct to GitHub (testing)**: `gh workflow run site-request.yml -f request="$(cat request.json)"`

Report: the site, the subnets chosen, the `request_id`, the branch
`nac/site/<site>/<request_id>` and the pull request link once it exists. Remind the user that
the Terraform plan on the PR is what to review, and that merging applies it.
