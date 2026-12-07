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

output "ecr_repository_urls" {
  value = module.foundation.ecr_repository_urls
}

output "ecs_cluster_arn" {
  value = module.foundation.ecs_cluster_arn
}
