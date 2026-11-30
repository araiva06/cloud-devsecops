# S1 test: a developer opens SSH to the whole internet
resource "aws_security_group_rule" "ssh_anywhere" {
  type              = "ingress"
  description       = "SSH for quick debugging"
  from_port         = 22
  to_port           = 22
  protocol          = "tcp"
  cidr_blocks       = ["0.0.0.0/0"]
  security_group_id = aws_security_group.web.id
}
