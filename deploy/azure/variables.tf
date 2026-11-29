variable "subscription_id" {
  description = "Azure subscription selected explicitly; authenticate with az login."
  type        = string
  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", var.subscription_id))
    error_message = "Supply an Azure subscription UUID."
  }
}

variable "location" {
  description = "Azure region; check subscription restrictions and quota before applying."
  type        = string
  default     = "centralindia"
}

variable "name" {
  description = "Dedicated deployment prefix. Do not reuse an existing resource group."
  type        = string
  default     = "vigilai-trial"
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,24}$", var.name))
    error_message = "Use 3–25 lowercase letters, digits or hyphens, starting with a letter."
  }
}

variable "dns_label" {
  description = "Unique public-IP DNS label in the selected region, e.g. vigilai-yourname-123."
  type        = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,61}[a-z0-9]$", var.dns_label))
    error_message = "Use 3–63 lowercase letters, digits or hyphens, starting with a letter and ending with a letter/digit."
  }
}

variable "admin_cidrs" {
  description = "Administrator public IPv4 addresses in /32 form. SSH is never open to the world."
  type        = list(string)
  validation {
    condition     = length(var.admin_cidrs) > 0 && alltrue([for cidr in var.admin_cidrs : can(cidrnetmask(cidr)) && endswith(cidr, "/32")])
    error_message = "Supply at least one IPv4 /32, such as your current public IPv4 followed by /32."
  }
}

variable "ssh_public_key" {
  description = "Existing OpenSSH RSA public key (3072+ bits recommended). Never supply a private key."
  type        = string
  validation {
    condition     = can(regex("^ssh-rsa [A-Za-z0-9+/=]+( [^\r\n]+)?$", trimspace(var.ssh_public_key)))
    error_message = "Supply a single-line OpenSSH RSA public key starting with ssh-rsa."
  }
}

variable "vm_size" {
  description = "Trial-credit VM; x86-64 with at least 2 vCPUs/8 GiB. This is not a free-tier size."
  type        = string
  default     = "Standard_D2s_v5"
  validation {
    condition     = contains(["Standard_D2s_v5", "Standard_D2as_v5", "Standard_B2ms"], var.vm_size)
    error_message = "Choose an allowed x86-64 size: Standard_D2s_v5, Standard_D2as_v5 or Standard_B2ms. Verify regional availability."
  }
}

variable "image_version" {
  description = "Ubuntu 24.04 image version; latest for the first plan, pin a reviewed version for repeatable rebuilds."
  type        = string
  default     = "latest"
}
