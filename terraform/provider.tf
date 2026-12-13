terraform {
  required_version = ">= 1.3"
  required_providers {
    cloudstack = {
      source  = "cloudstack/cloudstack"
      version = "~> 0.5.0"
    }
  }
}

# CLOUDSTACK_API_KEY and CLOUDSTACK_SECRET_KEY are provided in the local shell.
provider "cloudstack" {
  api_url = "https://dku.kloud.zone/client/api"
}
