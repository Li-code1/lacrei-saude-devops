variable "aws_region" {
  description = "Região AWS."
  type        = string
  default     = "us-east-1"
}

variable "app_name" {
  description = "Nome base dos recursos."
  type        = string
  default     = "lacrei-saude-devops"
}

variable "github_repository" {
  description = "Repositório autorizado a assumir a role via OIDC, no formato dono/repo."
  type        = string
}

variable "oidc_provider_arn" {
  description = "ARN do provedor OIDC do GitHub já existente na conta (token.actions.githubusercontent.com)."
  type        = string
}

variable "alert_email" {
  description = "E-mail que receberá os alertas (a assinatura precisa ser confirmada)."
  type        = string
}

variable "log_retention_days" {
  description = "Retenção dos logs no CloudWatch."
  type        = number
  default     = 30
}
