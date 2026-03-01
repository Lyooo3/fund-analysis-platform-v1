import os
import sys
import time
from sshtunnel import SSHTunnelForwarder
import pymysql
import paramiko

# Configuration
SSH_HOST = "101.37.24.171"
SSH_PORT = 22
SSH_USER = "root"
SSH_PASS = "@lzl123456"

DB_USER = "root"
DB_PASS = "7a33edc2387c8ca0"
DB_NAME = "fund_analysis_v1"

# Patch paramiko
if not hasattr(paramiko, 'DSSKey'):
    class DSSKey: pass
    paramiko.DSSKey = DSSKey

print(f"Testing connection to {SSH_HOST}...")

try:
    server = SSHTunnelForwarder(
        (SSH_HOST, SSH_PORT),
        ssh_username=SSH_USER,
        ssh_password=SSH_PASS,
        remote_bind_address=('127.0.0.1', 3306),
        host_pkey_directories=[] # Disable host key check
    )
    
    server.start()
    print(f"SSH Tunnel established on local port {server.local_bind_port}")
    
    print(f"Attempting MySQL connection with user '{DB_USER}' and password '{DB_PASS}'...")
    
    conn = pymysql.connect(
        host='127.0.0.1',
        port=server.local_bind_port,
        user=DB_USER,
        password=DB_PASS,
        database=DB_NAME
    )
    
    print("MySQL Connection SUCCESS!")
    
    with conn.cursor() as cursor:
        cursor.execute("SELECT VERSION()")
        version = cursor.fetchone()
        print(f"MySQL Version: {version[0]}")
        
        cursor.execute("SHOW TABLES")
        tables = cursor.fetchall()
        print("Tables:", [t[0] for t in tables])
        
    conn.close()
    
except pymysql.err.OperationalError as e:
    print(f"MySQL Login Failed: {e}")
    print("Please verify the MySQL password.")
except Exception as e:
    print(f"An error occurred: {e}")
finally:
    if 'server' in locals() and server.is_active:
        server.stop()
