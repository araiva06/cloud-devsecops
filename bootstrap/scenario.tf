# Low-privilege identity used only to simulate changes made outside the pipeline.
# No console password and no access key here: the key is created by hand during the
# scenario (that action itself is detected) and deleted afterwards.
resource "aws_iam_user" "sim_attacker" {
  #checkov:skip=CKV_AWS_273:By design - a separate IAM user is needed to simulate a leaked access key; it is removed after the tests
  name          = "sim-attacker"
  force_destroy = true
}

resource "aws_iam_group" "scenario" {
  name = "cloudlab-scenario"
}

resource "aws_iam_user_group_membership" "sim_attacker" {
  user   = aws_iam_user.sim_attacker.name
  groups = [aws_iam_group.scenario.name]
}

resource "aws_iam_group_policy" "scenario" {
  name  = "scenario-actions-only"
  group = aws_iam_group.scenario.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "S2ChangeSecurityGroupOutsidePipeline"
        Effect   = "Allow"
        Action   = ["ec2:AuthorizeSecurityGroupIngress", "ec2:RevokeSecurityGroupIngress"]
        Resource = "arn:aws:ec2:${var.region}:${local.account_id}:security-group/*"
      },
      {
        Sid      = "DescribeOnly"
        Effect   = "Allow"
        Action   = ["ec2:DescribeSecurityGroups", "ec2:DescribeSecurityGroupRules"]
        Resource = "*"
      },
      {
        Sid      = "S3TagBucketWithLeakedKey"
        Effect   = "Allow"
        Action   = ["s3:GetBucketTagging", "s3:PutBucketTagging"]
        Resource = "arn:aws:s3:::cloudlab-data-${var.suffix}"
      },
      {
        Sid      = "S4StopAndRestartLogging"
        Effect   = "Allow"
        Action   = ["cloudtrail:StopLogging", "cloudtrail:StartLogging", "cloudtrail:GetTrailStatus"]
        Resource = "arn:aws:cloudtrail:${var.region}:${local.account_id}:trail/cloudlab-trail"
      }
    ]
  })
}
