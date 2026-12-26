moved {
  from = proxmox_virtual_environment_vm.debian12_vm
  to   = proxmox_virtual_environment_vm.vm["debian12-vm"]
}

locals {
  vms = jsondecode(file("${path.module}/vms.json"))

  desktop_snippets = {
    xfce     = "desktop-xfce"
    gnome    = "desktop-gnome"
    kde      = "desktop-kde"
    cinnamon = "desktop-cinnamon"
  }
}

resource "proxmox_virtual_environment_vm" "vm" {

  for_each = local.vms

  name      = each.key
  node_name = each.value.node
  vm_id     = each.value.id

  started = true

  lifecycle {
    ignore_changes = [
      started,
      disk[0].import_from,
      initialization[0].user_account[0].password
    ]

    precondition {
      condition = (
        try(each.value.desktop, "terminal") == "terminal" ||
        (
          contains(
            keys(local.desktop_snippets),
            try(each.value.desktop, "terminal")
          ) &&
          try(each.value.installation, "cloud") == "cloud" &&
          try(each.value.cloud_init.enabled, true) &&
          each.value.image == "local:import/debian-12-genericcloud-amd64.qcow2"
        )
      )

      error_message = "Automatic desktop installation requires a supported desktop and the Debian 12 Cloud Image with Cloud-init enabled."
    }
  }

  # Boot order for ISO installation

  boot_order = try(each.value.installation, "cloud") == "iso" ? [
    "scsi0",
    "ide2",
    "net0"
  ] : null

  # QEMU Guest Agent

  agent {
    enabled = each.value.agent
  }
  
  # Prevent kernel panic on cloud images

  dynamic "serial_device" {

    for_each = try(
      each.value.installation,
      "cloud"
    ) == "cloud" ? [1] : []

    content {
      device = "socket"
    }
  }

  # CPU configuration

  cpu {
    cores = each.value.cores
    type  = "host"
  }

  # Memory configuration

  memory {
    dedicated = each.value.memory
  }

  # Disk configuration

  disk {
    datastore_id = each.value.storage
    interface    = "scsi0"
    size         = each.value.disk
    file_format  = "raw"

    import_from = try(
      each.value.installation,
      "cloud"
    ) == "cloud" ? each.value.image : null
  }

  # ISO installation

  dynamic "cdrom" {

    for_each = try(
      each.value.installation,
      "cloud"
    ) == "iso" ? [1] : []

    content {
      interface = "ide2"
      file_id   = each.value.image
    }
  }

  # Network configuration

  network_device {
    bridge = each.value.bridge
  }

  # Cloud-init configuration

  dynamic "initialization" {

    for_each = (
      try(each.value.installation, "cloud") == "cloud" &&
      try(each.value.cloud_init.enabled, true)
    ) ? [1] : []

    content {

      datastore_id = each.value.storage

      # Desktop environment and SSH authentication

      vendor_data_file_id = (
        try(each.value.desktop, "terminal") == "terminal"
        ? (
          try(each.value.cloud_init.ssh_password, false)
          ? "local:snippets/ssh-password.yaml"
          : null
        )
        : "local:snippets/${local.desktop_snippets[each.value.desktop]}${try(each.value.cloud_init.ssh_password, false) ? "-ssh-password" : ""}.yaml"
      )

      # User authentication

      user_account {

        username = try(
          each.value.cloud_init.username,
          "student"
        )

        password = try(
          each.value.cloud_init.password_ref,
          ""
        ) != "" ? sensitive(file("/secrets/vm-passwords/${regex("^[0-9a-f]{32}$", each.value.cloud_init.password_ref)}")) : var.vm_password

        keys = try(
          each.value.cloud_init.ssh_key,
          ""
        ) != "" ? [each.value.cloud_init.ssh_key] : null
      }

      # IPv4 configuration

      ip_config {
        ipv4 {

          address = try(
            each.value.cloud_init.mode,
            "dhcp"
          ) == "static" ? each.value.cloud_init.address : "dhcp"

          gateway = try(
            each.value.cloud_init.mode,
            "dhcp"
          ) == "static" && try(
            each.value.cloud_init.gateway,
            ""
          ) != "" ? each.value.cloud_init.gateway : null
        }
      }

      # Optional DNS configuration

      dynamic "dns" {

        for_each = try(
          each.value.cloud_init.dns,
          ""
        ) != "" ? [1] : []

        content {
          servers = [each.value.cloud_init.dns]
        }
      }
    }
  }

  # Operating system

  operating_system {
    type = "l26"
  }
}
