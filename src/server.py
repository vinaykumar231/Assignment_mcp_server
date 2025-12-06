import asyncio
import json
import logging
from typing import Any, Dict, List, Optional
from mcp.server import Server
from mcp.types import Tool, TextContent
from mcp.server.stdio import stdio_server

from .config import Config
from .auth import AuthenticationManager, ClientSession
from .bigquery_client import BigQueryClientManager, BigQueryOperations

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class BigQueryMCPServer:
    """Production BigQuery MCP Server"""
    
    def __init__(self, config: Config):
        self.config = config
        self.server = Server("bigquery-mcp-server")
        self.auth_manager = AuthenticationManager(
            secret_key=config.server.secret_key,
            token_ttl_hours=config.server.token_ttl_hours
        )
        self.bq_manager = BigQueryClientManager(
            credentials_path=config.gcp.credentials_path
        )
        
        self._register_tools()
        self._register_handlers()
        
        logger.info("BigQuery MCP Server initialized")
    
    def _register_tools(self):
        """Register MCP tools"""
        
        @self.server.list_tools()
        async def list_tools() -> List[Tool]:
            return [
                Tool(
                    name="auth.authenticate",
                    description="Authenticate with OAuth client credentials",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "client_id": {"type": "string"},
                            "client_secret": {"type": "string"}
                        },
                        "required": ["client_id", "client_secret"]
                    }
                ),
                Tool(
                    name="bq.run_query",
                    description="Execute SQL query on BigQuery",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "token": {"type": "string"},
                            "query": {"type": "string"},
                            "max_results": {"type": "integer", "default": 1000}
                        },
                        "required": ["token", "query"]
                    }
                ),
                Tool(
                    name="bq.list_tables",
                    description="List tables with metadata",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "token": {"type": "string"},
                            "dataset_id": {"type": "string"}
                        },
                        "required": ["token"]
                    }
                ),
                Tool(
                    name="bq.get_table_profile",
                    description="Get comprehensive table profile",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "token": {"type": "string"},
                            "dataset_id": {"type": "string"},
                            "table_id": {"type": "string"}
                        },
                        "required": ["token", "dataset_id", "table_id"]
                    }
                )
            ]
    
    def _register_handlers(self):
        """Register tool handlers"""
        
        @self.server.call_tool()
        async def call_tool(name: str, arguments: Any) -> List[TextContent]:
            handlers = {
                "auth.authenticate": self._handle_authenticate,
                "bq.run_query": self._handle_run_query,
                "bq.list_tables": self._handle_list_tables,
                "bq.get_table_profile": self._handle_get_table_profile
            }
            
            try:
                handler = handlers.get(name)
                if not handler:
                    return [TextContent(
                        type="text",
                        text=json.dumps({"error": f"Unknown tool: {name}"})
                    )]
                
                return await handler(arguments)
            except Exception as e:
                logger.error(f"Error in {name}: {e}", exc_info=True)
                return [TextContent(
                    type="text",
                    text=json.dumps({"error": str(e), "success": False})
                )]
    
    async def _handle_authenticate(self, args: Dict) -> List[TextContent]:
        """Handle authentication"""
        client_id = args.get('client_id')
        client_secret = args.get('client_secret')
        
        token = self.auth_manager.authenticate(client_id, client_secret)
        
        if token:
            session = self.auth_manager.sessions[token]
            return [TextContent(
                type="text",
                text=json.dumps({
                    'success': True,
                    'token': token,
                    'client_id': client_id,
                    'expires_in': self.config.server.token_ttl_hours * 3600,
                    'project_id': session.project_id,
                    'allowed_datasets': session.allowed_datasets
                })
            )]
        
        return [TextContent(
            type="text",
            text=json.dumps({'error': 'Authentication failed', 'success': False})
        )]
    
    def _verify_session(self, token: str) -> tuple[Optional[ClientSession], Optional[str]]:
        """Verify session and return (session, error)"""
        session = self.auth_manager.verify_token(token)
        if not session:
            return None, "Unauthorized: Invalid or expired token"
        return session, None
    
    def _verify_dataset_access(self, session: ClientSession, dataset_id: str) -> bool:
        """Verify dataset access"""
        return '*' in session.allowed_datasets or dataset_id in session.allowed_datasets
    
    async def _handle_run_query(self, args: Dict) -> List[TextContent]:
        """Handle query execution"""
        session, error = self._verify_session(args.get('token'))
        if error:
            return [TextContent(type="text", text=json.dumps({'error': error}))]
        
        try:
            client = self.bq_manager.get_client(session.project_id, session.client_id)
            ops = BigQueryOperations(client)
            
            result = ops.execute_query(
                query=args['query'],
                max_results=args.get('max_results', 1000)
            )
            result['client_id'] = session.client_id
            
            return [TextContent(type="text", text=json.dumps(result, default=str))]
        except Exception as e:
            return [TextContent(
                type="text",
                text=json.dumps({'error': str(e), 'client_id': session.client_id})
            )]
    
    async def _handle_list_tables(self, args: Dict) -> List[TextContent]:
        """Handle list tables"""
        session, error = self._verify_session(args.get('token'))
        if error:
            return [TextContent(type="text", text=json.dumps({'error': error}))]
        
        try:
            client = self.bq_manager.get_client(session.project_id, session.client_id)
            ops = BigQueryOperations(client)
            
            dataset_id = args.get('dataset_id')
            datasets = [dataset_id] if dataset_id else session.allowed_datasets
            
            if '*' in datasets:
                datasets = ops.list_datasets()
            
            all_tables = []
            for ds in datasets:
                if not self._verify_dataset_access(session, ds):
                    continue
                tables = ops.list_tables(ds)
                for table in tables:
                    table['dataset_id'] = ds
                all_tables.extend(tables)
            
            return [TextContent(
                type="text",
                text=json.dumps({
                    'success': True,
                    'client_id': session.client_id,
                    'table_count': len(all_tables),
                    'tables': all_tables
                }, default=str)
            )]
        except Exception as e:
            return [TextContent(
                type="text",
                text=json.dumps({'error': str(e)})
            )]
    
    async def _handle_get_table_profile(self, args: Dict) -> List[TextContent]:
        """Handle table profile"""
        session, error = self._verify_session(args.get('token'))
        if error:
            return [TextContent(type="text", text=json.dumps({'error': error}))]
        
        dataset_id = args['dataset_id']
        if not self._verify_dataset_access(session, dataset_id):
            return [TextContent(
                type="text",
                text=json.dumps({'error': f'Access denied to dataset: {dataset_id}'})
            )]
        
        try:
            client = self.bq_manager.get_client(session.project_id, session.client_id)
            ops = BigQueryOperations(client)
            
            profile = ops.get_table_profile(dataset_id, args['table_id'])
            profile['client_id'] = session.client_id
            profile['success'] = True
            
            return [TextContent(
                type="text",
                text=json.dumps(profile, default=str)
            )]
        except Exception as e:
            return [TextContent(
                type="text",
                text=json.dumps({'error': str(e)})
            )]
    
    def register_client(self, client_id: str, client_secret: str,
                       project_id: str, allowed_datasets: List[str],
                       metadata: Dict = None):
        """Register client"""
        return self.auth_manager.register_client(
            client_id, client_secret, project_id,
            allowed_datasets, metadata
        )
    
    async def run(self):
        """Run server"""
        async with stdio_server() as (read_stream, write_stream):
            await self.server.run(
                read_stream,
                write_stream,
                self.server.create_initialization_options()
            )


async def main():
    config = Config()
    server = BigQueryMCPServer(config)
    
    # Register example clients (for testing)
    server.register_client(
        client_id="demo_client",
        client_secret="demo_secret_12345",
        project_id="my-gcp-project",
        allowed_datasets=["public_data", "analytics"]
    )
    
    logger.info("Starting BigQuery MCP Server...")
    await server.run()


if __name__ == "__main__":
    asyncio.run(main())
