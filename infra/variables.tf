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
}

variable "instance_profile_name" {
  description = "Instance profile created by the bootstrap stack"
  type        = string
  default     = "cloudlab-web"
}
