# Runtime images for ADR 0024. Worker and Beat reuse the API image.
resource "aws_ecr_repository" "runtime" {
  for_each             = toset(["api", "web"])
  name                 = "${var.name_prefix}/${each.key}"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = false

  image_scanning_configuration {
    scan_on_push = true
  }

  encryption_configuration {
    encryption_type = "KMS"
  }

  tags = merge(var.tags, { Name = "${var.name_prefix}-${each.key}" })
}

resource "aws_ecr_lifecycle_policy" "runtime" {
  for_each   = aws_ecr_repository.runtime
  repository = each.value.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Retain recent immutable tagged images for rollback"
      selection = {
        tagStatus      = "tagged"
        tagPatternList = ["*"]
        countType      = "imageCountMoreThan"
        countNumber    = var.max_images
      }
      action = { type = "expire" }
    }]
  })
}
