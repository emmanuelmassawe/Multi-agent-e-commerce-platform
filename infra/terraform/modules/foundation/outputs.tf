output "vpc_id" {
  value = module.network.vpc_id
}

output "public_subnet_ids" {
  value = module.network.public_subnet_ids
}

output "app_subnet_ids" {
  value = module.network.app_subnet_ids
}

output "data_subnet_ids" {
  value = module.network.data_subnet_ids
}

output "ecr_repository_urls" {
  value = module.ecr.repository_urls
}

output "ecs_cluster_arn" {
  value = module.ecs_cluster.cluster_arn
}

output "storage_bucket_names" {
  value = module.s3.bucket_names
}

output "storage_bucket_arns" {
  value = module.s3.bucket_arns
}

output "storage_kms_key_arn" {
  value = module.s3.kms_key_arn
}
