data "cloudstack_template" "ubuntu" {
  template_filter = "featured"
  filter {
    name  = "name"
    value = "^Ubuntu_24.04$"
  }
}
data "cloudstack_service_offering" "vm" {
  for_each = toset([var.offering, var.db_offering])
  filter {
    name  = "name"
    value = "^${each.key}$"
  }
}
resource "cloudstack_network" "popup" {
  name             = "${var.name_prefix}-net"
  display_text     = "Popup QR isolated network"
  zone             = "DKU"
  cidr             = var.network_cidr
  network_offering = var.network_offering
}
resource "cloudstack_egress_firewall" "packages" {
  depends_on  = [cloudstack_instance.vm]
  parallelism = 1
  network_id  = cloudstack_network.popup.id
  rule {
    cidr_list = ["0.0.0.0/0"]
    protocol  = "tcp"
    ports     = ["80", "443", "53"]
  }
  rule {
    cidr_list = ["0.0.0.0/0"]
    protocol  = "udp"
    ports     = ["53"]
  }
}
locals {
  edge_ip = cidrhost(var.network_cidr, 10)
  db_ip   = cidrhost(var.network_cidr, 20)
  dr_ip   = cidrhost(var.network_cidr, 21)
  app_ips = [for offset in [31, 32, 33] : cidrhost(var.network_cidr, offset)]
  targets = [for ip in local.app_ips : "${ip}:8000"]
  files = {
    edge = [
      { path = "/etc/nginx/conf.d/popup.conf", content = templatefile("${path.module}/nginx.tftpl", { app_ips = slice(local.app_ips, 0, 1) }) },
      { path = "/etc/prometheus/prometheus.yml", content = yamlencode({
        global         = { scrape_interval = "5s" }
        scrape_configs = [{ job_name = "popup", static_configs = [{ targets = local.targets }] }]
      }) },
      { path = "/etc/default/prometheus", content = "ARGS=\"--web.listen-address=127.0.0.1:9090\"\n" }
    ]
    db = [{ path = "/etc/popup-db.env", permissions = "0600", content = "DB_PASSWORD=${var.db_password}\nEDGE_IP=${local.edge_ip}\nAPP_IPS='${join(" ", local.app_ips)}'\n" }]
    app = [
      { path = "/opt/popup/app.py", content = file("${path.module}/../app/app.py") },
      { path = "/etc/systemd/system/popup.service", content = file("${path.module}/../config/popup.service") },
      { path = "/etc/popup.env", permissions = "0600", content = "DB_HOST=${local.db_ip}\nDB_PASSWORD=${var.db_password}\nSTAFF_PASSWORD=${var.staff_password}\n" },
      { path = "/etc/popup-network.env", content = "EDGE_IP=${local.edge_ip}\n" }
    ]
  }
  machines = merge(
    {
      edge = { role = "edge", ip = local.edge_ip, offering = var.offering }
      db   = { role = "db", ip = local.db_ip, offering = var.db_offering }
    },
    { for i in range(var.app_count) : "app${i + 1}" => { role = "app", ip = local.app_ips[i], offering = var.offering } },
    var.restore_vm ? { restore = { role = "db", ip = local.dr_ip, offering = var.db_offering } } : {}
  )
}
resource "cloudstack_instance" "vm" {
  for_each         = local.machines
  name             = "${var.name_prefix}-${each.key}"
  service_offering = data.cloudstack_service_offering.vm[each.value.offering].id
  template         = data.cloudstack_template.ubuntu.id
  zone             = "DKU"
  network_id       = cloudstack_network.popup.id
  ip_address       = each.value.ip
  root_disk_size   = var.root_disk_size
  expunge          = true

  user_data = "#cloud-config\n${yamlencode({
    ssh_pwauth = false
    users = ["default", {
      name                = "ubuntu"
      lock_passwd         = true
      shell               = "/bin/bash"
      sudo                = ["ALL=(ALL) NOPASSWD:ALL"]
      ssh_authorized_keys = [trimspace(file(pathexpand(var.ssh_public_key_path)))]
    }]
    write_files = concat(local.files[each.value.role], [{
      path        = "/opt/popup/bootstrap.sh"
      permissions = "0700"
      content     = file("${path.module}/../config/${each.value.role}.sh")
    }])
    runcmd = [["bash", "/opt/popup/bootstrap.sh"]]
  })}"
}
resource "cloudstack_ipaddress" "entry" {
  network_id = cloudstack_network.popup.id
  zone       = "DKU"
  depends_on = [cloudstack_instance.vm]
}
resource "cloudstack_port_forward" "ssh" {
  ip_address_id = cloudstack_ipaddress.entry.id
  forward {
    protocol           = "tcp"
    private_port       = 22
    public_port        = 2201
    virtual_machine_id = cloudstack_instance.vm["edge"].id
  }
}
resource "cloudstack_firewall" "ssh" {
  ip_address_id = cloudstack_ipaddress.entry.id
  rule {
    protocol  = "tcp"
    ports     = ["2201"]
    cidr_list = [var.admin_cidr]
  }
}
