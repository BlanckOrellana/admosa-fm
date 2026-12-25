output "web_log_group_name" {
  value = aws_cloudwatch_log_group.web.name
}

output "proxy_log_group_name" {
  value = aws_cloudwatch_log_group.proxy.name
}

output "web_log_group_arn" {
  value = aws_cloudwatch_log_group.web.arn
}

output "proxy_log_group_arn" {
  value = aws_cloudwatch_log_group.proxy.arn
}

output "instance_status_alarm_name" {
  value = aws_cloudwatch_metric_alarm.instance_status.alarm_name
}

output "cpu_alarm_name" {
  value = aws_cloudwatch_metric_alarm.cpu_high.alarm_name
}

output "disk_alarm_name" {
  value = aws_cloudwatch_metric_alarm.disk_high.alarm_name
}

output "memory_alarm_name" {
  value = aws_cloudwatch_metric_alarm.memory_high.alarm_name
}

output "host_log_group_name" {
  value = aws_cloudwatch_log_group.host.name
}
