# TWO TULIPS
# This one file builds a flower shop's website computers.

resource "aws_security_group" "front_door" {
  name        = "two-tulips-front-door"
  description = "Shoppers open the website"

  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_instance" "website" {
  ami                    = "ami-0c2b8ca1dad447f8a"
  instance_type          = "t3.micro"
  vpc_security_group_ids = [aws_security_group.front_door.id]
  tags                   = { Name = "Two Tulips website" }
}

resource "aws_s3_bucket" "photos" {
  bucket        = "two-tulips-photos"
  force_destroy = true
}
