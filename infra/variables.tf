variable "region" {
  description = "AWS region for every project resource"
  type        = string
  default     = "us-east-1"
}

variable "suffix" {
  description = "Unique lowercase suffix for globally unique names; same value as in bootstrap"
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9]{3,12}$", var.suffix))
    error_message = "suffix must be 3-12 lowercase letters or digits."
  }
}

variable "alert_email" {
  description = "Email address that receives security alerts"
  type        = string
  sensitive   = true
}

variable "instance_profile_name" {
  description = "Instance profile created by the bootstrap stack"
  type        = string
  default     = "cloudlab-web"
}

variable "availability_zone" {
  description = "AZ for the Hermes server and its data volume (both must be in the same AZ)"
  type        = string
  default     = "us-east-1a"
}

variable "hermes_image" {
  description = "Hermes Agent image pinned by digest (same build as the on-prem server, v0.22.4)"
  type        = string
  default     = "nousresearch/hermes-agent@sha256:7a69201726bc64db2072a1371557137c23312d29705cda2b8ea2a0214a50a4cf"

  validation {
    condition     = can(regex("^[a-z0-9./_-]+@sha256:[0-9a-f]{64}$", var.hermes_image))
    error_message = "hermes_image must be pinned by digest (name@sha256:...), never a mutable tag such as :latest."
  }
}

variable "hermes_secret_parameter" {
  description = "SSM SecureString holding the Hermes .env lines; created by hand (see docs/RUNBOOK.md)"
  type        = string
  default     = "/cloudlab/hermes/env"
}
