from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from sshtunnel import SSHTunnelForwarder
import os
from dotenv import load_dotenv
import time

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), 'backend', '.env'))

# SSH Config
SSH_HOST = os.getenv("SSH_HOST", "101.37.24.171")
SSH_PORT = int(os.getenv("SSH_PORT", 22))
SSH_USER = os.getenv("SSH_USER", "root")
SSH_PASSWORD = os.getenv("SSH_PASSWORD")
SSH_PKEY = os.getenv("SSH_PRIVATE_KEY_PATH")

# DB Config
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "7a33edc2387c8ca0")
DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", 3306))
DB_NAME = os.getenv("DB_NAME", "fund_analysis_v1")

server = None
tunnel_local_port = None

# Try to establish SSH tunnel if configured
if SSH_HOST and (SSH_PASSWORD or SSH_PKEY):
    try:
        print(f"Establishing SSH Tunnel to {SSH_HOST}...")
        
        # Monkey patch for sshtunnel issue with newer paramiko
        # https://github.com/pahaz/sshtunnel/issues/234
        import paramiko
        if not hasattr(paramiko, 'DSSKey'):
             class DSSKey: pass
             paramiko.DSSKey = DSSKey

        ssh_args = {
            "ssh_address_or_host": (SSH_HOST, SSH_PORT),
            "ssh_username": SSH_USER,
            "remote_bind_address": (DB_HOST, DB_PORT),
            "host_pkey_directories": [], # Disable known_hosts check
            "set_keepalive": 30.0, # Add keepalive to prevent timeout
        }
        
        if SSH_PASSWORD:
            ssh_args["ssh_password"] = SSH_PASSWORD
        if SSH_PKEY:
            ssh_args["ssh_pkey"] = SSH_PKEY
            
        server = SSHTunnelForwarder(**ssh_args)
        server.start()
        tunnel_local_port = server.local_bind_port
        print(f"SSH Tunnel established. Local bind port: {tunnel_local_port}")
        
        # Override DB Host/Port to tunnel
        SQLALCHEMY_DATABASE_URL = f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@127.0.0.1:{tunnel_local_port}/{DB_NAME}"
    except Exception as e:
        print(f"Failed to start SSH tunnel: {e}")
        # Fallback to direct connection or existing env
        SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL", f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{SSH_HOST}/{DB_NAME}")
else:
    # Direct connection
    SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL", f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{SSH_HOST}/{DB_NAME}")

print(f"Connecting to DB: {SQLALCHEMY_DATABASE_URL.replace(DB_PASSWORD, '******')}")

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    pool_recycle=3600,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

