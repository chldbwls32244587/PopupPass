output "entry_ip" {
  value = cloudstack_ipaddress.entry.ip_address
}
output "private_ips" {
  value = { for name, config in local.machines : name => config.ip }
}
