import os
from typing import Optional
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass
class ServerConfig:
    """Server configuration"""
    secret_key: str
    token_ttl_hours: int = 24
    max_query_results: int = 10000
    enable_query_logging: bool = True
    log_level: str = "INFO"


@dataclass
class GCPConfig:
    """Google Cloud Platform configuration"""
    credentials_path: Optional[str] = None
    default_project: Optional[str] = None


class Config:
    """Application configuration manager"""
    
    def __init__(self):
        # Server config from environment
        self.server = ServerConfig(
            secret_key=os.getenv('SECRET_KEY', 'change-this-secret-key'),
            token_ttl_hours=int(os.getenv('TOKEN_TTL_HOURS', '24')),
            max_query_results=int(os.getenv('MAX_QUERY_RESULTS', '10000')),
            enable_query_logging=os.getenv('ENABLE_QUERY_LOGGING', 'true').lower() == 'true',
            log_level=os.getenv('LOG_LEVEL', 'INFO')
        )
        
        # GCP config from environment
        self.gcp = GCPConfig(
            credentials_path=os.getenv('GOOGLE_APPLICATION_CREDENTIALS'),
            default_project=os.getenv('GCP_PROJECT')
        )


