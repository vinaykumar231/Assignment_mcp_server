import logging
import hashlib
import secrets
from typing import Any, Dict, List, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
import jwt

logger = logging.getLogger(__name__)


@dataclass
class ClientSession:
    """Authenticated client session"""
    client_id: str
    client_secret_hash: str
    project_id: str
    authenticated_at: datetime
    token: str
    allowed_datasets: List[str]
    metadata: Dict[str, Any]
    
    def is_expired(self, ttl_hours: int = 24) -> bool:
        """Check if session expired"""
        return datetime.now() - self.authenticated_at > timedelta(hours=ttl_hours)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        data = asdict(self)
        data['authenticated_at'] = self.authenticated_at.isoformat()
        return data


class AuthenticationManager:
    """OAuth-style authentication manager"""
    
    def __init__(self, secret_key: str, token_ttl_hours: int = 24):
        self.secret_key = secret_key
        self.token_ttl_hours = token_ttl_hours
        self.sessions: Dict[str, ClientSession] = {}
        self.registered_clients: Dict[str, Dict[str, Any]] = {}
        logger.info("Authentication manager initialized")
    
    def register_client(
        self,
        client_id: str,
        client_secret: str,
        project_id: str,
        allowed_datasets: List[str],
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Register new client"""
        try:
            if client_id in self.registered_clients:
                logger.warning(f"Client already registered: {client_id}")
                return False
            
            secret_hash = self._hash_secret(client_secret)
            self.registered_clients[client_id] = {
                'secret_hash': secret_hash,
                'project_id': project_id,
                'allowed_datasets': allowed_datasets,
                'metadata': metadata or {},
                'created_at': datetime.now().isoformat(),
                'enabled': True
            }
            
            logger.info(f"Client registered: {client_id} (project: {project_id})")
            return True
        except Exception as e:
            logger.error(f"Failed to register client {client_id}: {e}")
            return False
    
    def _hash_secret(self, secret: str) -> str:
        """Securely hash secret using PBKDF2"""
        return hashlib.pbkdf2_hmac(
            'sha256',
            secret.encode(),
            self.secret_key.encode(),
            100000  # 100,000 iterations
        ).hex()
    
    def authenticate(
        self,
        client_id: str,
        client_secret: str
    ) -> Optional[str]:
        """Authenticate and create session"""
        if client_id not in self.registered_clients:
            logger.warning(f"Auth failed: Unknown client {client_id}")
            return None
        
        client_data = self.registered_clients[client_id]
        
        if not client_data.get('enabled', True):
            logger.warning(f"Auth failed: Disabled client {client_id}")
            return None
        
        secret_hash = self._hash_secret(client_secret)
        
        if secret_hash != client_data['secret_hash']:
            logger.warning(f"Auth failed: Invalid secret for {client_id}")
            return None
        
        # Generate JWT token
        token_payload = {
            'client_id': client_id,
            'iat': datetime.now().timestamp(),
            'exp': (datetime.now() + timedelta(hours=self.token_ttl_hours)).timestamp(),
            'jti': secrets.token_urlsafe(16)
        }
        
        token = jwt.encode(token_payload, self.secret_key, algorithm='HS256')
        
        # Create session
        session = ClientSession(
            client_id=client_id,
            client_secret_hash=secret_hash,
            project_id=client_data['project_id'],
            authenticated_at=datetime.now(),
            token=token,
            allowed_datasets=client_data['allowed_datasets'],
            metadata=client_data.get('metadata', {})
        )
        
        self.sessions[token] = session
        logger.info(f"Client authenticated: {client_id}")
        
        return token
    
    def verify_token(self, token: str) -> Optional[ClientSession]:
        """Verify token and return session"""
        if not token or token not in self.sessions:
            return None
        
        session = self.sessions[token]
        
        if session.is_expired(self.token_ttl_hours):
            del self.sessions[token]
            logger.info(f"Session expired: {session.client_id}")
            return None
        
        try:
            jwt.decode(token, self.secret_key, algorithms=['HS256'])
            return session
        except jwt.ExpiredSignatureError:
            if token in self.sessions:
                del self.sessions[token]
            return None
        except jwt.InvalidTokenError:
            return None
    
    def revoke_token(self, token: str) -> bool:
        """Revoke session token"""
        if token in self.sessions:
            client_id = self.sessions[token].client_id
            del self.sessions[token]
            logger.info(f"Token revoked: {client_id}")
            return True
        return False
