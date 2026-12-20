terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "5.93.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

/*

Europe
Frankfurt
Ireland
London
Paris
Stockholm
eu-central-l
eu-west-l
eu-west-2
eu-west-3
eu-north-l

*/
