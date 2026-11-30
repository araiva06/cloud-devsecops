output "web_public_ip" {
  value = aws_instance.web.public_ip
}

output "security_group_id" {
  value = aws_security_group.web.id
}

output "data_bucket" {
  value = aws_s3_bucket.data.bucket
}

output "trail_bucket" {
  value = aws_s3_bucket.trail.bucket
}

output "alerts_topic_arn" {
  value = aws_sns_topic.alerts.arn
}
