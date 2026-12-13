variable "name_prefix" {
  type = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,20}$", var.name_prefix))
    error_message = "Use 2–21 lowercase letters, digits, or hyphens, starting with a letter."
  }
}
variable "admin_cidr" {
  type        = string
  description = "The VPN-side IPv4 source /32 or the course-approved restricted source CIDR."
  validation {
    condition     = can(cidrnetmask(var.admin_cidr)) && try(tonumber(split("/", var.admin_cidr)[1]) >= 16, false)
    error_message = "Enter a restricted IPv4 CIDR (/16 through /32)."
  }
}
variable "ssh_public_key_path" {
  type    = string
  default = "~/.ssh/id_ed25519.pub"
}
variable "network_cidr" {
  type    = string
  default = "192.168.44.0/24"
}
variable "network_offering" {
  type    = string
  default = "DefaultIsolatedNetworkOfferingWithSourceNatService"
}
variable "offering" {
  type    = string
  default = "Small"
}
variable "db_offering" {
  type    = string
  default = "Medium"
}
variable "root_disk_size" {
  type    = number
  default = 20
}
variable "app_count" {
  type    = number
  default = 2
  validation {
    condition     = contains([1, 2, 3], var.app_count)
    error_message = "Choose 1, 2 or 3 app VMs."
  }
}
variable "restore_vm" {
  type    = bool
  default = false
}
variable "db_password" {
  type      = string
  sensitive = true
  validation {
    condition     = can(regex("^[a-f0-9]{32,128}$", var.db_password))
    error_message = "Generate a hex password using openssl rand -hex 24."
  }
}
variable "staff_password" {
  type      = string
  sensitive = true
  validation {
    condition     = can(regex("^[a-f0-9]{32,128}$", var.staff_password))
    error_message = "Generate a separate hex password using openssl rand -hex 24."
  }
}
