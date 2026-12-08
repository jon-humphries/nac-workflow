# Network as Code for Meraki: every *.nac.yaml file under data/ and data/sites/ is merged
# into one data model by the official netascode module and applied to the Meraki org.
#
# Credentials come from the environment, never from this repo:
#   MERAKI_API_KEY             Dashboard API key (write access to the org)
#   MERAKI_ORG_NAME            name of the existing organization (data/org.nac.yaml uses !env)
#   NAC_CORPORATE_PSK          PSK for the corporate SSID of the standard branch template
#   TF_CLOUD_ORGANIZATION      Terraform Cloud organization
#   TF_WORKSPACE               Terraform Cloud workspace (execution mode: Local)
#   TF_TOKEN_app_terraform_io  Terraform Cloud API token

module "meraki" {
  source  = "netascode/nac-meraki/meraki"
  version = "0.13.0"

  # The module reads *.yaml in each directory (not recursively), so sites/ is listed too.
  yaml_directories = ["data", "data/sites"]

  # Merged model with templates applied. CI uploads it so reviewers can see exactly what
  # Terraform will build from the AI-generated site file.
  write_model_file = "model.nac.yaml"
}
