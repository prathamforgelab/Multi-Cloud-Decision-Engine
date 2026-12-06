output "container_app_fqdn" {
  description = "Ingress FQDN for Azure Container App"
  value       = azurerm_container_app.api.ingress[0].fqdn
}

output "storage_account_name" {
  description = "Private Azure Blob storage account name"
  value       = azurerm_storage_account.assets.name
}
