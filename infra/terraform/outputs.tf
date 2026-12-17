output "ecr_repository_url" {
  value = aws_ecr_repository.app.repository_url
}

output "github_deploy_role_arn" {
  description = "Use em vars.AWS_ROLE_ARN do GitHub Actions."
  value       = aws_iam_role.github_deploy.arn
}

output "sns_topic_arn" {
  value = aws_sns_topic.alerts.arn
}

output "log_group_name" {
  value = aws_cloudwatch_log_group.app.name
}
