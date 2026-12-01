data "aws_caller_identity" "current" {}

# GitHub Actions can prove who it is with a short-lived OIDC token; no AWS keys are stored in GitHub
resource "aws_iam_openid_connect_provider" "github" {
  url             = "https://token.actions.githubusercontent.com"
  client_id_list  = ["sts.amazonaws.com"]
  thumbprint_list = ["6938fd4d98bab03faadb97b34396831e3780aea1", "1c58a3a8518e8759bf075b76b750d4f2df264fcd"]
}

locals {
  account_id = data.aws_caller_identity.current.account_id
  # Immutable subject format (repositories created after July 15, 2026): owner and repo carry numeric IDs
  sub_prefix = "repo:${var.github_owner}@${var.github_owner_id}/${var.github_repo}@${var.github_repo_id}"
}
