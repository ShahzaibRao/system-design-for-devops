
# Default VPC
data "aws_vpc" "default" {
  default = true
}

# Default Subnet
data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

# Default Security Group
data "aws_security_group" "default" {
  vpc_id = data.aws_vpc.default.id
  name   = "default"
}

# WARNING: ye rule saari inbound traffic allow karta hai taake lab asaan rahe.
# Production mein kabhi aisa na karen. Apni IP tak mehdood karne ke liye
# terraform.tfvars mein allowed_ingress_cidr = "aap-ki-ip/32" set karen.
resource "aws_security_group_rule" "allow_all_ingress" {
  security_group_id = data.aws_security_group.default.id

  type        = "ingress"
  from_port   = 0
  to_port     = 0
  protocol    = "-1"
  cidr_blocks = [var.allowed_ingress_cidr]
}

# Create EC2 instances dynamically
resource "aws_instance" "ubuntu_ec2" {
  for_each = var.instances

  ami           = data.aws_ami.ubuntu.id
  instance_type = each.value.instance_type

  key_name = var.key_name

  subnet_id = data.aws_subnets.default.ids[0]

  vpc_security_group_ids = [
    data.aws_security_group.default.id
  ]

  tags = {
    Name = each.key
    Role = each.value.role
  }
}

# Manage individual EC2 power states
resource "aws_ec2_instance_state" "ubuntu_state" {
  for_each = aws_instance.ubuntu_ec2

  instance_id = each.value.id
  state       = var.instances[each.key].state
}

# Instance details output
output "instance_details" {
  value = {
    for name, instance in aws_instance.ubuntu_ec2 :
    name => {
      id         = instance.id
      public_ip  = instance.public_ip
      private_ip = instance.private_ip
      subnet_id  = instance.subnet_id
      role       = var.instances[name].role
      state      = var.instances[name].state
    }
  }
}

# VPC ID
output "vpc_id" {
  value = data.aws_vpc.default.id
}

# Subnet ID
output "subnet_id" {
  value = data.aws_subnets.default.ids[0]
}

