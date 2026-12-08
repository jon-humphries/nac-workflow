# Network as Code for Meraki: AI site requests to pull requests

Branch sites are described in YAML using the official
[netascode Meraki data model](https://github.com/netascode/terraform-meraki-nac-meraki)
and deployed with Terraform. People or AI agents ask for a site in plain language. An agent
writes the site file, and a Meraki workflow forwards it to this repo as a pull request.
Nothing changes in Meraki until someone reviews the Terraform plan and merges it.

```
 "standard retail site in Leeds"
            │
   AI agent (.claude/skills/nac-site-request)
   writes data/sites/leeds-01.nac.yaml, runs nac-validate
            │  Site Request JSON
   Meraki Workflows: "Network as Code for Meraki - Create Site PR"
   checks the request, sends repository_dispatch
            │
   GitHub Actions: Site request
   scope check → nac-validate → branch → pull request
            │
   GitHub Actions: Terraform plan  → plan posted on the PR
            │  review + merge
   GitHub Actions: Terraform apply → netascode/nac-meraki module → Meraki
```

## Repository layout

| Path | What it is | Maintained by |
|---|---|---|
| `main.tf`, `versions.tf` | Root module: `netascode/nac-meraki/meraki` 0.13.0, Terraform Cloud state | people |
| `data/org.nac.yaml` | The existing organization (`managed: false`, name from `MERAKI_ORG_NAME`) and org-wide defaults | people |
| `data/sites/*.nac.yaml` | One file per site: a complete network in the official data model | AI or people, via PR |
| `rules/` | Extra `nac-validate` rules: naming, the standard branch profile, addressing | people |
| `scripts/intake.py` | Scope check for site requests (one network, approved shape, no secrets) | |
| `scripts/validate.sh` | `nac-validate` with the module's official schema and rules plus `rules/` | |
| `scripts/make_request.py` | Packages a site file as Site Request JSON | |
| `meraki-workflow/` | Meraki workflow export and its generator | |
| `examples/sites/` | Example site file (not deployed) | |

## Why site files are fully expanded

Each site file is a complete network, with no `${variables}` or network templates. Module
v0.13.0's schema validates template configurations as if they were networks. A value such as
`${data_subnet}` then fails the subnet and IP checks, so templated files can only be validated
after Terraform renders them. With complete files, `nac-validate` checks exactly what the AI
wrote, against the official schema, before anything leaves the agent. The standard is enforced
by rule 202 instead of a template. To change the profile, edit the rule, the example and the
existing sites in one PR.

## Validation layers

1. **Agent pre-check**: `scripts/validate.sh <candidate>` before anything is sent.
2. **Meraki workflow**: refuses requests without `site`, `request_id` or `yaml`.
3. **Intake** (`scripts/intake.py`): only one site network, in the expected domain and org, with allowed keys and no literal secrets.
4. **nac-validate**:
   - the official schema and rules, downloaded from the pinned module tag;
   - plus `rules/`: 201 naming `CITY-NN`, 202 the standard branch profile (VLANs 10 Data, 20 Voice, 30 Guest; `<CODE>-Corp` PSK SSID on VLAN 10; `<CODE>-Guest` isolated SSID on VLAN 30), 203 private, non-overlapping subnets with appliance IPs inside them.
5. **Terraform**: `fmt`, `validate` and `plan` on the PR. Applies only after merge.

## Setup

### Terraform Cloud
Create an organization and a workspace, for example `nac-workflow`. Set the workspace's
**execution mode to Local**: Terraform Cloud then keeps state and locks, and plans run in
GitHub Actions. Create a team or user API token for the next step.

### GitHub repository settings
- **Secrets**:
  - `TF_API_TOKEN`
  - `MERAKI_API_KEY`: write access to the org
  - `MERAKI_ORG_NAME`: exact organization name
  - `NAC_CORPORATE_PSK`: corporate SSID PSK, used by every site through `!env NAC_CORPORATE_PSK`
- **Variables**:
  - `TF_CLOUD_ORGANIZATION`
  - `TF_WORKSPACE`
- **Settings → Actions → General → Workflow permissions**: Read and write, and tick
  *Allow GitHub Actions to create and approve pull requests*.
- **Environment** `meraki` (optional): add required reviewers for a second approval before apply.
- **Branch protection on `main`** (recommended): require the *Terraform plan* check and one review.

### Meraki workflow
1. Import `meraki-workflow/Network_as_Code_for_Meraki_Create_Site_PR.json`. It reuses the
   Meraki-issued IDs of the earlier *Network as Code for Meraki - GitHub Actions Deploy* workflow,
   so delete that workflow first or let the import replace it.
2. Set the local Secure String **GitHub Token** to a fine-grained token scoped to this repository
   only, with **Contents: read and write** (required for `repository_dispatch`).
3. Target **GitHub API** needs no account key.

## Try it

With Claude Code in this repo, ask for a site:

> Add a standard branch for our new Leeds store, guest WiFi needed.

The `nac-site-request` skill writes and validates the file, then gives you a Site Request to
paste into the workflow's **Run** dialog. To test the GitHub side without Meraki:

```bash
python scripts/make_request.py leeds-01 examples/sites/leeds-01.nac.yaml "demo" > request.json
gh workflow run site-request.yml -f request="$(cat request.json)"
```

## Site Request format

```json
{
  "site": "leeds-01",
  "intent": "standard retail site in Leeds, guest WiFi",
  "yaml": "---\nmeraki:\n  domains:\n  ...",
  "requested_by": "jo via Claude Code",
  "request_id": "20261208140000-a1b2c3"
}
```

The pull request branch is `nac/site/<site>/<request_id>`.
