provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project   = "cloudlab"
      ManagedBy = "terraform"
      Stack     = "bootstrap"
    }
  }
}
