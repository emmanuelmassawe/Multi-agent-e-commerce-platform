output "vpc_id" {
  value = module.foundation.vpc_id
}

output "public_subnet_ids" {
  value = module.foundation.public_subnet_ids
}

output "app_subnet_ids" {
  value = module.foundation.app_subnet_ids
}

output "data_subnet_ids" {
  value = module.foundation.data_subnet_ids
}
