"""
Admin script to register clients for BigQuery MCP Server
Usage: python scripts/register_client.py --project-id PROJECT --datasets DATASET1 DATASET2 --generate
"""

import sys
import secrets
import argparse
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import Config
from src.auth import AuthenticationManager


def generate_client_credentials():
    """Generate secure client credentials"""
    client_id = f"client_{secrets.token_urlsafe(8)}"
    client_secret = secrets.token_urlsafe(32)
    return client_id, client_secret


def main():
    """Main function to register a client"""
    parser = argparse.ArgumentParser(
        description='Register a new client for BigQuery MCP Server',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Generate new credentials automatically
  python scripts/register_client.py --project-id my-project --datasets dataset1 dataset2 --generate
  
  # Use specific credentials
  python scripts/register_client.py --client-id my_client --client-secret my_secret --project-id my-project --datasets "*"
  
  # Allow access to all datasets
  python scripts/register_client.py --project-id my-project --datasets "*" --generate
        """
    )
    
    parser.add_argument(
        '--client-id',
        type=str,
        help='Client ID (will be auto-generated if --generate is used)'
    )
    
    parser.add_argument(
        '--client-secret',
        type=str,
        help='Client secret (will be auto-generated if --generate is used)'
    )
    
    parser.add_argument(
        '--project-id',
        type=str,
        required=True,
        help='Google Cloud Project ID (required)'
    )
    
    parser.add_argument(
        '--datasets',
        type=str,
        nargs='+',
        required=True,
        help='List of allowed datasets. Use "*" for all datasets. Example: dataset1 dataset2'
    )
    
    parser.add_argument(
        '--generate',
        action='store_true',
        help='Auto-generate client ID and secret'
    )
    
    args = parser.parse_args()
    
    # Validate arguments
    if not args.generate and (not args.client_id or not args.client_secret):
        parser.error("Either use --generate or provide both --client-id and --client-secret")
    
    print("\n" + "="*70)
    print("BigQuery MCP Server - Client Registration")
    print("="*70 + "\n")
    
    try:
        # Load configuration
        config = Config()
        auth_manager = AuthenticationManager(
            secret_key=config.server.secret_key,
            token_ttl_hours=config.server.token_ttl_hours
        )
        
        # Generate or use provided credentials
        if args.generate or not (args.client_id and args.client_secret):
            client_id, client_secret = generate_client_credentials()
            print("🔑 Generated New Credentials:")
            print(f"   Client ID:     {client_id}")
            print(f"   Client Secret: {client_secret}")
            print("\n⚠️  IMPORTANT: Save these credentials securely!")
            print("   They will NOT be shown again!\n")
        else:
            client_id = args.client_id
            client_secret = args.client_secret
            print(f"📝 Using provided credentials:")
            print(f"   Client ID: {client_id}\n")
        
        # Register the client
        success = auth_manager.register_client(
            client_id=client_id,
            client_secret=client_secret,
            project_id=args.project_id,
            allowed_datasets=args.datasets,
            metadata={
                'registered_by': 'admin_script',
                'registration_method': 'cli'
            }
        )
        
        if success:
            print("✅ Client Registered Successfully!\n")
            print("📊 Registration Details:")
            print(f"   Client ID:        {client_id}")
            print(f"   GCP Project:      {args.project_id}")
            print(f"   Allowed Datasets: {', '.join(args.datasets)}")
            
            if '*' in args.datasets:
                print("\n⚠️  Note: This client has access to ALL datasets in the project")
            
            print("\n🚀 Next Steps:")
            print("   1. Save the client credentials securely")
            print("   2. Start the MCP server: python -m src.server")
            print(f"   3. Test authentication: python scripts/test_client.py {client_id} <client_secret>")
            print("\n" + "="*70 + "\n")
            
        else:
            print("❌ Failed to Register Client")
            print("   Possible reasons:")
            print("   - Client ID already exists")
            print("   - Invalid configuration")
            print("   - Check server logs for details\n")
            sys.exit(1)
            
    except Exception as e:
        print(f"\n❌ Error during registration: {str(e)}")
        print(f"   Error type: {type(e).__name__}")
        import traceback
        print("\n📋 Full traceback:")
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()