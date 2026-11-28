# ==============================================================================
# FILE: 05-database.tf
# RESPONSIBILITY: Persistent Isolated RDS MySQL 8.0 Employee Database
# ==============================================================================

resource "aws_db_subnet_group" "db_subnet_group" {
  name       = "main-db-subnet-group"
  subnet_ids = [aws_subnet.private_db_1a.id, aws_subnet.private_db_1b.id]

  tags = {
    Name      = "Main-DB-Subnet-Group"
    Component = "database"
  }
}

resource "aws_db_instance" "mysql_db" {
  identifier             = "main-mysql-db"
  engine                 = "mysql"
  engine_version         = "8.0"
  instance_class         = "db.t3.micro"
  allocated_storage      = 20
  storage_type           = "gp3"
  storage_encrypted      = true
  db_name                = var.db_name
  username               = var.db_username
  password               = var.db_password
  db_subnet_group_name   = aws_db_subnet_group.db_subnet_group.name
  vpc_security_group_ids = [aws_security_group.db_sg.id]
  publicly_accessible    = false
  skip_final_snapshot    = true

  tags = {
    Name      = "Main-MySQL-Database"
    Component = "database"
  }
}