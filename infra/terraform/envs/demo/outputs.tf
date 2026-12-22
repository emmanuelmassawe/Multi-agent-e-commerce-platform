output "demo_public_ip" {
  description = "Public IPv4 address of the 7-day demo instance."
  value       = aws_instance.demo.public_ip
}

output "demo_url" {
  description = "HTTP URL of the demo dashboard. No TLS: ADR 0034 scopes the demo to HTTP only."
  value       = "http://${aws_instance.demo.public_ip}"
}

output "instance_id" {
  value = aws_instance.demo.id
}

output "session_manager_command" {
  description = "AWS CLI command that opens a shell without an SSH key."
  value       = "aws ssm start-session --target ${aws_instance.demo.id} --region ${var.aws_region}"
}
