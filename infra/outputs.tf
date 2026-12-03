output "instance_id" {
  value = aws_instance.hermes.id
}

output "security_group_id" {
  value = aws_security_group.hermes.id
}

output "dashboard_tunnel_command" {
  description = "Run on your own machine, then open http://localhost:9119"
  value       = "aws ssm start-session --target ${aws_instance.hermes.id} --document-name AWS-StartPortForwardingSession --parameters portNumber=9119,localPortNumber=9119"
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
