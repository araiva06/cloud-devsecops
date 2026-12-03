# ---------- Hermes Agent on EC2 ----------
# The agent only makes outbound calls (Docker Hub, the LLM API, SSM), so nothing listens on the internet.
# The dashboard is published on 127.0.0.1 inside the instance and reached through an SSM port-forwarding
# session, which needs IAM credentials and is recorded in CloudTrail.

locals {
  # Nitro instances expose EBS volumes as NVMe devices; this symlink always points at our data volume
  hermes_data_device = "/dev/disk/by-id/nvme-Amazon_Elastic_Block_Store_${replace(aws_ebs_volume.hermes_data.id, "-", "")}"
}

data "aws_subnet" "hermes" {
  vpc_id            = data.aws_vpc.default.id
  availability_zone = var.availability_zone
  default_for_az    = true
}

# ---------- Security group: no inbound rules at all ----------
# ingress = [] is explicit on purpose: if the argument were omitted, Terraform would not manage
# inbound rules, and a rule added outside the pipeline (scenario S2) would never show up as drift.
resource "aws_security_group" "hermes" {
  name        = "cloudlab-hermes-sg"
  description = "Hermes Agent server - no inbound rules, outbound HTTP and HTTPS only"
  vpc_id      = data.aws_vpc.default.id
  ingress     = []

  egress {
    description = "HTTPS out for Docker Hub, the LLM API and SSM"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "HTTP out for OS package updates"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "cloudlab-hermes-sg"
  }
}

# ---------- Data volume: keeps config, memories and sessions when the instance is replaced ----------
resource "aws_ebs_volume" "hermes_data" {
  #checkov:skip=CKV_AWS_189:Out of scope - a customer-managed KMS key costs money; the AWS managed EBS key still encrypts the volume
  availability_zone = data.aws_subnet.hermes.availability_zone
  size              = 5
  type              = "gp3"
  encrypted         = true

  tags = {
    Name = "cloudlab-hermes-data"
  }
}

# ---------- Hermes server ----------
resource "aws_instance" "hermes" {
  ami                         = data.aws_ami.al2023.id
  instance_type               = "t3.small"
  subnet_id                   = data.aws_subnet.hermes.id
  vpc_security_group_ids      = [aws_security_group.hermes.id]
  iam_instance_profile        = var.instance_profile_name
  monitoring                  = true
  ebs_optimized               = true
  user_data_replace_on_change = true

  user_data = templatefile("${path.module}/templates/hermes-user-data.sh.tftpl", {
    region       = var.region
    image        = var.hermes_image
    secret_param = var.hermes_secret_parameter
    data_device  = local.hermes_data_device
  })

  # IMDSv2 only, and hop limit 1 so code inside the container cannot fetch the instance role credentials
  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
    instance_metadata_tags      = "disabled"
  }

  # The Hermes image is about 4.6 GB, so the default 8 GB root volume is too small
  root_block_device {
    encrypted   = true
    volume_type = "gp3"
    volume_size = 30
  }

  tags = {
    Name = "cloudlab-hermes"
  }

  # Amazon publishes new AL2023 AMIs often; without this every new AMI would replace the
  # instance on the next deploy and show up as false "drift" in the daily check
  lifecycle {
    ignore_changes = [ami]
  }
}

resource "aws_volume_attachment" "hermes_data" {
  device_name                    = "/dev/sdf"
  volume_id                      = aws_ebs_volume.hermes_data.id
  instance_id                    = aws_instance.hermes.id
  stop_instance_before_detaching = true
}
