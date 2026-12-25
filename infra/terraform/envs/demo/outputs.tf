output "instance_id" {
  description = "Private EC2 instance ID."
  value       = aws_instance.demo.id
}

output "session_manager_command" {
  description = "Open an SSM shell session to the demo instance."
  value       = "aws ssm start-session --target ${aws_instance.demo.id} --region ${var.aws_region}"
}

output "dashboard_access_command" {
  description = "Forward local port 8080 to the private instance dashboard on port 80."
  value       = "aws ssm start-session --target ${aws_instance.demo.id} --document-name AWS-StartPortForwardingSession --parameters '{\"portNumber\":[\"80\"],\"localPortNumber\":[\"8080\"]}' --region ${var.aws_region}"
}
