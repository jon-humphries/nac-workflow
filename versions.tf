terraform {
  required_version = ">= 1.9.0"

  # Terraform Cloud holds state and locking. Organization and workspace come from
  # TF_CLOUD_ORGANIZATION and TF_WORKSPACE. Set the workspace execution mode to "Local" so
  # plans run in GitHub Actions, where MERAKI_API_KEY is available as a secret.
  cloud {}

  required_providers {
    meraki = {
      source  = "CiscoDevNet/meraki"
      version = ">= 1.17.0, < 2.0.0"
    }
    utils = {
      source  = "netascode/utils"
      version = ">= 2.6.0, < 3.0.0"
    }
    local = {
      source  = "hashicorp/local"
      version = ">= 2.5.0, < 3.0.0"
    }
  }
}

# Reads MERAKI_API_KEY from the environment.
provider "meraki" {}
