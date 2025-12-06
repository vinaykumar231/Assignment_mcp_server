import logging
from typing import Any, Dict, List, Optional
from google.cloud import bigquery
from google.oauth2 import service_account

logger = logging.getLogger(__name__)


class BigQueryClientManager:
    """Manages BigQuery client instances"""
    
    def __init__(self, credentials_path: Optional[str] = None):
        self.credentials_path = credentials_path
        self.clients: Dict[str, bigquery.Client] = {}
    
    def get_client(self, project_id: str, client_id: str) -> bigquery.Client:
        """Get or create BigQuery client"""
        cache_key = f"{client_id}:{project_id}"
        
        if cache_key not in self.clients:
            if self.credentials_path:
                credentials = service_account.Credentials.from_service_account_file(
                    self.credentials_path
                )
                client = bigquery.Client(project=project_id, credentials=credentials)
            else:
                client = bigquery.Client(project=project_id)
            
            self.clients[cache_key] = client
            logger.info(f"Created BigQuery client for {project_id}")
        
        return self.clients[cache_key]


class BigQueryOperations:
    """BigQuery operations wrapper"""
    
    def __init__(self, client: bigquery.Client):
        self.client = client
    
    def execute_query(self, query: str, max_results: int = 1000) -> Dict[str, Any]:
        """Execute SQL query"""
        try:
            query_job = self.client.query(query)
            results = query_job.result(max_results=max_results)
            
            rows = [dict(row) for row in results]
            
            return {
                'success': True,
                'row_count': len(rows),
                'total_rows': results.total_rows,
                'data': rows,
                'schema': [
                    {'name': field.name, 'type': field.field_type}
                    for field in results.schema
                ],
                'job_id': query_job.job_id,
                'bytes_processed': query_job.total_bytes_processed,
                'bytes_billed': query_job.total_bytes_billed
            }
        except Exception as e:
            logger.error(f"Query failed: {e}")
            raise
    
    def list_datasets(self) -> List[str]:
        """List all datasets"""
        try:
            datasets = list(self.client.list_datasets())
            return [dataset.dataset_id for dataset in datasets]
        except Exception as e:
            logger.error(f"Failed to list datasets: {e}")
            raise
    
    def list_tables(self, dataset_id: str) -> List[Dict[str, Any]]:
        """List tables in dataset"""
        try:
            dataset_ref = self.client.dataset(dataset_id)
            tables = self.client.list_tables(dataset_ref)
            
            table_info = []
            for table in tables:
                table_ref = self.client.get_table(table)
                table_info.append({
                    'table_id': table.table_id,
                    'table_type': table.table_type,
                    'num_rows': table_ref.num_rows,
                    'num_bytes': table_ref.num_bytes,
                    'created': table_ref.created,
                    'modified': table_ref.modified
                })
            
            return table_info
        except Exception as e:
            logger.error(f"Failed to list tables in {dataset_id}: {e}")
            raise
    
    def get_table_profile(self, dataset_id: str, table_id: str) -> Dict[str, Any]:
        """Get detailed table profile"""
        try:
            table_ref = self.client.dataset(dataset_id).table(table_id)
            table = self.client.get_table(table_ref)
            
            # Sample data for statistics
            sample_query = f"""
            SELECT *
            FROM `{self.client.project}.{dataset_id}.{table_id}`
            LIMIT 1000
            """
            
            sample_results = list(self.client.query(sample_query).result())
            
            # Calculate column statistics
            column_stats = []
            for field in table.schema:
                col_data = [
                    row[field.name]
                    for row in sample_results
                    if row.get(field.name) is not None
                ]
                
                stats = {
                    'name': field.name,
                    'type': field.field_type,
                    'mode': field.mode,
                    'description': field.description,
                    'sample_count': len(col_data),
                    'null_count': len(sample_results) - len(col_data)
                }
                
                if col_data:
                    if field.field_type in ['INTEGER', 'INT64', 'FLOAT', 'FLOAT64', 'NUMERIC']:
                        try:
                            stats['min'] = float(min(col_data))
                            stats['max'] = float(max(col_data))
                            stats['avg'] = float(sum(col_data) / len(col_data))
                        except (TypeError, ValueError):
                            pass
                    elif field.field_type == 'STRING':
                        stats['unique_sample'] = len(set(col_data))
                        stats['avg_length'] = sum(len(str(v)) for v in col_data) / len(col_data)
                
                column_stats.append(stats)
            
            profile = {
                'dataset_id': dataset_id,
                'table_id': table_id,
                'full_table_id': f"{self.client.project}.{dataset_id}.{table_id}",
                'num_rows': table.num_rows,
                'num_bytes': table.num_bytes,
                'created': table.created,
                'modified': table.modified,
                'description': table.description,
                'partitioning': self._get_partitioning_info(table),
                'clustering_fields': table.clustering_fields,
                'column_statistics': column_stats,
                'schema': [
                    {
                        'name': field.name,
                        'type': field.field_type,
                        'mode': field.mode,
                        'description': field.description
                    }
                    for field in table.schema
                ]
            }
            
            return profile
            
        except Exception as e:
            logger.error(f"Failed to get table profile: {e}")
            raise
    
    def _get_partitioning_info(self, table: bigquery.Table) -> Optional[Dict[str, Any]]:
        """Extract partitioning information"""
        if not table.partitioning_type:
            return None
        
        info = {'type': table.partitioning_type}
        
        if table.time_partitioning:
            info['field'] = table.time_partitioning.field
            info['expiration_ms'] = table.time_partitioning.expiration_ms
        
        return info
