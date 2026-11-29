output "resource_group_name" {
  value       = azurerm_resource_group.main.name
  description = "Dedicated resource group managed by this configuration."
}

output "vm_name" {
  value = azurerm_linux_virtual_machine.main.name
}

output "public_ip" {
  value = azurerm_public_ip.main.ip_address
}

output "public_fqdn" {
  value       = azurerm_public_ip.main.fqdn
  description = "Azure-provided DNS name; can be used as VigilAI's HTTPS domain."
}

output "ssh_target" {
  value = "${local.admin_username}@${azurerm_public_ip.main.fqdn}"
}

output "application_url" {
  value       = "https://${azurerm_public_ip.main.fqdn}"
  description = "Available after the separate application deployment and certificate issuance."
}
