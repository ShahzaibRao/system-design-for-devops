variable "instances" {
  description = "EC2 instances configuration"

  type = map(object({
    role          = string
    instance_type = string
    state         = string
  }))

  validation {
    condition = alltrue([
      for vm in values(var.instances) :
      contains(["running", "stopped"], vm.state)
    ])

    error_message = "VM state must be running or stopped."
  }
}

variable "aws_region" {
  description = "AWS region jahan VMs banengi"
  type        = string
  default     = "eu-north-1"
}

variable "key_name" {
  description = "AWS EC2 key pair ka naam jo aap ne apne account mein banaya hai"
  type        = string
}

variable "allowed_ingress_cidr" {
  description = "Inbound traffic kis IP se allow ho. Lab ke liye default sab, behtar hai apni IP/32 likhen"
  type        = string
  default     = "0.0.0.0/0"
}
