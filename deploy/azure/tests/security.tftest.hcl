# Plan-only tests with a mocked provider. No Azure login or resources are used.
mock_provider "azurerm" {}

variables {
  subscription_id = "00000000-0000-0000-0000-000000000001"
  dns_label       = "vigilai-test-123"
  admin_cidrs     = ["203.0.113.10/32"]
  ssh_public_key  = file("tests/ssh_fixture.pub")
}

run "private_services_and_key_only_access" {
  command = plan

  assert {
    condition     = azurerm_linux_virtual_machine.main.disable_password_authentication && azurerm_linux_virtual_machine.main.secure_boot_enabled && azurerm_linux_virtual_machine.main.vtpm_enabled
    error_message = "VM must use key-only SSH, Secure Boot and vTPM."
  }

  assert {
    condition     = alltrue([for rule in azurerm_network_security_group.main.security_rule : contains(["22", "80", "443"], rule.destination_port_range) if rule.access == "Allow"]) && length([for rule in azurerm_network_security_group.main.security_rule : rule if rule.access == "Allow"]) == 3
    error_message = "Only SSH/HTTP/HTTPS may be opened; API/database/dev ports must stay private."
  }

  assert {
    condition     = one([for rule in azurerm_network_security_group.main.security_rule : rule if rule.destination_port_range == "22"]).source_address_prefixes == toset(var.admin_cidrs)
    error_message = "SSH must be restricted to the administrator /32 addresses."
  }

  assert {
    condition     = one([for rule in azurerm_network_security_group.main.security_rule : rule if rule.priority == 4096]).access == "Deny"
    error_message = "Other inbound traffic, including Azure's VNet default, must be denied."
  }

  assert {
    condition     = azurerm_public_ip.main.allocation_method == "Static" && azurerm_public_ip.main.sku == "Standard" && azurerm_linux_virtual_machine.main.os_disk[0].disk_size_gb >= 128
    error_message = "Use the documented static Standard IPv4 and persistent disk capacity."
  }

  assert {
    condition     = yamldecode(base64decode(azurerm_linux_virtual_machine.main.custom_data)).ssh_pwauth == false && yamldecode(base64decode(azurerm_linux_virtual_machine.main.custom_data)).disable_root == true
    error_message = "The rendered cloud-init document must parse and disable root/password SSH login."
  }
}

run "reject_worldwide_ssh" {
  command = plan
  variables {
    admin_cidrs = ["0.0.0.0/0"]
  }
  expect_failures = [var.admin_cidrs]
}

run "reject_ipv6_ssh" {
  command = plan
  variables {
    admin_cidrs = ["::/0"]
  }
  expect_failures = [var.admin_cidrs]
}

run "reject_missing_ssh_sources" {
  command = plan
  variables {
    admin_cidrs = []
  }
  expect_failures = [var.admin_cidrs]
}

run "reject_private_key_input" {
  command = plan
  variables {
    ssh_public_key = "-----BEGIN OPENSSH PRIVATE KEY-----"
  }
  expect_failures = [var.ssh_public_key]
}

run "reject_undersized_vm" {
  command = plan
  variables {
    vm_size = "Standard_B1s"
  }
  expect_failures = [var.vm_size]
}
