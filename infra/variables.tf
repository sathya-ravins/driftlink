variable "project" {
  type    = string
  default = "driftlink"
}

variable "environment" {
  type    = string
  default = "dev"
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod."
  }
}

variable "region" {
  type    = string
  default = "eu-west-2"
}

variable "public_base_url" {
  type        = string
  default     = ""
  description = "Base of the short URLs handed out, e.g. https://drift.example. Empty means the API Gateway URL."
}

variable "privacy_epsilon" {
  type        = number
  default     = 1.0
  description = "Privacy budget per click for published hourly counts (ADR 0003). Smaller means more noise."
  validation {
    condition     = var.privacy_epsilon > 0
    error_message = "privacy_epsilon must be positive."
  }
}

variable "drift_threshold_bits" {
  type        = number
  default     = 18
  description = "Fingerprint bits (of 64) that must differ before a link is flagged (docs/results/drift-threshold.md)."
}

variable "lambda_package_dir" {
  type        = string
  default     = "../build/lambda"
  description = "Directory built by `make package`: the driftlink package plus pydantic and httpx for linux/arm64."
}

variable "monthly_budget_usd" {
  type    = number
  default = 5
}

variable "alert_email" {
  type        = string
  description = "Where budget alerts go. Set in terraform.tfvars, which is git-ignored."
}
