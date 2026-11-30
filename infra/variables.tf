variable "region" {
  description = "AWS region (Learner Lab allows us-east-1)"
  type        = string
  default     = "us-east-1"
}

variable "suffix" {
  description = "Unique lowercase suffix for globally unique names, e.g. a1sam"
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
