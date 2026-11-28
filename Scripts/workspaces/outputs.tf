output "workspace_instance_id" {
  value = aws_instance.employee_workspace.id
}

output "workspace_private_ip" {
  value = aws_instance.employee_workspace.private_ip
}

output "linux_username" {
  value = local.linux_username
}

output "ssm_connect_command" {
  value = "aws ssm start-session --target ${aws_instance.employee_workspace.id}"
}