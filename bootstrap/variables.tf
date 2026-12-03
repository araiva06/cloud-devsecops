variable "region" {
  description = "AWS region for every project resource"
  type        = string
  default     = "us-east-1"
}

variable "suffix" {
  description = "Unique lowercase suffix for globally unique names; reuse the same value in infra"
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9]{3,12}$", var.suffix))
    error_message = "suffix must be 3-12 lowercase letters or digits."
  }
}

variable "github_owner" {
  description = "GitHub user or organization that owns the repository"
  type        = string
}

variable "github_owner_id" {
  description = "Numeric GitHub owner ID (immutable OIDC subject)"
  type        = string
}

variable "github_repo" {
  description = "Repository name"
  type        = string
}

variable "github_repo_id" {
  description = "Numeric GitHub repository ID (immutable OIDC subject)"
  type        = string
}

variable "hermes_secret_parameter" {
  description = "SSM SecureString (created by hand with the AWS CLI) that holds the Hermes .env lines"
  type        = string
  default     = "/cloudlab/hermes/env"

  validation {
    condition     = startswith(var.hermes_secret_parameter, "/cloudlab/")
    error_message = "The parameter name must start with /cloudlab/."
  }
}
