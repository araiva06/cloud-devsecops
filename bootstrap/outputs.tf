output "account_id" {
  value = local.account_id
}

output "state_bucket" {
  value = aws_s3_bucket.state.bucket
}

output "deploy_role_arn" {
  value = aws_iam_role.deploy.arn
}

output "readonly_role_arn" {
  value = aws_iam_role.readonly.arn
}

output "instance_profile_name" {
  value = aws_iam_instance_profile.web.name
}

output "oidc_subject_prefix" {
  value = local.sub_prefix
}

output "hermes_secret_parameter" {
  value = var.hermes_secret_parameter
}
