from setuptools import setup, find_packages

setup(
    name="bigquery-mcp-server",
    version="1.0.0",
    description="Production BigQuery MCP Server with OAuth Authentication",
    author="Your Name",
    author_email="your.email@example.com",
    packages=find_packages(),
    install_requires=[
        "mcp>=0.9.0",
        "google-cloud-bigquery>=3.11.0",
        "google-auth>=2.22.0",
        "PyJWT>=2.8.0",
        "python-dotenv>=1.0.0",
        "pyyaml>=6.0.1",
    ],
    extras_require={
        "dev": [
            "pytest>=7.4.0",
            "pytest-asyncio>=0.21.0",
            "black>=23.7.0",
            "flake8>=6.1.0",
            "mypy>=1.5.0",
        ]
    },
    python_requires=">=3.9",
    entry_points={
        "console_scripts": [
            "bq-mcp-server=src.server:main",
            "bq-mcp-register=scripts.register_client:main",
        ],
    },
)
