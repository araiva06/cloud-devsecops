# ---------- deploy role: the only approved way to change infrastructure ----------
resource "aws_iam_role" "deploy" {
  name        = "cloudlab-gha-deploy"
  description = "terraform apply from GitHub Actions, environment production (main only)"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Action    = ["sts:AssumeRoleWithWebIdentity", "sts:TagSession"]
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          "token.actions.githubusercontent.com:sub" = "${local.sub_prefix}:environment:production"
        }
      }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "deploy_poweruser" {
  role       = aws_iam_role.deploy.name
  policy_arn = "arn:aws:iam::aws:policy/PowerUserAccess"
}

resource "aws_iam_role_policy" "deploy_extra" {
  name = "pass-web-role-and-protect-logging"
  role = aws_iam_role.deploy.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "PassOnlyTheWebRoleToEc2"
        Effect    = "Allow"
        Action    = "iam:PassRole"
        Resource  = aws_iam_role.web.arn
        Condition = { StringEquals = { "iam:PassedToService" = "ec2.amazonaws.com" } }
      },
      {
        Sid      = "ReadTheWebRole"
        Effect   = "Allow"
        Action   = ["iam:GetRole", "iam:GetInstanceProfile"]
        Resource = [aws_iam_role.web.arn, aws_iam_instance_profile.web.arn]
      },
      {
        Sid      = "PipelineCannotStopOrDeleteTheTrail"
        Effect   = "Deny"
        Action   = ["cloudtrail:StopLogging", "cloudtrail:DeleteTrail"]
        Resource = "*"
      }
    ]
  })
}

# ---------- read-only role: plan on pull requests, drift check, detector ----------
resource "aws_iam_role" "readonly" {
  name        = "cloudlab-gha-readonly"
  description = "terraform plan, drift check and detector from GitHub Actions"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Action    = ["sts:AssumeRoleWithWebIdentity", "sts:TagSession"]
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          "token.actions.githubusercontent.com:sub" = [
            "${local.sub_prefix}:pull_request",
            "${local.sub_prefix}:ref:refs/heads/main",
          ]
        }
      }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "readonly_readonly" {
  role       = aws_iam_role.readonly.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

resource "aws_iam_role_policy" "readonly_alerts" {
  name = "publish-security-alerts"
  role = aws_iam_role.readonly.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid      = "PublishToAlertTopic"
      Effect   = "Allow"
      Action   = "sns:Publish"
      Resource = "arn:aws:sns:${var.region}:${local.account_id}:cloudlab-alerts"
    }]
  })
}

# ---------- EC2 role: least privilege, Session Manager instead of SSH ----------
resource "aws_iam_role" "web" {
  name        = "cloudlab-web"
  description = "Instance role for the Hermes Agent server"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "web_ssm" {
  role       = aws_iam_role.web.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

# The instance reads only its own secrets. The parameter is created by hand with the AWS CLI
# (not by Terraform) so the LLM API key never lands in a Terraform state file.
# SecureString uses the AWS managed key alias/aws/ssm, so no KMS statement is needed.
resource "aws_iam_role_policy" "web_read_hermes_secrets" {
  name = "read-hermes-secrets-only"
  role = aws_iam_role.web.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid      = "ReadHermesSecretParameter"
      Effect   = "Allow"
      Action   = ["ssm:GetParameter"]
      Resource = "arn:aws:ssm:${var.region}:${local.account_id}:parameter${var.hermes_secret_parameter}"
    }]
  })
}

resource "aws_iam_instance_profile" "web" {
  name = "cloudlab-web"
  role = aws_iam_role.web.name
}
