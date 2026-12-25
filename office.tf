# TEACUP DENTAL
# This one file builds every office's computers.
# Add an office to the list, and Terraform builds the whole thing.

# ---------------------------------------------------------------
# 1. THE OFFICES
# ---------------------------------------------------------------
locals {
  offices = {

    duluth = {
      sign         = "Teacup Dental Duluth"
      place        = "us-east-2" # where the server and the patient files live
      copies_place = "us-west-2" # where the night copies live
      network      = "10.1.0.0/16"
      office_line  = "198.51.100.24/32" # the office's own internet address
      staff        = ["ines", "joel"]   # who can open the patient files
    }

  }
}

# ---------------------------------------------------------------
# 2. THE PRIVATE NETWORK
#    The office's computers talk to each other in here.
#    The rooms are the part of it where the server sits.
# ---------------------------------------------------------------
resource "aws_vpc" "network" {
  for_each   = local.offices
  region     = each.value.place
  cidr_block = each.value.network
  tags       = { Name = each.value.sign, Office = each.key }
}

resource "aws_subnet" "rooms" {
  for_each          = local.offices
  region            = each.value.place
  vpc_id            = aws_vpc.network[each.key].id
  cidr_block        = cidrsubnet(each.value.network, 8, 1)
  availability_zone = "${each.value.place}a" # one zone in that place, like us-east-2a
  tags              = { Name = each.value.sign, Office = each.key }
}

# ---------------------------------------------------------------
# 3. THE DOORS
#    A door lets people on the internet reach one program.
# ---------------------------------------------------------------
resource "aws_security_group" "booking_door" {
  for_each    = local.offices
  region      = each.value.place
  name        = "${each.key}-booking-door"
  description = "Patients book a visit on the web page"
  vpc_id      = aws_vpc.network[each.key].id
  tags        = { Name = each.value.sign, Office = each.key }

  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_security_group" "files_door" {
  for_each    = local.offices
  region      = each.value.place
  name        = "${each.key}-files-door"
  description = "The front desk opens patient files"
  vpc_id      = aws_vpc.network[each.key].id
  tags        = { Name = each.value.sign, Office = each.key }

  ingress {
    from_port   = 445
    to_port     = 445
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# ---------------------------------------------------------------
# 4. THE SERVER
#    It runs the booking page and hands out the patient files.
#    It reads the staff list once, when it starts up. So when the
#    list changes, the office gets a fresh server with the new list.
# ---------------------------------------------------------------
resource "aws_instance" "server" {
  for_each      = local.offices
  region        = each.value.place
  ami           = "ami-0c2b8ca1dad447f8a"
  instance_type = "t3.medium"
  subnet_id     = aws_subnet.rooms[each.key].id
  tags          = { Name = each.value.sign, Office = each.key }

  vpc_security_group_ids = [
    aws_security_group.booking_door[each.key].id,
    aws_security_group.files_door[each.key].id,
  ]

  user_data                   = <<-EOT
    #!/bin/bash
    start-booking-page
    open-patient-files-for ${join(" ", sort(each.value.staff))}
  EOT
  user_data_replace_on_change = true
}

# ---------------------------------------------------------------
# 5. THE PATIENT FILES
#    The drive holds X-rays, charts and phone numbers.
#    Every night, a copy of it goes into the night copies.
# ---------------------------------------------------------------
resource "aws_ebs_volume" "patient_drive" {
  for_each          = local.offices
  region            = each.value.place
  availability_zone = aws_instance.server[each.key].availability_zone # the same zone as the server
  size              = 500
  type              = "gp3"
  tags              = { Name = each.value.sign, Office = each.key }
}

resource "aws_volume_attachment" "drive_cable" {
  for_each    = local.offices
  region      = each.value.place
  device_name = "/dev/sdf"
  instance_id = aws_instance.server[each.key].id
  volume_id   = aws_ebs_volume.patient_drive[each.key].id
}

resource "aws_s3_bucket" "night_copies" {
  for_each = local.offices
  region   = each.value.copies_place
  bucket   = "teacup-${each.key}-night-copies"
}
